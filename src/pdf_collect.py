"""ETF 구성종목(PDF, Portfolio Deposit File) 수집 -> data/raw/pdf/<종목코드>/<YYYYMMDD>.json

KRX 정보데이터시스템(로그인 필요, .env의 KRX_ID/KRX_PW) 화면 [13108]과 같은 자료.
받은 날짜는 파일로 남기므로 중간에 끊겨도 다시 실행하면 이어서 받는다.

대상: 국내 단기자금·채권 ETF (해외 채권 제외)
시점: (1) 최신일 (2) 위기 구간 일별 (3) 상장 기간의 월말
  python src/pdf_collect.py              # 전체
  python src/pdf_collect.py --phase 1    # 단계 지정
"""
import argparse
import re
import datetime as dt
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from config import PDF_DIR, SRC_DB, connect, isin  # noqa: E402

FOREIGN = r"미국|글로벌|중국|달러|유로|일본|인도|해외|이머징|선진|베트남|브라질|원유|금현물"
LATEST = "20261217"
# 위기 구간: 2022년 레고랜드 사태 전후, 2025년 연말 대규모 유출 전후, 최근
WINDOWS = [("20221004", "20221130"), ("20251201", "20260109")]
CREDIT = r"회사채|금융채|은행채|크레딧|종합채권|전단채|단기채|머니마켓|CD|KOFR|통안|특수은행"


def universe():
    with connect(SRC_DB) as c, c.cursor() as cur:
        cur.execute(
            f"""SELECT isu_cd, isu_nm, category, first_seen, last_seen FROM dim_etf
                WHERE category IN ('단기자금','채권') AND isu_nm !~ '{FOREIGN}'
                ORDER BY isu_cd"""
        )
        etfs = cur.fetchall()
        cur.execute("SELECT DISTINCT bas_dd FROM fact_etf_daily ORDER BY 1")
        days = [r[0] for r in cur.fetchall()]
    return etfs, days


def weekdays(a, b):
    d = dt.datetime.strptime(a, "%Y%m%d").date()
    e = dt.datetime.strptime(b, "%Y%m%d").date()
    while d <= e:
        if d.weekday() < 5:
            yield d
        d += dt.timedelta(days=1)


def plan(phase):
    etfs, days = universe()
    month_end = {}
    for d in days:
        month_end[(d.year, d.month)] = d  # 달마다 마지막 거래일
    month_end = sorted(month_end.values())
    tasks = []
    for code, name, cat, first, last in etfs:
        alive_now = last >= dt.date(2026, 11, 30)
        if phase in (0, 1) and alive_now:
            tasks.append((1, code, LATEST))
        if phase in (0, 2) and (cat == "단기자금" or re.search(CREDIT, name)):
            for a, b in WINDOWS:
                for d in weekdays(a, b):
                    end = dt.date(2026, 12, 17) if alive_now else last
                    if first <= d <= end:
                        tasks.append((2, code, d.strftime("%Y%m%d")))
        if phase in (0, 3):
            for d in month_end:
                if first <= d <= last:
                    tasks.append((3, code, d.strftime("%Y%m%d")))
    order = {1: 0, 3: 1, 2: 2}  # 최신 -> 월말 -> 위기 구간 일별
    tasks.sort(key=lambda t: (order[t[0]], t[1], t[2]))
    return tasks


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--phase", type=int, default=0)
    ap.add_argument("--sleep", type=float, default=0.25)
    ap.add_argument("--workers", type=int, default=2)
    args = ap.parse_args()

    from pykrx.website.krx.etx.core import PDF  # 로그인은 pykrx가 KRX_ID/KRX_PW로 처리

    tasks = plan(args.phase)
    todo = [t for t in tasks if not (PDF_DIR / t[1] / f"{t[2]}.json").exists()]
    print(f"전체 {len(tasks)}건, 남은 {len(todo)}건", flush=True)
    from concurrent.futures import ThreadPoolExecutor

    def get(task):
        ph, code, day = task
        path = PDF_DIR / code / f"{day}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        api = PDF()
        for attempt in range(4):
            try:
                df = api.fetch(day, isin(code))
                path.write_text(df.to_json(orient="records", force_ascii=False), encoding="utf-8")
                break
            except Exception as e:  # 네트워크·세션 오류는 잠시 쉬고 다시
                print(f"  재시도 {attempt + 1} {code} {day}: {e}", flush=True)
                time.sleep(5 * (attempt + 1))
        time.sleep(args.sleep)

    with ThreadPoolExecutor(max_workers=args.workers) as ex:
        for i, _ in enumerate(ex.map(get, todo), 1):
            if i % 200 == 0:
                print(f"{i}/{len(todo)}", flush=True)
    print("완료", flush=True)


if __name__ == "__main__":
    main()
