import hashlib
import os
from contextlib import closing

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError
from psycopg import sql

from app import database

BUCKET = "alexander-agafonov-library"


from functools import lru_cache

@lru_cache(maxsize=1)
def storage_client():
    return boto3.client(
        "s3", endpoint_url=os.environ["S3_ENDPOINT"],
        aws_access_key_id=os.environ["S3_ACCESS_KEY"],
        aws_secret_access_key=os.environ["S3_SECRET_KEY"],
        region_name="us-east-1",
        config=Config(signature_version="s3v4",s3={"addressing_style":"path"}),
    )


def ensure_bucket(client):
    try:
        client.head_bucket(Bucket=BUCKET)
    except ClientError as error:
        if error.response["Error"]["Code"] not in {"404","NoSuchBucket","NotFound"}:
            raise
        client.create_bucket(Bucket=BUCKET)


def save_verified(client, key, content, mime):
    digest = hashlib.sha256(content).digest()
    client.put_object(Bucket=BUCKET,Key=key,Body=content,ContentType=mime)
    response = client.get_object(Bucket=BUCKET,Key=key)
    with closing(response["Body"]) as stream:
        actual = stream.read()
    if len(actual)!=len(content) or hashlib.sha256(actual).digest()!=digest:
        raise RuntimeError(f"Object verification failed: {key}")


def migrate():
    client=storage_client()
    ensure_bucket(client)
    with database() as conn:
        conn.execute("ALTER TABLE books ADD COLUMN IF NOT EXISTS cover_key text, ADD COLUMN IF NOT EXISTS scan_key text")
    for kind,mime in (("cover","image/png"),("scan","application/pdf")):
        field=sql.Identifier(kind)
        key_field=sql.Identifier(kind+"_key")
        query=sql.SQL("SELECT id, {} AS content FROM books WHERE id>%s AND {} IS NOT NULL ORDER BY id LIMIT 100").format(field,field)
        update=sql.SQL("UPDATE books SET {}=%s, {}=NULL WHERE id=%s AND {}=%s").format(key_field,field,field)
        verified=set()
        last_id=migrated=total=0
        while True:
            with database() as conn:
                rows=conn.execute(query,(last_id,)).fetchall()
                if not rows:
                    break
                for row in rows:
                    content=bytes(row["content"])
                    key=f"books/{kind}/{hashlib.sha256(content).hexdigest()}"
                    if key not in verified:
                        save_verified(client,key,content,mime)
                        verified.add(key)
                    updated=conn.execute(update,(key,row["id"],content))
                    if updated.rowcount!=1:
                        raise RuntimeError(f"File changed during migration: {row['id']}")
                    last_id=row["id"]
                    migrated+=1
                    total+=len(content)
        print(kind,migrated,total)


if __name__ == "__main__":
    migrate()
