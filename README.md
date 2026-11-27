# College Helpdesk Knowledge Base (PRJ-089)

AI-powered helpdesk for colleges: knowledge articles, FAQs, document upload, student tickets,
analytics, and a **RAG chatbot (LangChain + Gemini + ChromaDB)** that answers only from uploaded
documents and shows the source file and page number.

## Tech stack
FastAPI · SQLAlchemy + SQLite · JWT (PyJWT) + bcrypt · LangChain RetrievalQA · Google Gemini ·
ChromaDB · sentence-transformers (free local embeddings) · Bootstrap 5 + vanilla JS + Chart.js

## Folder structure
```
college-helpdesk/
├── backend/app/
│   ├── main.py            # app, startup (creates tables + default admin), serves frontend
│   ├── config.py          # settings from .env
│   ├── database.py        # SQLAlchemy engine/session
│   ├── models.py          # Admin, Articles, PDFs, StudentTickets, FAQs, QueryLogs, ActivityLogs
│   ├── schemas.py         # input validation (Pydantic)
│   ├── security.py        # bcrypt hashing, JWT, protected-route dependency
│   ├── rag.py             # extract -> chunk -> embed -> Chroma -> RetrievalQA (Gemini)
│   ├── routes_public.py   # login, articles, docs, FAQs, tickets, chat, search suggestions
│   └── routes_admin.py    # protected: CRUD, upload, tickets, analytics, report, activity
├── backend/data/          # created automatically: helpdesk.db, uploads/, chroma/
├── frontend/              # index, support, admin-login, admin (+ css/, js/)
├── requirements.txt
├── .env.example
└── README.md
```

## Setup (Windows / Linux / macOS)
1. Install **Python 3.10 – 3.12**.
2. Open a terminal in the project folder and create a virtual environment:
   ```
   python -m venv venv
   venv\Scripts\activate          # Linux/macOS: source venv/bin/activate
   ```
3. Install packages (first time takes a few minutes, torch is large):
   ```
   pip install -r requirements.txt
   ```
4. Get a free Gemini API key from **Google AI Studio** (aistudio.google.com).
5. Copy `.env.example` to `.env` and edit it:
   ```
   GOOGLE_API_KEY=your_key
   SECRET_KEY=any_long_random_string
   ```
6. Run from the project root:
   ```
   cd backend
   uvicorn app.main:app --reload
   ```
7. Open http://127.0.0.1:8000

Login: `admin` / `admin123` — **change the password** on the admin Home page after first login.

## How to test the AI
1. Admin → PDF Management → upload a college PDF/DOCX/TXT (the first upload downloads the
   ~90 MB embedding model, so it is slow once).
2. Go to Student Support → ask a question from that document. The answer shows source file + page.
3. Ask something unrelated → you get: *"I could not find that information in the college documents."*

## Main API routes
| Method | Route | Access |
|---|---|---|
| POST | /api/auth/login | public |
| GET | /api/articles, /api/articles/tags, /api/pdfs, /api/faqs, /api/suggest | public |
| POST | /api/tickets, /api/chat | public |
| CRUD | /api/admin/articles, /api/admin/faqs | JWT |
| POST/DELETE | /api/admin/pdfs | JWT |
| GET/PUT/DELETE | /api/admin/tickets | JWT |
| GET | /api/admin/analytics, /api/admin/activity, /api/admin/report.csv | JWT |
Interactive docs: http://127.0.0.1:8000/docs

## Database schema
`admin(id, username, password-hash)` · `articles(id, title, tag, content, created_at)` ·
`pdfs(id, filename, stored_name, chunks, upload_date)` ·
`student_tickets(id, student_name, register_no, department, category, issue, status, created_at)` ·
`faqs(id, question, answer)` · `query_logs(id, question, answer, timestamp)` ·
`activity_logs(id, admin, action, timestamp)`

## Security notes
- bcrypt password hashing, JWT with expiry, all `/api/admin/*` routes protected
- Pydantic validation on every input; SQLAlchemy ORM (parameterised queries, no raw SQL)
- Upload checks: extension, size limit (10 MB), file signature; files stored under random names
- Output is HTML-escaped in the UI; CSV report guards against formula injection
- Logout clears the token. Tokens are kept in browser localStorage, so use HTTPS in production
- Before real deployment: set a strong `SECRET_KEY`, change the admin password, serve over HTTPS,
  add login rate-limiting (e.g. slowapi) and restrict CORS/hosts

## Tuning the chatbot
- `RELEVANCE_THRESHOLD` (.env): raise (e.g. 0.35) if it answers unrelated questions, lower (e.g. 0.15)
  if it says "could not find" too often.
- `GEMINI_MODEL` (.env): change if Google renames/retires the default model.
- Free tier has rate limits; if you see "AI service error", wait a minute and retry.
