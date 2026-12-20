"""기초지수 대비 성과 평가: 초과수익률, 추적오차, 정보비율, 변동성, 최대낙폭, 분배락 확인.

입력: etf_daily NAV, data/raw/krx_idx/*.csv (KRX ETF 일별매매정보의 기초지수 이름·종가), rate(cd91)
산출: data/processed/bench_summary.csv (상품×기간), data/processed/bench_daily.csv (일별 NAV·지수·총수익 추정)

- 분배금 원자료가 없으므로 총수익률은 추정한다. 기초지수가 총수익지수인 상품에서
  NAV 수익률이 지수 수익률보다 0.1% 넘게, 그리고 평소 추적 차이(직전 120일 MAD)의 6배 넘게 낮은 날을 분배락일로 보고, 그날 수익률을 지수 수익률로 바꾼다.
  가격지수·이름에 유형이 없는 지수는 분배락을 확인할 수 없어 VaR 분석의 분배락 추정일을 쓴다.
- 지수 값은 소수 둘째 자리까지라 단기자금 지수는 일별 변화의 반올림 오차가 크다.
  추적오차는 주간(금요일) 수익률 차이로 계산한다.
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
from q import query  # noqa: E402

PROC = ROOT / "data" / "processed"
IDX = ROOT / "data" / "raw" / "krx_idx"
GAP = -0.001
GAP_K = 6
PERIODS = {"최근 1년(2025.12.18~2026.12.17)": ("2025-12-18", "2026-12-17"),
           "2022 신용경색(2022.09~11)": ("2022-09-01", "2022-11-30")}


def idx_type(nm):
    if not isinstance(nm, str) or not nm:
        return "없음"
    if any(k in nm for k in ("총수익", "TR", "Total", "KOFR")):
        return "총수익"
    if any(k in nm for k in ("시장가격", "PR", "선물")):
        return "가격"
    return "명시 없음"


def mdd(level):
    return float((level / level.cummax() - 1).min())


def main():
    v = pd.read_csv(PROC / "var_summary.csv", dtype={"isu_cd": str})
    vd = pd.read_csv(PROC / "var_daily.csv", dtype={"isu_cd": str}, usecols=["bas_dd", "isu_cd", "dist"])
    vd["bas_dd"] = pd.to_datetime(vd["bas_dd"])
    ix = pd.concat([pd.read_csv(f, dtype={"isu_cd": str, "bas_dd": str}) for f in sorted(IDX.glob("*.csv"))])
    ix = ix[ix.isu_cd.isin(v.isu_cd)]
    ix["idx"] = pd.to_numeric(ix["idx"].astype(str).str.replace(",", ""), errors="coerce")
    ix = ix[ix["idx"] > 0]
    ix["bas_dd"] = pd.to_datetime(ix["bas_dd"])
    nav = query("select bas_dd, isu_cd, nav::float nav from etf_daily where nav > 0 and bas_dd >= '2022-06-01' and bas_dd <= '2026-12-17'")
    nav["bas_dd"] = pd.to_datetime(nav["bas_dd"])
    cd = query("select bas_dd, value::float v from rate where series = 'cd91'")
    cd["bas_dd"] = pd.to_datetime(cd["bas_dd"])
    cd = cd.set_index("bas_dd")["v"].sort_index()

    days, rows = [], []
    for _, p in v.iterrows():
        x = nav[nav.isu_cd == p.isu_cd].merge(ix[ix.isu_cd == p.isu_cd][["bas_dd", "idx_nm", "idx"]], on="bas_dd")
        x = x.sort_values("bas_dd").set_index("bas_dd")
        if len(x) < 40:
            continue
        nm = x["idx_nm"].iat[-1]
        typ = idx_type(nm)
        # 지수 자료가 빠진 날이 있으면 두 관측 사이의 누적 수익률로 비교한다
        x["r_nav"] = x["nav"].pct_change()
        x["r_idx"] = x["idx"].pct_change()
        x = x.dropna(subset=["r_nav", "r_idx"])
        model = vd[vd.isu_cd == p.isu_cd].set_index("bas_dd")["dist"].reindex(x.index).fillna(False).astype(bool)
        gap = x["r_nav"] - x["r_idx"]
        if typ == "총수익":
            # 평소 추적 차이(직전 120일 MAD)의 6배를 넘고 −0.1%보다 큰 괴리만 분배락으로 본다
            sd = gap.rolling(120, min_periods=20).apply(lambda g: np.median(np.abs(g - np.median(g))), raw=True).shift(1) * 1.4826
            x["dist"] = (gap < GAP) & (gap < -GAP_K * sd.fillna(0))
        else:
            x["dist"] = model
        x["dist_model"] = model
        x["r_tot"] = np.where(x["dist"], x["r_idx"], x["r_nav"])
        x["isu_cd"] = p.isu_cd
        days.append(x.reset_index()[["bas_dd", "isu_cd", "nav", "idx", "r_nav", "r_idx", "r_tot", "dist", "dist_model"]])
        for name, (a, b) in PERIODS.items():
            y = x.loc[a:b]
            if len(y) < 40:
                continue
            tot = (1 + y["r_tot"]).cumprod()
            bmk = (1 + y["r_idx"]).cumprod()
            wk = pd.DataFrame({"t": tot, "b": bmk}).resample("W-FRI").last().dropna()
            wk = pd.concat([pd.DataFrame({"t": [1.0], "b": [1.0]}), wk]).pct_change().dropna()
            ann = 250 / len(y)
            te = float((wk["t"] - wk["b"]).std() * np.sqrt(52))
            r_tot, r_idx = tot.iat[-1] - 1, bmk.iat[-1] - 1
            vol = float(y["r_tot"].std() * np.sqrt(250))
            rf = float(cd.reindex(y.index, method="ffill").mean() / 100)
            ex_ann = (1 + r_tot) ** ann - (1 + r_idx) ** ann
            rows.append({
                "isu_cd": p.isu_cd, "isu_nm": p.isu_nm, "category": p.category, "sub_category": p.sub_category,
                "aum_last": p.aum_last, "last_date": p.last_date, "idx_nm": nm, "idx_type": typ,
                "period": name, "days": len(y),
                "ret_nav": float((1 + y["r_nav"]).prod() - 1), "ret_tot": r_tot, "ret_idx": r_idx,
                "excess": r_tot - r_idx, "te": te, "ir": ex_ann / te if te > 0 else np.nan,
                "vol": vol, "sharpe": ((1 + r_tot) ** ann - 1 - rf) / vol if vol > 0 else np.nan,
                "mdd": mdd(tot), "mdd_idx": mdd(bmk), "rf": rf,
                "dist_days": int(y["dist"].sum()), "dist_model_days": int(y["dist_model"].sum()),
                "dist_both": int((y["dist"] & y["dist_model"]).sum()),
            })

    s = pd.DataFrame(rows).sort_values(["period", "aum_last"], ascending=[True, False])
    s.to_csv(PROC / "bench_summary.csv", index=False, encoding="utf-8-sig")
    d = pd.concat(days)
    d = d[d.bas_dd >= "2022-08-01"]
    for c in ["r_nav", "r_idx", "r_tot"]:
        d[c] = d[c].round(7)
    d.to_csv(PROC / "bench_daily.csv", index=False, encoding="utf-8-sig")
    print(s.groupby(["period", "idx_type"]).size())
    t = s[s.idx_type == "총수익"]
    print("분배락 확인(총수익지수):", t.dist_days.sum(), "모형 추정:", t.dist_model_days.sum(), "일치:", t.dist_both.sum())


if __name__ == "__main__":
    main()
