import os
import json
import math
import statistics
import time
import httpx
from app import database

auth = ("librarian", os.environ["LIBRARY_PASSWORD"])
operations = [
    ("list", "GET", "/api/loans?status=all"),
    ("detail", "GET", "/api/loans/1"),
    ("summary", "GET", "/api/summary"),
    ("cover", "GET", "/api/books/1/files/cover"),
    ("scan", "GET", "/api/books/1/files/scan"),
    ("issue", "POST", "/api/loans"),
    ("return", "POST", None),
]

def sample(client, name, method, path, sql_timing=False):
    data = {"reader_id": 1, "copy_id": 1} if name == "issue" else None
    if name == "return":
        prepared = client.post("/api/loans", json={"reader_id":1,"copy_id":1})
        prepared.raise_for_status()
        path = f"/api/loans/{prepared.json()['id']}/return"
    if sql_timing:
        with database() as conn:
            conn.execute("SELECT public.pg_stat_statements_reset()")
    started = time.perf_counter()
    response = client.request(method, path, json=data)
    response.raise_for_status()
    ms = (time.perf_counter()-started)*1000
    sql = {}
    if sql_timing:
        with database() as conn:
            sql = conn.execute("""SELECT coalesce(sum(total_exec_time),0) AS db_ms,
                    coalesce(sum(calls),0) AS db_calls
                FROM public.pg_stat_statements WHERE dbid=(SELECT oid FROM pg_database
                     WHERE datname=current_database())
                AND query ~* '^(SELECT|INSERT|UPDATE) ' AND query NOT LIKE '%pg_stat_statements%'""").fetchone()
            sql["outside_db_ms"] = ms - sql["db_ms"]
    if name == "issue":
        client.post(f"/api/loans/{response.json()['id']}/return").raise_for_status()
    return ms, sql

with httpx.Client(base_url="http://127.0.0.1:8000", auth=auth,timeout=30) as client:
    rows=[]
    for name,method,path in operations:
        sample(client,name,method,path)
        vals=sorted(sample(client,name,method,path)[0] for _ in range(20))
        single,sql=sample(client,name,method,path,sql_timing=True)
        rows.append(dict(operation=name,p50_ms=statistics.median(vals),
                         p95_ms=vals[math.ceil(.95*len(vals))-1],max_ms=max(vals),
                         single_ms=single,**sql))
print(json.dumps(rows,ensure_ascii=False,indent=2,default=float))
