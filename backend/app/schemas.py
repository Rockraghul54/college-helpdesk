from datetime import datetime
from typing import Literal
from pydantic import BaseModel, Field, ConfigDict

Category = Literal["Hostel", "Transport", "Attendance", "Exam", "Fees", "Faculty", "Other"]
Status = Literal["Pending", "In Progress", "Resolved", "Rejected"]


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class LoginIn(BaseModel):
    username: str = Field(min_length=1, max_length=50)
    password: str = Field(min_length=1, max_length=72)


class PasswordChange(BaseModel):
    old_password: str = Field(min_length=1, max_length=72)
    new_password: str = Field(min_length=8, max_length=72)


class ArticleIn(BaseModel):
    title: str = Field(min_length=3, max_length=200)
    tag: str = Field(min_length=2, max_length=50)
    content: str = Field(min_length=10, max_length=20000)


class ArticleOut(ORM):
    id: int
    title: str
    tag: str
    content: str
    created_at: datetime


class PDFOut(ORM):
    id: int
    filename: str
    chunks: int
    upload_date: datetime


class TicketIn(BaseModel):
    student_name: str = Field(min_length=2, max_length=100)
    register_no: str = Field(pattern=r"^[A-Za-z0-9/\-]{3,30}$")
    department: str = Field(min_length=2, max_length=100)
    category: Category
    issue: str = Field(min_length=10, max_length=3000)


class TicketOut(ORM):
    id: int
    student_name: str
    register_no: str
    department: str
    category: str
    issue: str
    status: str
    created_at: datetime


class StatusIn(BaseModel):
    status: Status


class FAQIn(BaseModel):
    question: str = Field(min_length=5, max_length=300)
    answer: str = Field(min_length=2, max_length=5000)


class FAQOut(ORM):
    id: int
    question: str
    answer: str


class ChatIn(BaseModel):
    question: str = Field(min_length=2, max_length=500)
