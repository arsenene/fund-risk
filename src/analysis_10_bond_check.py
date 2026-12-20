"""채권형 ETF 정기 점검: 기초지수 대비 듀레이션 차이·초과수익률·추적오차와 VaR 백테스트를 모의 한도로 판정.

단기자금형 정기 점검(monitor.py)과 같은 열 구조로 data/processed/monitor/bond_check.csv를 만든다.
기준일 2026-12-17, 비교 기준일 2026-11-30(단기자금 정기 점검과 같은 기간). 각 지표는 기준일까지 직전 250개 관측으로 계산한다.

- 듀레이션 차이: 같은 기간 ETF 총수익률과 기초지수 수익률을 각각 국고 3·5·10년 평균 금리 변화에 회귀해 구한
  실증 듀레이션의 차이(년). 운용역이 기초지수보다 금리 위험을 얼마나 더(덜) 지고 있는지 본다.
- 초과수익률: 직전 250일 ETF 총수익률(분배금 되돌려 넣은 추정) − 기초지수 수익률. 총수익지수 추종 상품만 판정.
- 추적오차: 직전 250일 주간 수익률 차이의 연율 표준편차. 총수익지수 추종 상품만 판정.
- VaR 초과: 직전 250개 검증일 중 99% VaR 초과 횟수(바젤 신호등). 상품 문제가 아니라 모형 점검 신호.
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
from monitor import change, status  # noqa: E402
from q import query  # noqa: E402

PROC = ROOT / "data" / "processed"
OUT = PROC / "monitor"
CUR, PREV = "2026-12-17", "2026-11-30"
WIN = 250
# metric, label, unit, direction, warn, limit, 적용 범위, 설명
CONFIG = [
    ("dur_gap", "기초지수 대비 듀레이션 차이", "years", "abs_high_bad", 0.5, 1.0, "전체",
     "ETF와 기초지수의 실증 듀레이션 차이(절댓값). 지수보다 금리 위험을 더(덜) 진 정도"),
    ("excess_250", "기초지수 대비 초과수익률(250일)", "ratio", "low_bad", -0.003, -0.01, "총수익지수",
     "분배금 되돌려 넣은 총수익률 − 기초지수. 보수 차감 후 값"),
    ("te_250", "추적오차(250일, 연율)", "ratio", "high_bad", 0.005, 0.01, "총수익지수",
     "주간 수익률 차이의 표준편차 × √52"),
    ("var_exc_250", "VaR 초과 횟수(250일)", "count", "count_high_bad", 5, 10, "전체",
     "99% VaR 초과 횟수. 바젤 신호등 황색 5회, 적색 10회. 상품 문제보다 모형 점검 신호"),
]
MATERIAL = {"years": 0.1, "ratio": 0.001, "count": 1}


def dur(y, dx):
    X = np.column_stack([np.ones(len(dx)), dx])
    b, *_ = np.linalg.lstsq(X, y, rcond=None)
    return -b[1] * 100


def metrics(x, lvl, vd, asof):
    """x: 상품의 bench_daily(일자 색인). 기준일까지 직전 WIN개 관측으로 지표 계산."""
    w = x.loc[:asof].tail(WIN)
    out = {}
    if len(w) >= 200:
        dl = lvl.reindex(w.index)
        ok = dl.notna() & ~w["dist"]
        out["dur_gap"] = dur(w.loc[ok, "r_tot"].values, dl[ok].values) - dur(w.loc[ok, "r_idx"].values, dl[ok].values)
        out["dur_fund"] = dur(w.loc[ok, "r_tot"].values, dl[ok].values)
        out["dur_idx"] = dur(w.loc[ok, "r_idx"].values, dl[ok].values)
        tot, bmk = (1 + w["r_tot"]).cumprod(), (1 + w["r_idx"]).cumprod()
        out["excess_250"] = tot.iat[-1] - bmk.iat[-1]
        wk = pd.DataFrame({"t": tot, "b": bmk}).resample("W-FRI").last().dropna()
        wk = pd.concat([pd.DataFrame({"t": [1.0], "b": [1.0]}), wk]).pct_change().dropna()
        out["te_250"] = float((wk["t"] - wk["b"]).std() * np.sqrt(52))
    v = vd.loc[:asof]
    v = v[~v["dist"]].tail(WIN)
    out["var_exc_250"] = int(v["exc"].sum()) if len(v) >= WIN else np.nan
    out["var_days"] = len(v)
    return out


def judge(v, direction, warn, lim):
    if v is None or pd.isna(v):
        return None
    if direction == "abs_high_bad":
        return status(abs(v), "high_bad", warn, lim)
    if direction == "count_high_bad":   # 바젤 신호등: 5회 이상 황색, 10회 이상 적색
        return "초과" if v >= lim else "주의" if v >= warn else "정상"
    return status(v, direction, warn, lim)


def main():
    vs = pd.read_csv(PROC / "var_summary.csv", dtype={"isu_cd": str})
    bs = pd.read_csv(PROC / "bench_summary.csv", dtype={"isu_cd": str})
    bd = pd.read_csv(PROC / "bench_daily.csv", dtype={"isu_cd": str}, parse_dates=["bas_dd"])
    vd = pd.read_csv(PROC / "var_daily.csv", dtype={"isu_cd": str}, parse_dates=["bas_dd"])
    rt = query("select bas_dd, series, value::float v from rate where series in ('ktb3y','ktb5y','ktb10y')")
    rt["bas_dd"] = pd.to_datetime(rt["bas_dd"])
    lvl = rt.pivot(index="bas_dd", columns="series", values="v").sort_index().ffill().mean(axis=1).diff()

    univ = vs[(vs.category == "채권") & (vs.last_date >= "2026-12-15")]
    idx = bs.drop_duplicates("isu_cd").set_index("isu_cd")[["idx_nm", "idx_type"]]
    rows = []
    for _, p in univ.iterrows():
        x = bd[bd.isu_cd == p.isu_cd].set_index("bas_dd").sort_index()
        v = vd[vd.isu_cd == p.isu_cd].set_index("bas_dd").sort_index()
        typ = idx["idx_type"].get(p.isu_cd, "없음")
        cur, prev = metrics(x, lvl, v, CUR), metrics(x, lvl, v, PREV)
        for m, label, unit, direction, warn, lim, scope, note in CONFIG:
            val, pval = cur.get(m, np.nan), prev.get(m, np.nan)
            reason = ""
            if scope == "총수익지수" and typ != "총수익":
                st_, pst = "해당없음", "해당없음"
                reason = f"기초지수({idx['idx_nm'].get(p.isu_cd, '없음')})가 총수익지수가 아니어서 판정하지 않음"
            elif pd.isna(val):
                st_, pst = "데이터부족", "데이터부족"
                reason = "기초지수 자료 또는 검증일이 부족함" if m != "var_exc_250" else "최근 VaR 검증일이 250일 미만(관측 부족)"
            else:
                st_ = judge(val, direction, warn, lim)
                pst = judge(pval, direction, warn, lim) if not pd.isna(pval) else None
            dir_ = "high_bad" if direction in ("abs_high_bad", "count_high_bad") else direction
            cv, pv = (abs(val), abs(pval)) if direction == "abs_high_bad" else (val, pval)
            ch = change(st_, pst, cv, pv, dir_, "ratio")
            if ch in ("초과 악화", "초과 개선") and not pd.isna(pv) and abs(cv - pv) < MATERIAL[unit]:
                ch = "유지"
            if m == "dur_gap" and not pd.isna(val):
                reason = f"ETF {cur['dur_fund']:.2f}년 · 기초지수 {cur['dur_idx']:.2f}년 (직전 {prev.get('dur_fund', np.nan):.2f}년 · {prev.get('dur_idx', np.nan):.2f}년)"
            rows.append({"asof": CUR, "prev_asof": PREV, "etf_cd": p.isu_cd, "isu_nm": p.isu_nm, "sub_category": "채권형",
                         "aum": p.aum_last, "metric": m, "label": label, "unit": unit, "warn": warn, "limit": lim,
                         "value": val, "status": st_, "reason": reason, "prev_value": pval, "prev_status": pst,
                         "change": ch, "data_check": ""})
    s = pd.DataFrame(rows)
    s.to_csv(OUT / "bond_check.csv", index=False, encoding="utf-8-sig")
    cfg = pd.DataFrame(CONFIG, columns=["metric", "label", "unit", "direction", "warn", "limit", "applies_to", "note"])
    cfg.to_csv(OUT / "bond_limits_config.csv", index=False, encoding="utf-8-sig")
    print(s.etf_cd.nunique(), "종")
    print(s.pivot_table(index="label", columns="status", values="etf_cd", aggfunc="count", fill_value=0).to_string())
    print(s.groupby("change").size().to_string())


if __name__ == "__main__":
    main()
