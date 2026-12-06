"""Run schema.sql + queries.sql in an in-memory SQLite DB (no install needed).

    python run_sql.py
"""
import shutil
import sqlite3
import subprocess
from pathlib import Path

here = Path(__file__).parent
sql = (here / "schema.sql").read_text() + "\n" + (here / "queries.sql").read_text()

if shutil.which("sqlite3"):
    # The sqlite3 CLI understands .print and formats tables nicely.
    subprocess.run(["sqlite3", "-header", "-column", ":memory:"], input=sql, text=True)
else:
    # Python fallback: feed lines until sqlite3 says a statement is complete.
    con = sqlite3.connect(":memory:", isolation_level=None)  # we manage BEGIN/COMMIT
    buf = ""
    for line in sql.splitlines():
        if line.startswith(".print"):
            print(line.split(" ", 1)[1].strip("'").replace("\\n", "\n"))
            continue
        buf += line + "\n"
        if sqlite3.complete_statement(buf):
            cur = con.execute(buf)
            buf = ""
            if cur.description:
                print(" | ".join(c[0] for c in cur.description))
                for row in cur.fetchall():
                    print(" | ".join(str(v) for v in row))
