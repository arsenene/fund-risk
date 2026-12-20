"""KRX OPEN API ETF 일별매매정보에서 기초지수(이름·종가)를 받아 data/raw/krx_idx/{일자}.csv로 저장.

  python src/krx_idx_collect.py --start 20220103 --end 20261130
최근 일자부터 거꾸로 받는다. 이미 받은 일자는 건너뛴다.
"""
import argparse
import csv
import datetime as dt
import sys
import time
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from config import KRX_API_KEY  # noqa: E402

URL = "https://data-dbg.krx.co.kr/svc/apis/etp/etf_bydd_trd"
OUT = ROOT / "data" / "raw" / "krx_idx"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--start", default="20220103")
    ap.add_argument("--end", default="20261130")
    a = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    s = dt.datetime.strptime(a.start, "%Y%m%d").date()
    d = dt.datetime.strptime(a.end, "%Y%m%d").date()
    while d >= s:
        day = d.strftime("%Y%m%d")
        path = OUT / f"{day}.csv"
        if d.weekday() < 5 and not path.exists():
            for k in range(5):
                try:
                    r = requests.get(URL, headers={"AUTH_KEY": KRX_API_KEY}, params={"basDd": day}, timeout=90)
                    r.raise_for_status()
                    rows = r.json().get("OutBlock_1", [])
                    break
                except (requests.RequestException, ValueError) as e:
                    print("재시도", day, e, flush=True)
                    time.sleep(10 * (k + 1))
            else:
                raise SystemExit(f"{day} 수집 실패")
            with path.open("w", newline="", encoding="utf-8") as f:
                w = csv.writer(f)
                w.writerow(["bas_dd", "isu_cd", "idx_nm", "idx"])
                for x in rows:
                    w.writerow([day, x["ISU_CD"], x.get("IDX_IND_NM", ""), x.get("OBJ_STKPRC_IDX", "")])
            print(day, len(rows), flush=True)
            time.sleep(0.3)
        d -= dt.timedelta(days=1)


if __name__ == "__main__":
    main()
