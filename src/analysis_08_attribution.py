"""성과요인 분석: 수익률 기반 채권 요인 분해(캐리·금리·스프레드).

보유종목별 일별 가격과 벤치마크 자료가 없어, 펀드 NAV 수익률을 시장 요인으로 나누는 수익률 기반 방식을 쓴다.
  r_t = a + Σ b_k·Δ금리_k(CD91, 국고 3·10·30년) + b_s·Δ(AA−국고3년) + b_c·Δ(CP91−CD91) + e_t
- 계수는 그날 이전 250개 관측(분배락 추정일 제외)으로만 추정해 그날에 적용한다(미래 자료 미사용).
- 요인: 캐리 = a(금리가 움직이지 않았을 때의 하루 수익, 이자·롤다운), 금리 = Σ b_k·Δ금리_k,
        스프레드 = b_s·Δ(AA−국고3년) + b_c·Δ(CP91−CD91), 잔차 = r − (캐리+금리+스프레드)
- 신용물이 없는 국공채 상품(이름에 국고·국채·통안·국공채가 있고 회사·금융·은행·종합·크레딧·특수·단기채권이 없음)은
  스프레드 요인을 넣지 않는다(금리 요인과 겹쳐 생기는 허위 스프레드 효과 방지).
- 분배락 추정일(analysis_07_var 와 같은 판정)은 요인 분해에서 빼고 '분배락'으로 따로 집계한다.
- 기간 합계는 일별 값의 단순 합이다(복리 효과 미반영, 단기 구간에서 차이 작음).
산출: data/processed/attrib_monthly.csv, data/processed/attrib_periods.csv
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from analysis_07_var import DIST_FLOOR, DIST_K, DIST_MIN, END, RATES, WIN  # noqa: E402
from q import query  # noqa: E402

OUT = Path(__file__).resolve().parents[1] / "data" / "processed"
MIN_FIT = 200
RATE_F = ["cd91", "ktb3y", "ktb10y", "ktb30y"]
SPR_F = ["spr", "cpcd"]
PERIODS = {"2022 신용경색(2022.09~11)": ("2022-09-01", "2022-11-30"),
           "최근 1년(2025.12.18~2026.12.17)": ("2025-12-18", "2026-12-17")}


GOV = r"국고|국채|통안|국공채"
CREDIT = r"회사|금융|은행|종합|크레딧|특수|단기채권|머니마켓|CD|KOFR"


def decompose(z, gov=False):
    """z: ret + RATES 변화. 일별 요인과 분배락 여부. gov=True면 스프레드 요인 제외."""
    y = z["ret"].values
    cols = RATE_F if gov else RATE_F + SPR_F
    X = np.column_stack([np.ones(len(y)), z[cols].values])
    ri = [1 + cols.index(c) for c in RATE_F]
    si = [1 + cols.index(c) for c in SPR_F] if not gov else []
    n = len(y)
    dist = np.zeros(n, bool)
    out = np.full((n, 4), np.nan)      # carry, rate, spread, resid
    for i in range(DIST_MIN, n):
        idx = np.arange(max(0, i - WIN), i)
        idx = idx[~dist[idx]]
        b, *_ = np.linalg.lstsq(X[idx], y[idx], rcond=None)
        e = y[idx] - X[idx] @ b
        sd = np.median(np.abs(e - np.median(e))) * 1.4826
        if y[i] - X[i] @ b < -DIST_K * sd and y[i] < DIST_FLOOR:
            dist[i] = True
            continue
        if len(idx) < MIN_FIT:        # 계수 추정 관측이 200개 이상 쌓인 뒤부터 분해(분배락일 제외로 250 미만일 수 있음)
            continue
        carry = b[0]
        rate = X[i, ri] @ b[ri]
        spread = X[i, si] @ b[si] if si else 0.0
        out[i] = (carry, rate, spread, y[i] - carry - rate - spread)
    f = pd.DataFrame(out, index=z.index, columns=["carry", "rate", "spread", "resid"])
    f["ret"] = y
    f["dist"] = dist
    return f


def main():
    rt = query("select bas_dd, series, value::float v from rate where bas_dd <= %s", (END,))
    w = rt.pivot(index="bas_dd", columns="series", values="v").sort_index()
    w["spr"] = w["corp3y_aa"] - w["ktb3y"]
    w["cpcd"] = w["cp91"] - w["cd91"]
    w.index = pd.to_datetime(w.index)
    w = w[RATES].ffill()

    d = query("""select e.bas_dd, e.isu_cd, m.isu_nm, m.category, m.sub_category,
                        e.nav::float nav, e.net_asset::float aum
                   from etf_daily e join dim_etf m using (isu_cd)
                  where e.nav > 0 and e.bas_dd <= %s order by isu_cd, bas_dd""", (END,))
    d["bas_dd"] = pd.to_datetime(d["bas_dd"])
    d = d[~d["isu_nm"].str.contains("리츠")]

    monthly, periods = [], []
    for cd, x in d.groupby("isu_cd"):
        x = x.set_index("bas_dd").sort_index()
        z = pd.concat([x["nav"].pct_change().rename("ret"), w.reindex(x.index, method="ffill").diff()], axis=1).dropna()
        if len(z) < WIN + 20:
            continue
        nm = x["isu_nm"].iat[-1]
        gov = bool(pd.Series([nm]).str.contains(GOV).iat[0]) and not bool(pd.Series([nm]).str.contains(CREDIT).iat[0])
        f = decompose(z, gov)
        f["dist_ret"] = f["ret"].where(f["dist"], 0.0)
        g = f.dropna(subset=["carry"]).copy()
        # 분배락일은 요인 분해 대상에서 빠지므로 월 합계에 별도 열로 더한다
        g = pd.concat([g, f[f["dist"]].assign(carry=0.0, rate=0.0, spread=0.0, resid=0.0)]).sort_index()
        meta = dict(gov_only=gov, isu_cd=cd, isu_nm=x["isu_nm"].iat[-1], category=x["category"].iat[-1],
                    sub_category=x["sub_category"].iat[-1], aum_last=x["aum"].iat[-1])
        m = g.groupby(g.index.to_period("M"))[["ret", "carry", "rate", "spread", "resid", "dist_ret"]].sum()
        m["days"] = g.groupby(g.index.to_period("M")).size()
        m = m.reset_index().rename(columns={"bas_dd": "month"})
        m["month"] = m["month"].astype(str)
        monthly.append(m.assign(**meta))
        for name, (a, b) in PERIODS.items():
            p = g.loc[a:b]
            if len(p) < 20:
                continue
            nav = x["nav"].loc[a:b]
            base = x["nav"][x.index < pd.Timestamp(a)]
            periods.append({**meta, "period": name, "days": len(p),
                            "ret_sum": p["ret"].sum(),
                            "ret_compound": nav.iloc[-1] / base.iloc[-1] - 1 if len(base) else np.nan,
                            "carry": p["carry"].sum(), "rate": p["rate"].sum(), "spread": p["spread"].sum(),
                            "resid": p["resid"].sum(), "dist": p["dist_ret"].sum(),
                            "resid_abs_share": p["resid"].abs().sum() / max(p[["carry", "rate", "spread", "resid"]].abs().sum().sum(), 1e-12)})

    mo = pd.concat(monthly)
    cols = ["ret", "carry", "rate", "spread", "resid", "dist_ret"]
    mo[cols] = mo[cols].round(7)
    mo.to_csv(OUT / "attrib_monthly.csv", index=False, encoding="utf-8-sig")
    pe = pd.DataFrame(periods).sort_values(["period", "aum_last"], ascending=[True, False])
    pe.to_csv(OUT / "attrib_periods.csv", index=False, encoding="utf-8-sig")
    pd.set_option("display.width", 250)
    print(mo.isu_cd.nunique(), "ETFs,", len(mo), "rows")
    pe["grp"] = pe.sub_category.map({"머니마켓": "머니마켓", "단기채": "단기채", "CD금리": "금리연동", "KOFR": "금리연동"}).fillna("채권형")
    print(pe.groupby(["period", "grp"])[["ret_sum", "carry", "rate", "spread", "resid", "dist"]].median().mul(100).round(3).to_string())


if __name__ == "__main__":
    main()
