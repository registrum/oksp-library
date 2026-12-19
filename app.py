import os
from contextlib import contextmanager
from datetime import date, timedelta

import psycopg
from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.responses import FileResponse, Response
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from psycopg.rows import dict_row
from pydantic import BaseModel

app = FastAPI(title="Электронная библиотека")
basic = HTTPBasic()


def login(credentials: HTTPBasicCredentials = Depends(basic)):
    import secrets
    user_ok = secrets.compare_digest(credentials.username.encode(), b"librarian")
    password_ok = secrets.compare_digest(credentials.password.encode(),
                                          os.environ["LIBRARY_PASSWORD"].encode())
    if not (user_ok and password_ok):
        raise HTTPException(401, "Требуется вход", headers={"WWW-Authenticate": "Basic"})


@contextmanager
def database():
    with psycopg.connect(os.environ["DATABASE_URL"], row_factory=dict_row,
                         options="-c search_path=alexander_agafonov,public") as conn:
        yield conn


def late_days(due, returned, today=None):
    return max(0, ((returned or today or date.today()) - due).days)


def show_loan(row):
    days = late_days(row["due_on"], row["returned_on"])
    return dict(row, late_days=days, fine_rubles=days * 10)


@app.get("/", dependencies=[Depends(login)])
def home():
    return FileResponse("index.html")


@app.get("/api/loans", dependencies=[Depends(login)])
def list_loans(status: str = Query("all", pattern="^(all|active|late|returned)$"),
               page: int = Query(1, ge=1), size: int = Query(25, ge=1, le=100)):
    condition = {
        "all": "TRUE",
        "active": "l.returned_on IS NULL",
        "late": "l.returned_on IS NULL AND l.due_on < current_date",
        "returned": "l.returned_on IS NOT NULL",
    }[status]
    with database() as conn:
        total = conn.execute(f"SELECT count(*) AS n FROM loans l WHERE {condition}").fetchone()["n"]
        rows = conn.execute(f"""SELECT l.*, r.name AS reader, b.title FROM loans l
            JOIN readers r ON r.id=l.reader_id JOIN copies c ON c.id=l.copy_id
            JOIN books b ON b.id=c.book_id WHERE {condition}
            ORDER BY l.id DESC LIMIT %s OFFSET %s""", (size, (page-1)*size)).fetchall()
    return {"items": [show_loan(row) for row in rows], "total": total}


@app.get("/api/loans/{loan_id}", dependencies=[Depends(login)])
def detail(loan_id: int):
    with database() as conn:
        row = conn.execute("""SELECT l.*, r.name AS reader, b.title, b.id AS book_id
            FROM loans l JOIN readers r ON r.id=l.reader_id JOIN copies c ON c.id=l.copy_id
            JOIN books b ON b.id=c.book_id WHERE l.id=%s""", (loan_id,)).fetchone()
    if row is None:
        raise HTTPException(404, "Выдача не найдена")
    return show_loan(row)


@app.get("/api/summary", dependencies=[Depends(login)])
def summary():
    with database() as conn:
        counts = conn.execute("""SELECT count(*) FILTER(WHERE returned_on IS NULL) AS active,
           count(*) FILTER(WHERE returned_on IS NULL AND due_on < current_date) AS overdue
           FROM loans""").fetchone()
        top = conn.execute("""SELECT b.id, b.title, count(*) AS loans FROM loans l
            JOIN copies c ON c.id=l.copy_id JOIN books b ON b.id=c.book_id
            GROUP BY b.id ORDER BY loans DESC,b.id LIMIT 10""").fetchall()
    return dict(counts, popular=top)


class Issue(BaseModel):
    reader_id: int
    copy_id: int


@app.post("/api/loans", status_code=201, dependencies=[Depends(login)])
def issue(item: Issue):
    with database() as conn:
        for table, entry in (("readers", item.reader_id), ("copies", item.copy_id)):
            if conn.execute(f"SELECT id FROM {table} WHERE id=%s FOR UPDATE", (entry,)).fetchone() is None:
                raise HTTPException(404, "Читатель или экземпляр не найден")
        if conn.execute("""SELECT 1 FROM loans WHERE reader_id=%s AND returned_on IS NULL
                          AND due_on < current_date LIMIT 1""", (item.reader_id,)).fetchone():
            raise HTTPException(409, "У читателя есть просроченные выдачи")
        if conn.execute("SELECT 1 FROM loans WHERE copy_id=%s AND returned_on IS NULL LIMIT 1",
                        (item.copy_id,)).fetchone():
            raise HTTPException(409, "Экземпляр уже выдан")
        row = conn.execute("""INSERT INTO loans(reader_id,copy_id,due_on)
            VALUES (%s,%s,%s) RETURNING *""",
            (item.reader_id,item.copy_id,date.today()+timedelta(days=14))).fetchone()
    return show_loan(row)


@app.post("/api/loans/{loan_id}/return", dependencies=[Depends(login)])
def return_book(loan_id: int):
    with database() as conn:
        row = conn.execute("""UPDATE loans SET returned_on=coalesce(returned_on,current_date)
            WHERE id=%s RETURNING *""", (loan_id,)).fetchone()
    if row is None:
        raise HTTPException(404, "Выдача не найдена")
    return show_loan(row)


@app.get("/api/books/{book_id}/files/{kind}", dependencies=[Depends(login)])
def file(book_id: int, kind: str):
    fields = {"cover": ("cover","image/png"), "scan": ("scan","application/pdf")}
    if kind not in fields:
        raise HTTPException(404, "Тип файла не найден")
    field, content_type = fields[kind]
    with database() as conn:
        row = conn.execute(f"SELECT {field} AS content FROM books WHERE id=%s", (book_id,)).fetchone()
    if not row or row["content"] is None:
        raise HTTPException(404, "Файл не найден")
    return Response(bytes(row["content"]), media_type=content_type,
                    headers={"Cache-Control": "no-store"})
