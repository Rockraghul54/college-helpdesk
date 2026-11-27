import csv
import io
import uuid
from datetime import datetime, timedelta
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File
from fastapi.responses import StreamingResponse
from sqlalchemy import func
from sqlalchemy.orm import Session
from . import models, schemas, rag
from .config import UPLOAD_DIR, ALLOWED_EXT, MAX_UPLOAD_MB
from .database import get_db
from .routes_public import log_activity
from .security import get_current_admin, hash_password, verify_password

router = APIRouter(prefix="/api/admin", dependencies=[Depends(get_current_admin)])


def _get_or_404(db, model, obj_id, name):
    obj = db.get(model, obj_id)
    if not obj:
        raise HTTPException(404, f"{name} not found")
    return obj


# ---------- account ----------
@router.get("/me")
def me(admin: models.Admin = Depends(get_current_admin)):
    return {"username": admin.username}


@router.post("/change-password")
def change_password(data: schemas.PasswordChange, admin: models.Admin = Depends(get_current_admin),
                    db: Session = Depends(get_db)):
    if not verify_password(data.old_password, admin.password):
        raise HTTPException(400, "Old password is incorrect")
    admin.password = hash_password(data.new_password)
    db.commit()
    log_activity(db, admin.username, "Changed password")
    return {"message": "Password updated"}


# ---------- articles ----------
@router.post("/articles", response_model=schemas.ArticleOut, status_code=201)
def create_article(data: schemas.ArticleIn, admin: models.Admin = Depends(get_current_admin),
                   db: Session = Depends(get_db)):
    a = models.Article(**data.model_dump())
    db.add(a)
    db.commit()
    log_activity(db, admin.username, f"Published article: {a.title}")
    return a


@router.put("/articles/{article_id}", response_model=schemas.ArticleOut)
def update_article(article_id: int, data: schemas.ArticleIn,
                   admin: models.Admin = Depends(get_current_admin), db: Session = Depends(get_db)):
    a = _get_or_404(db, models.Article, article_id, "Article")
    for k, v in data.model_dump().items():
        setattr(a, k, v)
    db.commit()
    log_activity(db, admin.username, f"Edited article: {a.title}")
    return a


@router.delete("/articles/{article_id}")
def delete_article(article_id: int, admin: models.Admin = Depends(get_current_admin),
                   db: Session = Depends(get_db)):
    a = _get_or_404(db, models.Article, article_id, "Article")
    title = a.title
    db.delete(a)
    db.commit()
    log_activity(db, admin.username, f"Deleted article: {title}")
    return {"message": "Deleted"}


# ---------- documents (upload -> extract -> chunk -> embed -> store) ----------
@router.post("/pdfs", response_model=schemas.PDFOut, status_code=201)
def upload_document(file: UploadFile = File(...), admin: models.Admin = Depends(get_current_admin),
                    db: Session = Depends(get_db)):
    name = (file.filename or "").replace("\\", "/").split("/")[-1][:200]
    ext = "." + name.rsplit(".", 1)[-1].lower() if "." in name else ""
    if ext not in ALLOWED_EXT:
        raise HTTPException(400, "Only PDF, DOCX and TXT files are allowed")
    content = file.file.read(MAX_UPLOAD_MB * 1024 * 1024 + 1)
    if len(content) > MAX_UPLOAD_MB * 1024 * 1024:
        raise HTTPException(413, f"File is larger than {MAX_UPLOAD_MB} MB")
    if (ext == ".pdf" and not content.startswith(b"%PDF")) or (ext == ".docx" and not content.startswith(b"PK")):
        raise HTTPException(400, "File content does not match its extension")

    stored = f"{uuid.uuid4().hex}{ext}"
    path = UPLOAD_DIR / stored
    path.write_bytes(content)
    rec = models.PDF(filename=name, stored_name=stored)
    db.add(rec)
    db.commit()
    try:
        rec.chunks = rag.index_document(path, name, rec.id)
        db.commit()
    except Exception as e:
        db.delete(rec)
        db.commit()
        path.unlink(missing_ok=True)
        raise HTTPException(422, str(e))
    log_activity(db, admin.username, f"Uploaded document: {name}")
    return rec


@router.delete("/pdfs/{pdf_id}")
def delete_document(pdf_id: int, admin: models.Admin = Depends(get_current_admin),
                    db: Session = Depends(get_db)):
    p = _get_or_404(db, models.PDF, pdf_id, "Document")
    rag.delete_document(p.id)
    (UPLOAD_DIR / p.stored_name).unlink(missing_ok=True)
    name = p.filename
    db.delete(p)
    db.commit()
    log_activity(db, admin.username, f"Deleted document: {name}")
    return {"message": "Deleted"}


# ---------- faqs ----------
@router.post("/faqs", response_model=schemas.FAQOut, status_code=201)
def create_faq(data: schemas.FAQIn, admin: models.Admin = Depends(get_current_admin),
               db: Session = Depends(get_db)):
    f = models.FAQ(**data.model_dump())
    db.add(f)
    db.commit()
    log_activity(db, admin.username, f"Added FAQ: {f.question[:60]}")
    return f


