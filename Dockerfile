FROM python:3.12-slim
WORKDIR /srv
RUN pip install --no-cache-dir fastapi==0.115.6 uvicorn==0.34.0 "psycopg[binary]==3.2.3" pytest==8.3.4 httpx==0.28.1 py-spy==0.4.0
COPY app.py test_app.py index.html seed.py measure.py ./
CMD ["uvicorn", "app:app", "--host", "0.0.0.0"]
