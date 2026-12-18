"""data/raw/pdf/<종목코드>/<YYYYMMDD>.json -> pdf_holding (전체 다시 적재)."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from config import PDF_DIR, connect  # noqa: E402


def num(v):
    try:
        return float(str(v).replace(",", ""))
    except (TypeError, ValueError):
        return None


def rows():
    for f in sorted(PDF_DIR.glob("*/*.json")):
        etf, day = f.parent.name, f.stem
        try:
            recs = json.loads(f.read_text(encoding="utf-8") or "[]")
        except json.JSONDecodeError:
            continue
        for i, r in enumerate(recs):
            yield (f"{day[:4]}-{day[4:6]}-{day[6:]}", etf, i, r.get("COMPST_ISU_CD"), r.get("COMPST_ISU_NM"),
                   r.get("MKT_ID") or None, r.get("SECUGRP_ID") or None, num(r.get("COMPST_ISU_CU1_SHRS")),
                   num(r.get("VALU_AMT")), num(r.get("COMPST_AMT")), num(r.get("COMPST_RTO")))


with connect() as c:
    c.execute("TRUNCATE pdf_holding")
    n = 0
    with c.cursor().copy("COPY pdf_holding FROM STDIN") as cp:
        for r in rows():
            cp.write_row(r)
            n += 1
    c.commit()
    print(f"pdf_holding: {n:,}행")
