from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from sqlalchemy import func, or_
from sqlalchemy.orm import Session
from . import models, schemas, rag
from .config import UPLOAD_DIR
from .database import get_db
from .security import verify_password, create_token

router = APIRouter(prefix="/api")


def log_activity(db: Session, admin: str, action: str):
    db.add(models.ActivityLog(admin=admin, action=action))
    db.commit()


# ---------- auth ----------
@router.post("/auth/login")
def login(data: schemas.LoginIn, db: Session = Depends(get_db)):
    admin = db.query(models.Admin).filter_by(username=data.username).first()
    if not admin or not verify_password(data.password, admin.password):
        raise HTTPException(401, "Invalid username or password")
    log_activity(db, admin.username, "Logged in")
    return {"access_token": create_token(admin.username), "token_type": "bearer"}


# ---------- articles ----------
@router.get("/articles", response_model=list[schemas.ArticleOut])
def list_articles(q: str = "", tag: str = "", db: Session = Depends(get_db)):
    query = db.query(models.Article)
    if q:
        like = f"%{q[:100]}%"
        query = query.filter(or_(models.Article.title.ilike(like),
                                 models.Article.content.ilike(like),
                                 models.Article.tag.ilike(like)))
    if tag:
        query = query.filter(models.Article.tag == tag)
    return query.order_by(models.Article.created_at.desc()).all()


@router.get("/articles/tags")
def article_tags(db: Session = Depends(get_db)):
    return [t for (t,) in db.query(models.Article.tag).distinct().order_by(models.Article.tag)]


@router.get("/articles/{article_id}", response_model=schemas.ArticleOut)
def get_article(article_id: int, db: Session = Depends(get_db)):
    a = db.get(models.Article, article_id)
    if not a:
        raise HTTPException(404, "Article not found")
    return a


# ---------- documents ----------
@router.get("/pdfs", response_model=list[schemas.PDFOut])
def list_pdfs(db: Session = Depends(get_db)):
    return db.query(models.PDF).order_by(models.PDF.upload_date.desc()).all()


@router.get("/pdfs/{pdf_id}/download")
def download_pdf(pdf_id: int, db: Session = Depends(get_db)):
    p = db.get(models.PDF, pdf_id)
    path = UPLOAD_DIR / p.stored_name if p else None
    if not p or not path.exists():
        raise HTTPException(404, "File not found")
    return FileResponse(path, filename=p.filename)


# ---------- faqs / search helpers ----------
@router.get("/faqs", response_model=list[schemas.FAQOut])
def list_faqs(q: str = "", db: Session = Depends(get_db)):
    query = db.query(models.FAQ)
    if q:
        like = f"%{q[:100]}%"
        query = query.filter(or_(models.FAQ.question.ilike(like), models.FAQ.answer.ilike(like)))
    return query.order_by(models.FAQ.id.desc()).all()


@router.get("/suggest")
def suggest(q: str = "", db: Session = Depends(get_db)):
    """Auto-complete for the landing-page search bar."""
    if len(q) < 2:
        return []
    like = f"%{q[:60]}%"
    titles = [t for (t,) in db.query(models.Article.title).filter(models.Article.title.ilike(like)).limit(5)]
    faqs = [t for (t,) in db.query(models.FAQ.question).filter(models.FAQ.question.ilike(like)).limit(4)]
    return titles + faqs


@router.get("/chat/suggestions")
def chat_suggestions(db: Session = Depends(get_db)):
    """Smart suggestions: most-asked questions first, then FAQ questions."""
    rows = (db.query(models.QueryLog.question, func.count().label("n"))
            .group_by(func.lower(models.QueryLog.question)).order_by(func.count().desc()).limit(3).all())
    out = [q for q, _ in rows]
    for (q,) in db.query(models.FAQ.question).limit(6):
        if q not in out:
            out.append(q)
    return out[:5]


# ---------- tickets ----------
@router.post("/tickets", status_code=201)
def submit_ticket(data: schemas.TicketIn, db: Session = Depends(get_db)):
    t = models.StudentTicket(**data.model_dump())
    db.add(t)
    db.commit()
    return {"id": t.id, "message": "Ticket submitted successfully"}


# ---------- AI chat ----------
@router.post("/chat")
def chat(data: schemas.ChatIn, db: Session = Depends(get_db)):
    try:
        result = rag.answer_question(data.question.strip())
    except rag.RagError as e:
        raise HTTPException(503, str(e))
    db.add(models.QueryLog(question=data.question.strip(), answer=result["answer"]))
    db.commit()
    return result