@router.put("/faqs/{faq_id}", response_model=schemas.FAQOut)
def update_faq(faq_id: int, data: schemas.FAQIn, admin: models.Admin = Depends(get_current_admin),
               db: Session = Depends(get_db)):
    f = _get_or_404(db, models.FAQ, faq_id, "FAQ")
    f.question, f.answer = data.question, data.answer
    db.commit()
    log_activity(db, admin.username, f"Edited FAQ: {f.question[:60]}")
    return f


@router.delete("/faqs/{faq_id}")
def delete_faq(faq_id: int, admin: models.Admin = Depends(get_current_admin),
               db: Session = Depends(get_db)):
    f = _get_or_404(db, models.FAQ, faq_id, "FAQ")
    q = f.question[:60]
    db.delete(f)
    db.commit()
    log_activity(db, admin.username, f"Deleted FAQ: {q}")
    return {"message": "Deleted"}


# ---------- tickets ----------
@router.get("/tickets", response_model=list[schemas.TicketOut])
def list_tickets(status: str = "", db: Session = Depends(get_db)):
    q = db.query(models.StudentTicket)
    if status:
        q = q.filter(models.StudentTicket.status == status)
    return q.order_by(models.StudentTicket.created_at.desc()).all()


@router.put("/tickets/{ticket_id}/status", response_model=schemas.TicketOut)
def update_ticket_status(ticket_id: int, data: schemas.StatusIn,
                         admin: models.Admin = Depends(get_current_admin), db: Session = Depends(get_db)):
    t = _get_or_404(db, models.StudentTicket, ticket_id, "Ticket")
    t.status = data.status
    db.commit()
    log_activity(db, admin.username, f"Ticket #{t.id} marked {t.status}")
    return t


@router.delete("/tickets/{ticket_id}")
def delete_ticket(ticket_id: int, admin: models.Admin = Depends(get_current_admin),
                  db: Session = Depends(get_db)):
    t = _get_or_404(db, models.StudentTicket, ticket_id, "Ticket")
    db.delete(t)
    db.commit()
    log_activity(db, admin.username, f"Deleted ticket #{ticket_id}")
    return {"message": "Deleted"}


# ---------- analytics, activity, report ----------
def _stats(db: Session) -> dict:
    top = (db.query(func.min(models.QueryLog.question), func.count().label("n"))
           .group_by(func.lower(models.QueryLog.question)).order_by(func.count().desc()).limit(5).all())
    recent = db.query(models.QueryLog).order_by(models.QueryLog.timestamp.desc()).limit(8).all()
    since = datetime.utcnow() - timedelta(days=6)
    per_day = {}
    for (ts,) in db.query(models.QueryLog.timestamp).filter(models.QueryLog.timestamp >= since.replace(hour=0, minute=0)):
        per_day[ts.strftime("%d %b")] = per_day.get(ts.strftime("%d %b"), 0) + 1
    days = [(datetime.utcnow() - timedelta(days=i)).strftime("%d %b") for i in range(6, -1, -1)]
    by_status = dict(db.query(models.StudentTicket.status, func.count()).group_by(models.StudentTicket.status).all())
    return {
        "total_articles": db.query(models.Article).count(),
        "total_tickets": db.query(models.StudentTicket).count(),
        "total_pdfs": db.query(models.PDF).count(),
        "total_queries": db.query(models.QueryLog).count(),
        "top_questions": [{"question": q, "count": n} for q, n in top],
        "recent_queries": [{"question": r.question, "timestamp": r.timestamp.isoformat()} for r in recent],
        "queries_per_day": {"labels": days, "values": [per_day.get(d, 0) for d in days]},
        "tickets_by_status": {s: by_status.get(s, 0) for s in ["Pending", "In Progress", "Resolved", "Rejected"]},
    }


@router.get("/analytics")
def analytics(db: Session = Depends(get_db)):
    return _stats(db)


@router.get("/activity")
def activity(db: Session = Depends(get_db)):
    rows = db.query(models.ActivityLog).order_by(models.ActivityLog.timestamp.desc()).limit(15).all()
    return [{"admin": r.admin, "action": r.action, "timestamp": r.timestamp.isoformat()} for r in rows]


def _safe(v):
    """Prevent CSV/Excel formula injection."""
    s = str(v)
    return "'" + s if s[:1] in ("=", "+", "-", "@") else s


@router.get("/report.csv")
def report(db: Session = Depends(get_db)):
    s = _stats(db)
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["College Helpdesk Report", datetime.utcnow().strftime("%Y-%m-%d %H:%M UTC")])
    for k in ("total_articles", "total_tickets", "total_pdfs", "total_queries"):
        w.writerow([k.replace("_", " ").title(), s[k]])
    w.writerow([])
    w.writerow(["Top Questions", "Count"])
    for t in s["top_questions"]:
        w.writerow([_safe(t["question"]), t["count"]])
    w.writerow([])
    w.writerow(["Ticket ID", "Student", "Register No", "Department", "Category", "Status", "Created", "Issue"])
    for t in db.query(models.StudentTicket).order_by(models.StudentTicket.id):
        w.writerow([t.id, _safe(t.student_name), _safe(t.register_no), _safe(t.department), t.category,
                    t.status, t.created_at.strftime("%Y-%m-%d"), _safe(t.issue)])
    buf.seek(0)
    return StreamingResponse(iter([buf.getvalue()]), media_type="text/csv",
                             headers={"Content-Disposition": "attachment; filename=helpdesk_report.csv"})
