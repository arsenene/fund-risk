"""etf-research DB에서 국내 단기자금·채권 ETF의 일별·투자자별 자료를 복사한다(2020-01 ~ 2026-11).

같은 PostgreSQL 서버의 다른 DB라서 파이썬으로 읽어 COPY로 넣는다.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from config import SRC_DB, connect  # noqa: E402

FOREIGN = r"미국|글로벌|중국|달러|유로|일본|인도|해외|이머징|선진|베트남|브라질|원유|금현물"
UNIV = f"(SELECT isu_cd FROM dim_etf WHERE category IN ('단기자금','채권') AND isu_nm !~ '{FOREIGN}')"

JOBS = [
    ("dim_etf", f"""SELECT isu_cd, isu_nm, category, sub_category, brand, underlying_idx, total_fee_bp,
                           first_seen, last_seen FROM dim_etf WHERE isu_cd IN {UNIV}"""),
    ("etf_daily", f"""SELECT bas_dd, isu_cd, close_prc, nav, trd_vol, trd_val, mktcap, net_asset, list_shrs
                      FROM fact_etf_daily WHERE isu_cd IN {UNIV}"""),
    ("etf_investor", f"""SELECT bas_dd, isu_cd, investor, net_val FROM fact_etf_investor
                         WHERE isu_cd IN {UNIV}"""),
]

with connect(SRC_DB) as src, connect() as dst:
    for table, sql in JOBS:
        rows = src.execute(sql).fetchall()
        dst.execute(f"TRUNCATE {table}")
        with dst.cursor().copy(f"COPY {table} FROM STDIN") as cp:
            for r in rows:
                cp.write_row(r)
        print(f"{table}: {len(rows):,}건")
    dst.commit()
