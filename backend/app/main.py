from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from . import models
from .config import FRONTEND_DIR
from .database import Base, engine, SessionLocal
from .routes_admin import router as admin_router
from .routes_public import router as public_router
from .security import hash_password


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        if not db.query(models.Admin).filter_by(username="admin").first():
            db.add(models.Admin(username="admin", password=hash_password("admin123")))
            db.commit()
    yield


app = FastAPI(title="College Helpdesk Knowledge Base (PRJ-089)", lifespan=lifespan)
app.include_router(public_router)
app.include_router(admin_router)
app.mount("/", StaticFiles(directory=FRONTEND_DIR, html=True), name="frontend")
