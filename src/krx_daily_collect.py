"""KRX OPEN API ETF 일별매매정보: etf-research 이후 기간(2026-12-01 ~)을 받아 etf_daily에 추가.

  python src/krx_daily_collect.py --start 20261201 --end 20261217
"""
import argparse
import datetime as dt
import json
import sys
import time
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from config import KRX_API_KEY, KRX_DAILY_DIR, connect  # noqa: E402

URL = "https://data-dbg.krx.co.kr/svc/apis/etp/etf_bydd_trd"
F = {"TDD_CLSPRC": "close", "NAV": "nav", "ACC_TRDVOL": "trd_vol", "ACC_TRDVAL": "trd_val",
     "MKTCAP": "mktcap", "INVSTASST_NETASST_TOTAMT": "net_asset", "LIST_SHRS": "list_shrs"}


def num(v):
    try:
        return float(str(v).replace(",", ""))
    except (TypeError, ValueError):
        return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--start", default="20261201")
    ap.add_argument("--end", default="20261217")
    a = ap.parse_args()
    KRX_DAILY_DIR.mkdir(parents=True, exist_ok=True)
    d = dt.datetime.strptime(a.start, "%Y%m%d").date()
    end = dt.datetime.strptime(a.end, "%Y%m%d").date()
    with connect() as c:
        univ = {r[0] for r in c.execute("SELECT isu_cd FROM dim_etf")}
        n = 0
        while d <= end:
            day = d.strftime("%Y%m%d")
            if d.weekday() < 5:
                path = KRX_DAILY_DIR / f"{day}.json"
                if not path.exists():
                    for k in range(5):
                        try:
                            r = requests.get(URL, headers={"AUTH_KEY": KRX_API_KEY},
                                             params={"basDd": day}, timeout=90)
                            r.raise_for_status()
                            break
                        except requests.RequestException as e:
                            print("  재시도", day, e)
                            time.sleep(10 * (k + 1))
                    else:
                        raise SystemExit(f"{day} 수집 실패")
                    path.write_text(r.text, encoding="utf-8")
                    time.sleep(0.3)
                rows = json.loads(path.read_text(encoding="utf-8")).get("OutBlock_1", [])
                for x in rows:
                    if x["ISU_CD"] in univ and num(x.get("TDD_CLSPRC")) is not None:
                        c.execute(
                            f"""INSERT INTO etf_daily (bas_dd, isu_cd, {', '.join(F.values())})
                                VALUES (%s,%s,{','.join(['%s'] * len(F))})
                                ON CONFLICT (bas_dd, isu_cd) DO NOTHING""",
                            (d, x["ISU_CD"], *[num(x.get(k)) for k in F]))
                        n += 1
                print(day, len(rows))
            d += dt.timedelta(days=1)
        c.execute("""UPDATE dim_etf e SET last_seen = m FROM
                     (SELECT isu_cd, max(bas_dd) m FROM etf_daily GROUP BY 1) x
                     WHERE x.isu_cd = e.isu_cd""")
        c.commit()
        print("적재", n)


if __name__ == "__main__":
    main()
