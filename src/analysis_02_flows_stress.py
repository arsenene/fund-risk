"""유출입·유동성 통계와 2022 레고랜드 구간 재현 (KRX 일별 + ECOS 금리, 관측치만 사용).

산출:
  data/processed/flows_daily.csv          ETF·일자별 순유출입(좌수 변화 × NAV)
  data/processed/liquidity_stats.csv      ETF별 최악 1/5/20일 순유출(% 직전 순자산), 연말 유출
  data/processed/stress_2022_rates.csv    2022-09~2023-01 단기금리·스프레드
  data/processed/stress_2022_etf.csv      같은 구간 단기자금 ETF 순자산·유출입·NAV 수익률
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from q import query  # noqa: E402

OUT = Path(__file__).resolve().parents[1] / "data" / "processed"
OUT.mkdir(parents=True, exist_ok=True)


def load_daily():
    d = query("""
        select e.bas_dd, e.isu_cd, m.isu_nm, m.category, m.sub_category,
               e.nav::float nav, e.close::float close, e.list_shrs::float shrs,
               e.net_asset::float aum, e.trd_val::float trd_val
          from etf_daily e join dim_etf m using (isu_cd)
         where e.nav is not null and e.list_shrs is not null
         order by e.isu_cd, e.bas_dd""")
    d["bas_dd"] = pd.to_datetime(d["bas_dd"])
    g = d.groupby("isu_cd")
    d["aum_prev"] = g["aum"].shift()
    d["flow"] = (d["shrs"] - g["shrs"].shift()) * d["nav"]
    d["flow_pct"] = d["flow"] / d["aum_prev"]
    d["ret_nav"] = d["nav"] / g["nav"].shift() - 1
    return d


def rolling_flow(d, n):
    # n영업일 누적 순유출입 / n일 전 순자산
    g = d.groupby("isu_cd")
    base = g["aum"].shift(n)
    cum = g["flow"].transform(lambda s: s.rolling(n, min_periods=n).sum())
    return cum / base


def liquidity_stats(d):
    d = d.copy()
    for n in (5, 20):
        d[f"flow_{n}d"] = rolling_flow(d, n)
    rows = []
    for cd, x in d.groupby("isu_cd"):
        x = x[x["aum_prev"] >= 1e10]  # 순자산 100억 미만 구간 제외(비율 왜곡)
        if len(x) < 120:
            continue
        r = {"isu_cd": cd, "isu_nm": x["isu_nm"].iat[0], "category": x["category"].iat[0],
             "sub_category": x["sub_category"].iat[0], "days": len(x),
             "aum_last": x["aum"].iat[-1], "last_dd": x["bas_dd"].iat[-1].date()}
        for col, n in (("flow_pct", 1), ("flow_5d", 5), ("flow_20d", 20)):
            s = x[col].dropna()
            if s.empty:
                continue
            i = s.idxmin()
            r[f"worst_{n}d"] = s.min()
            r[f"worst_{n}d_dd"] = x.loc[i, "bas_dd"].date()
            r[f"p01_{n}d"] = s.quantile(0.01)
            r[f"p05_{n}d"] = s.quantile(0.05)
        # 연말 유출: 12/10 전후 기준 → 다음해 1/5 전후까지 누적
        ye = []
        for y in range(2020, 2026):
            a = x[(x["bas_dd"] >= f"{y}-12-01") & (x["bas_dd"] <= f"{y+1}-01-10")]
            if len(a) < 10:
                continue
            base = a["aum_prev"].iat[0]
            cum = a["flow"].cumsum() / base
            ye.append((y, cum.min()))
        for y, v in ye:
            r[f"ye{y}"] = v
        rows.append(r)
    return pd.DataFrame(rows)


def rates_2022():
    r = query("""select bas_dd, series, value::float v from rate
                  where bas_dd between '2022-08-01' and '2023-02-28'""")
    r["bas_dd"] = pd.to_datetime(r["bas_dd"])
    w = r.pivot(index="bas_dd", columns="series", values="v").sort_index()
    w["cp_cd_bp"] = (w["cp91"] - w["cd91"]) * 100
    w["aa_ktb3_bp"] = (w["corp3y_aa"] - w["ktb3y"]) * 100
    w["cd_msb_bp"] = (w["cd91"] - w["msb91"]) * 100
    return w


def etf_2022(d):
    m = d[(d["category"] == "단기자금") &
          (d["bas_dd"] >= "2022-08-01") & (d["bas_dd"] <= "2023-02-28")]
    agg = m.groupby("bas_dd").agg(aum=("aum", "sum"), flow=("flow", "sum"),
                                  n=("isu_cd", "nunique")).reset_index()
    agg["flow_cum_from_1004"] = agg["flow"].where(agg["bas_dd"] >= "2022-10-04", 0).cumsum()
    per = (m.groupby(["isu_cd", "isu_nm", "sub_category"])
             .apply(lambda x: pd.Series({
                 "aum_0930": x.loc[x["bas_dd"] <= "2022-09-30", "aum"].iloc[-1] if (x["bas_dd"] <= "2022-09-30").any() else np.nan,
                 "aum_1130": x.loc[x["bas_dd"] <= "2022-11-30", "aum"].iloc[-1] if (x["bas_dd"] <= "2022-11-30").any() else np.nan,
                 "flow_1004_1130": x.loc[(x["bas_dd"] >= "2022-10-04") & (x["bas_dd"] <= "2022-11-30"), "flow"].sum(),
                 "navret_1004_1130": (1 + x.loc[(x["bas_dd"] >= "2022-10-04") & (x["bas_dd"] <= "2022-11-30"), "ret_nav"]).prod() - 1,
                 "min_dret": x.loc[(x["bas_dd"] >= "2022-10-04") & (x["bas_dd"] <= "2022-12-30"), "ret_nav"].min(),
             }), include_groups=False).reset_index())
    return agg, per


def main():
    d = load_daily()
    d[["bas_dd", "isu_cd", "isu_nm", "category", "sub_category", "aum", "flow", "flow_pct", "ret_nav"]] \
        .to_csv(OUT / "flows_daily.csv", index=False, encoding="utf-8-sig")
    ls = liquidity_stats(d)
    ls.to_csv(OUT / "liquidity_stats.csv", index=False, encoding="utf-8-sig")
    w = rates_2022()
    w.to_csv(OUT / "stress_2022_rates.csv", encoding="utf-8-sig")
    agg, per = etf_2022(d)
    agg.to_csv(OUT / "stress_2022_etf_agg.csv", index=False, encoding="utf-8-sig")
    per.to_csv(OUT / "stress_2022_etf.csv", index=False, encoding="utf-8-sig")

    pd.set_option("display.width", 250)
    pd.set_option("display.max_columns", 30)
    mm = ls[ls["category"] == "단기자금"].sort_values("aum_last", ascending=False).head(15)
    cols = ["isu_nm", "aum_last", "worst_1d", "worst_1d_dd", "p01_1d", "worst_5d", "worst_5d_dd",
            "worst_20d", "worst_20d_dd", "ye2022", "ye2023", "ye2024", "ye2025"]
    print(mm[[c for c in cols if c in mm]].round(4).to_string())
    print(w[["cd91", "cp91", "msb91", "cp_cd_bp", "aa_ktb3_bp", "cd_msb_bp"]]
          .loc["2022-09-26":"2023-01-31"].iloc[::5].round(3).to_string())
    print(per.sort_values("aum_0930", ascending=False).head(12).round(5).to_string())


if __name__ == "__main__":
    main()
