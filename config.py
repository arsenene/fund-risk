import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent
load_dotenv(ROOT / ".env")

KRX_API_KEY = os.getenv("KRX_API_KEY", "")
ECOS_API_KEY = os.getenv("ECOS_API_KEY", "")

RAW = ROOT / "data" / "raw"
PROC = ROOT / "data" / "processed"
PDF_DIR = RAW / "pdf"              # ETF 구성종목(PDF) 원본 JSON: pdf/<종목코드>/<YYYYMMDD>.json
KRX_DAILY_DIR = RAW / "krx_etf_daily"

# 기존 etf-research 프로젝트 DB(ETF 일별·투자자별 자료)를 읽기 전용으로 사용
SRC_DB = os.getenv("SRC_DB", "etf_research")
DB = os.getenv("RISK_DB", "fund_risk")

PG = dict(
    host=os.getenv("PG_HOST", "localhost"),
    port=int(os.getenv("PG_PORT", "5432")),
    user=os.getenv("PG_USER", "postgres"),
    password=os.getenv("PG_PASSWORD", "postgres"),
)


def connect(dbname=DB, autocommit=False):
    import psycopg

    return psycopg.connect(**PG, dbname=dbname, autocommit=autocommit)


def isin(code: str) -> str:
    """국내 ETF 단축코드(6자리) -> ISIN (KR7 + 코드 + 00 + 검증숫자)."""
    body = f"KR7{code}00"
    digits = "".join(str(int(c, 36)) for c in body)
    total = 0
    for i, ch in enumerate(reversed(digits)):
        d = int(ch)
        if i % 2 == 0:
            d *= 2
            d = d - 9 if d > 9 else d
        total += d
    return body + str((10 - total % 10) % 10)
