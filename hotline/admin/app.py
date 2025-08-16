
import os
from fastapi import FastAPI, Depends, HTTPException, Request, Form, status
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from starlette.middleware.sessions import SessionMiddleware

from bot.db import stats_counts, stats_time_series, avg_first_response_seconds, list_complaints, list_users, list_blocked

ADMIN_WEB_USER = os.getenv("ADMIN_WEB_USER", "admin")
ADMIN_WEB_PASS = os.getenv("ADMIN_WEB_PASS", "change_this")

app = FastAPI(title="ParisaHome Admin")
templates = Jinja2Templates(directory="admin/templates")

APP_SECRET = os.getenv("ADMIN_SESSION_SECRET", "change_me_please")
app.add_middleware(SessionMiddleware, secret_key=APP_SECRET)

def auth_web_session(request: Request):
    if request.session.get("admin_ok") is True:
        return True
    raise HTTPException(status_code=401)

@app.get("/login", response_class=HTMLResponse)
def login_page(request: Request):
    return templates.TemplateResponse("login.html", {"request": request})

@app.post("/login")
def do_login(request: Request, username: str = Form(...), password: str = Form(...)):
    if username == ADMIN_WEB_USER and password == ADMIN_WEB_PASS:
        request.session["admin_ok"] = True
        return RedirectResponse("/admin", status_code=status.HTTP_302_FOUND)
    return templates.TemplateResponse("login.html", {"request": request, "error": "Неверные данные"})

@app.get("/logout")
def logout(request: Request):
    request.session.clear()
    return RedirectResponse("/login", status_code=status.HTTP_302_FOUND)

@app.get("/admin", response_class=HTMLResponse)
def admin_dashboard(request: Request, ok: bool = Depends(auth_web_session)):
    stats = stats_counts()
    return templates.TemplateResponse("dashboard.html", {
        "request": request,
        "stats": stats,
        "series": stats_time_series(14),
        "avg_resp": avg_first_response_seconds(30)
    })

@app.get("/admin/complaints", response_class=HTMLResponse)
def admin_complaints(request: Request, page: int = 1, ok: bool = Depends(auth_web_session)):
    limit = 50; offset = (page-1)*limit
    rows = list_complaints("complaint", limit=limit, offset=offset)
    return templates.TemplateResponse("complaints.html", {"request": request, "rows": rows, "page": page, "title": "📥 Жалобы"})

@app.get("/admin/suggestions", response_class=HTMLResponse)
def admin_suggestions(request: Request, page: int = 1, ok: bool = Depends(auth_web_session)):
    limit = 50; offset = (page-1)*limit
    rows = list_complaints("suggestion", limit=limit, offset=offset)
    return templates.TemplateResponse("complaints.html", {"request": request, "rows": rows, "page": page, "title": "💡 Предложения"})

@app.get("/admin/users", response_class=HTMLResponse)
def admin_users(request: Request, page: int = 1, ok: bool = Depends(auth_web_session)):
    limit = 50; offset = (page-1)*limit
    rows = list_users(limit=limit, offset=offset)
    return templates.TemplateResponse("users.html", {"request": request, "rows": rows, "page": page, "title": "👥 Пользователи"})

@app.get("/admin/blocked", response_class=HTMLResponse)
def admin_blocked(request: Request, page: int = 1, ok: bool = Depends(auth_web_session)):
    limit = 50; offset = (page-1)*limit
    rows = list_blocked(limit=limit, offset=offset)
    return templates.TemplateResponse("blocked.html", {"request": request, "rows": rows, "page": page, "title": "🚫 Блокировки"})
