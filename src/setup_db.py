"""fund_risk DB 생성과 스키마 적용."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from config import DB, ROOT, connect  # noqa: E402

with connect("postgres", autocommit=True) as c:
    if not c.execute("SELECT 1 FROM pg_database WHERE datname=%s", (DB,)).fetchone():
        c.execute(f'CREATE DATABASE "{DB}"')
        print("DB 생성:", DB)
with connect() as c:
    for f in sorted((ROOT / "sql").glob("0*.sql")):
        c.execute(f.read_text(encoding="utf-8"))
        print("적용:", f.name)
