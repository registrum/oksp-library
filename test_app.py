import os
from datetime import date
from fastapi.testclient import TestClient
from app import app, late_days

client = TestClient(app)

def test_penalty_dates():
    due = date(2026, 12, 1)
    assert late_days(due, date(2026, 12, 4)) == 3
    assert late_days(due, date(2026, 11, 30)) == 0
    assert late_days(due, None, date(2026, 12, 2)) == 1

def test_authentication_required():
    assert client.get("/api/loans").status_code == 401

def test_invalid_filter():
    assert client.get("/api/loans", params={"status":"invalid"},
                      auth=("librarian",os.environ["LIBRARY_PASSWORD"])).status_code == 422
