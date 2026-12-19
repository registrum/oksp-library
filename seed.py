import argparse
import struct
import zlib
from app import database

def png():
    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(b"\0\x24\x59\x8a")) + chunk(b"IEND", b""))

def pdf():
    data = b"%PDF-1.4\n"
    offsets = []
    objects = [b"<< /Type /Catalog /Pages 2 0 R >>", b"<< /Type /Pages /Count 1 /Kids [3 0 R] >>",
               b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 4 0 R >>",
               b"<< /Length 20 >>\nstream\n0 0 120 80 re f\n    \nendstream"]
    for i, body in enumerate(objects,1):
        offsets.append(len(data))
        data += f"{i} 0 obj\n".encode() + body + b"\nendobj\n"
    start = len(data)
    data += b"xref\n0 5\n0000000000 65535 f \n"
    data += b"".join(f"{o:010d} 00000 n \n".encode() for o in offsets)
    return data + f"trailer\n<< /Size 5 /Root 1 0 R >>\nstartxref\n{start}\n%%EOF\n".encode()

parser = argparse.ArgumentParser()
parser.add_argument("size", choices=("small","work"))
args = parser.parse_args()
readers,books,copies,loans = (50,100,200,300) if args.size=="small" else (3000,10000,30000,60000)
with database() as conn:
    conn.execute("TRUNCATE loans,copies,books,readers RESTART IDENTITY")
    conn.execute("INSERT INTO readers(name) SELECT 'Читатель '||i FROM generate_series(1,%s) i",(readers,))
    conn.execute("INSERT INTO books(title,cover,scan) SELECT 'Книга '||i,%s,%s FROM generate_series(1,%s) i",(png(),pdf(),books))
    conn.execute("INSERT INTO copies(book_id) SELECT (i-1) %% %s + 1 FROM generate_series(1,%s) i",(books,copies))
    conn.execute("""INSERT INTO loans(reader_id,copy_id,issued_on,due_on,returned_on)
        SELECT 2+(i-1) %% (%s-1), 2+(i-1) %% (%s-1), current_date-80-i %% 20,
          current_date-66-i %% 20, current_date-70-i %% 20
        FROM generate_series(1,%s) i""",(readers,copies,loans-1))
    conn.execute("INSERT INTO loans(reader_id,copy_id,issued_on,due_on) VALUES (2,2,current_date-20,current_date-6)")
    for table in ("readers","books","copies","loans"):
        print(table, conn.execute(f"SELECT count(*) AS n FROM {table}").fetchone()["n"])
