"""실증 듀레이션·스프레드 민감도(가벼운 성과요인분석).

NAV 일수익률 = a + b_rate·Δ금리(%p) + b_spr·Δ(AA-국고3년, %p) + e
  - 금리는 국고 1/3/5/10/30년·통안91일·CD91 중 단일회귀 R² 최고 만기 선택
  - 분배락 등 이상치: 1차 회귀 잔차가 -4σ 미만인 날 제외 후 재추정 (분배 데이터 없음 → 근사)
  - 듀레이션 = -b_rate × 100, 스프레드 듀레이션 = -b_spr × 100
  - 기간: 2025-01-02 ~ 2026-12-17, 관측 250일 이상 ETF
산출: data/processed/duration.csv
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from q import query  # noqa: E402

OUT = Path(__file__).resolve().parents[1] / "data" / "processed"
START, END = "2025-01-02", "2026-12-17"
TENORS = ["msb91", "cd91", "ktb1y", "ktb3y", "ktb5y", "ktb10y", "ktb30y"]


def ols(y, X):
    X = np.column_stack([np.ones(len(y)), X])
    b, *_ = np.linalg.lstsq(X, y, rcond=None)
    e = y - X @ b
    r2 = 1 - (e @ e) / ((y - y.mean()) @ (y - y.mean()))
    return b, e, r2


def main():
    r = query("select bas_dd, series, value::float v from rate where bas_dd between %s and %s",
              (START, END))
    w = r.pivot(index="bas_dd", columns="series", values="v").sort_index()
    w["spr"] = w["corp3y_aa"] - w["ktb3y"]
    w["level"] = w[["ktb3y", "ktb5y", "ktb10y"]].mean(axis=1)
    dw = w.diff()

    d = query("""select e.bas_dd, e.isu_cd, m.isu_nm, m.category, m.sub_category, e.nav::float nav,
                        e.net_asset::float aum
                   from etf_daily e join dim_etf m using (isu_cd)
                  where e.bas_dd between %s and %s and e.nav > 0
                  order by isu_cd, bas_dd""", (START, END))
    d["ret"] = d.groupby("isu_cd")["nav"].pct_change()
    rows = []
    for cd, x in d.groupby("isu_cd"):
        x = x.set_index("bas_dd").join(dw, how="inner").dropna(subset=["ret", "ktb3y", "spr"])
        if len(x) < 250:
            continue
        y = x["ret"].values
        best = None
        for t in TENORS:
            b, e, r2 = ols(y, x[[t]].values)
            if best is None or r2 > best[2]:
                best = (t, b, r2, e)
        t, _, _, e = best
        keep = e > -4 * e.std()
        xs = x[keep]
        b, e2, r2 = ols(xs["ret"].values, xs[[t, "spr"]].values)
        b1, _, r2_1 = ols(xs["ret"].values, xs[[t]].values)
        bl, _, r2_l = ols(xs["ret"].values, xs[["level"]].values)
        b1a, _, r2_1a = ols(x["ret"].values, x[[t]].values)  # 이상치 제거 전(실제 손실일 포함)
        bla, _, _ = ols(x["ret"].values, x[["level"]].values)
        rows.append({
            "isu_cd": cd, "isu_nm": x["isu_nm"].iat[0], "category": x["category"].iat[0],
            "sub_category": x["sub_category"].iat[0], "n": int(keep.sum()), "dropped": int((~keep).sum()),
            "aum_last": x["aum"].iat[-1], "tenor": t,
            "dur_1f": -b1[1] * 100, "r2_1f": r2_1,
            "dur_level": -bl[1] * 100, "r2_level": r2_l,
            "dur_1f_all": -b1a[1] * 100, "r2_1f_all": r2_1a, "dur_level_all": -bla[1] * 100,
            "dur": -b[1] * 100, "spr_dur": -b[2] * 100, "r2": r2,
            "vol_ann": xs["ret"].std() * np.sqrt(250),
            "intercept_ann": b[0] * 250,  # 회귀 절편(연율). 캐리로 단정하지 않음
        })
    out = pd.DataFrame(rows).sort_values("aum_last", ascending=False)
    out.to_csv(OUT / "duration.csv", index=False, encoding="utf-8-sig")
    pd.set_option("display.width", 250)
    print(len(out), "ETFs")
    print(out[out.category == "채권"].head(25)[["isu_nm", "tenor", "dur_1f", "dur_level", "r2_level", "spr_dur", "vol_ann"]].round(3).to_string())


if __name__ == "__main__":
    main()
