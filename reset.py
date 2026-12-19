from app import database
readers,copies,loans=3000,30000,60000
with database() as conn:
    conn.execute("TRUNCATE loans RESTART IDENTITY")
    conn.execute("""INSERT INTO loans(reader_id,copy_id,issued_on,due_on,returned_on)
        SELECT 2+(i-1) %% (%s-1), 2+(i-1) %% (%s-1), current_date-80-i %% 20,
          current_date-66-i %% 20, current_date-70-i %% 20
        FROM generate_series(1,%s) i""",(readers,copies,loans-1))
    conn.execute("INSERT INTO loans(reader_id,copy_id,issued_on,due_on) VALUES (2,2,current_date-20,current_date-6)")
    for table in ("readers","books","copies","loans"):
        print(table, conn.execute(f"SELECT count(*) AS n FROM {table}").fetchone()["n"])
