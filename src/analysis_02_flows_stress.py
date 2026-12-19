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


DATED = r"\d{2}-\d{2}|만기"  # 만기형·만기자동연장 ETF: 만기 청산·롤오버로 좌수가 줄어 환매 압력과 다르다


def liquidity_stats(d):
    """환매 압력 = 상장좌수 감소율 (1 - 좌수_t / 좌수_{t-n}).

    좌수×NAV 기반 추정 순유출을 n일 전 순자산으로 나누면 좌수와 순자산의 반영일이 하루 어긋날 때
    100%를 넘는 값이 나온다(예: SOL 머니마켓액티브 2025.01.22 순자산 먼저 감소, 좌수는 다음 날).
    좌수 감소율은 반영일 차이와 무관하므로 환매 충격의 크기는 이것으로 잡고, 금액 기준 추정치는 참고로만 둔다.
    """
    d = d.copy()
    g = d.groupby("isu_cd")
    for n in (1, 5, 20):
        d[f"shr_{n}d"] = d["shrs"] / g["shrs"].shift(n) - 1
        d[f"base_aum_{n}d"] = g["aum"].shift(n)
        d[f"amt_{n}d"] = g["flow"].transform(lambda s: s.rolling(n, min_periods=n).sum()) / d[f"base_aum_{n}d"]
    d["nav_jump"] = g["nav"].pct_change().abs() > 0.2  # 분할·병합 의심
    rows = []
    for cd, x in d.groupby("isu_cd"):
        nm = x["isu_nm"].iat[0]
        dated = bool(pd.Series([nm]).str.contains(DATED, regex=True).iat[0])
        r = {"isu_cd": cd, "isu_nm": nm, "category": x["category"].iat[0],
             "sub_category": x["sub_category"].iat[0], "dated": dated,
             "aum_last": x["aum"].iat[-1], "last_dd": x["bas_dd"].iat[-1].date(),
             "split_suspect": int(x["nav_jump"].sum())}
        for n in (1, 5, 20):
            y = x[x[f"base_aum_{n}d"] >= 1e10]  # 시작 시점 순자산 100억 미만 구간 제외
            s = y[f"shr_{n}d"].dropna()
            r["days"] = len(y)
            if len(s) < 120:
                continue
            i = s.idxmin()
            r[f"worst_{n}d"] = s.min()
            r[f"worst_{n}d_dd"] = y.loc[i, "bas_dd"].date()
            r[f"p01_{n}d"] = s.quantile(0.01)
            r[f"p05_{n}d"] = s.quantile(0.05)
            r[f"worst_amt_{n}d"] = y[f"amt_{n}d"].min()  # 참고: 금액 기준 추정(반영일 불일치 영향)
        # 연말: 12/01 직전 좌수 대비 12/01~다음해 1/10 사이 최저 좌수
        for yy in range(2020, 2026):
            a = x[(x["bas_dd"] >= f"{yy}-12-01") & (x["bas_dd"] <= f"{yy + 1}-01-10")]
            b = x[x["bas_dd"] < f"{yy}-12-01"]
            if len(a) < 10 or b.empty or b["aum"].iat[-1] < 1e10:
                continue
            r[f"ye{yy}"] = a["shrs"].min() / b["shrs"].iat[-1] - 1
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
                 "shr_chg_0930_1130": (x.loc[x["bas_dd"] <= "2022-11-30", "shrs"].iloc[-1]
                                       / x.loc[x["bas_dd"] <= "2022-09-30", "shrs"].iloc[-1] - 1)
                 if (x["bas_dd"] <= "2022-09-30").any() else np.nan,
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
    mm = ls[ls["sub_category"] == "머니마켓"].sort_values("aum_last", ascending=False)
    cols = ["isu_nm", "worst_1d", "worst_5d", "worst_5d_dd", "worst_amt_5d", "p05_5d",
            "worst_20d", "worst_20d_dd", "ye2023", "ye2024", "ye2025", "split_suspect"]
    print(mm[[c for c in cols if c in mm]].round(4).to_string())
    # 통계는 만기형 제외(비만기형) 기준으로 통일하고, 전체 건수는 괄호로 병기
    nd = ls[~ls["dated"]]
    for lab, cond in (("좌수 최악 5일 < -60%", lambda t: t["worst_5d"] < -0.6),
                      ("금액 최악 5일 < -60%", lambda t: t["worst_amt_5d"] < -0.6),
                      ("금액 최악 5일 100% 초과", lambda t: t["worst_amt_5d"] < -1)):
        print(f"{lab}: 비만기형 {cond(nd).sum()} / {len(nd)} (전체 {cond(ls).sum()} / {len(ls)})")
    s = per[per["sub_category"] == "단기채"]
    print("2022 단기채", len(s), "좌수 20%+ 감소:", (s["shr_chg_0930_1130"] <= -0.2).sum(),
          "금액 합산:", round(s["flow_1004_1130"].sum() / s["aum_0930"].sum(), 4))
    print(s[["isu_nm", "aum_0930", "flow_1004_1130", "shr_chg_0930_1130"]]
          .assign(amt=lambda t: t.flow_1004_1130 / t.aum_0930).round(3).to_string())


if __name__ == "__main__":
    main()
