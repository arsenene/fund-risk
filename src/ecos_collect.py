"""한국은행 ECOS 시장금리(일별, 817Y002) 수집 -> rate.

  python src/ecos_collect.py --start 20200101 --end 20261217
"""
import argparse
import sys
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from config import ECOS_API_KEY, connect  # noqa: E402

SERIES = {  # series: 항목코드 (통계표 817Y002 시장금리 일별)
    "call": "010101000", "kofr": "010901000", "cd91": "010502000", "cp91": "010503000",
    "mmf7": "010501000", "msb91": "010400000", "msb1y": "010400001", "msb2y": "010400002",
    "ktb1y": "010190000", "ktb2y": "010195000", "ktb3y": "010200000", "ktb5y": "010200001",
    "ktb10y": "010210000", "ktb30y": "010230000", "kdb1y": "010260000",
    "corp3y_aa": "010300000", "corp3y_bbb": "010320000",
}


def fetch(item, start, end):
    url = (f"https://ecos.bok.or.kr/api/StatisticSearch/{ECOS_API_KEY}/json/kr/1/100000/"
           f"817Y002/D/{start}/{end}/{item}")
    data = requests.get(url, timeout=60).json()
    if "RESULT" in data:
        raise RuntimeError(data["RESULT"])
    for r in data["StatisticSearch"]["row"]:
        t = r["TIME"]
        yield f"{t[:4]}-{t[4:6]}-{t[6:]}", r["DATA_VALUE"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--start", default="20200101")
    ap.add_argument("--end", default="20261217")
    a = ap.parse_args()
    with connect() as c:
        for s, item in SERIES.items():
            rows = [(d, s, v) for d, v in fetch(item, a.start, a.end)]
            c.cursor().executemany(
                "INSERT INTO rate VALUES (%s,%s,%s) ON CONFLICT (series,bas_dd) DO UPDATE SET value=EXCLUDED.value",
                rows)
            print(f"{s}: {len(rows)}건 ({rows[0][0]} ~ {rows[-1][0]})")
        c.commit()


if __name__ == "__main__":
    main()
