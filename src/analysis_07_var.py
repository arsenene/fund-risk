"""시장위험: 1일 99% 역사적 VaR와 백테스트.

- 수익률: NAV 일변동률(2020-01-02 ~ 2026-11-30), 상품별
- 분배락 추정 제외: 분배금 자료가 없어, 금리 요인으로 설명되지 않는 급락일을 분배락으로 추정해 제외한다.
  그날 이전 250개 관측(앞서 분배락으로 본 날 제외)으로 NAV 수익률 = a + Σ b·Δ금리(CD91, 국고 3·10·30년,
  AA−국고3년, CP91−CD91) + e 를 추정하고, 그날의 잔차가 직전 잔차의 강건 표준편차(MAD×1.4826)의 −5배 미만이면서
  수익률이 −0.1% 미만이면 분배락 추정일로 본다(미래 자료 미사용, 관측 60일 미만 구간은 판정 안 함).
  실제 손실이 섞일 수 있어 '제외 안 함' VaR와 백테스트를 함께 기록
- VaR: 직전 250개 관측 수익률의 1% 분위수(그날 자료는 쓰지 않음), 손실을 양수로 표시.
  단기자금 ETF는 이자 누적으로 최악 1% 날에도 수익이 나는 경우가 많아 VaR 하한을 0으로 둔다
- 백테스트: 손실(수익률<0)이 전일까지 자료로 계산한 VaR를 넘은 날(초과일). 기대 비율 1%
  최근 250일 초과 횟수로 바젤 신호등 구분(0~4 녹색, 5~9 황색, 10 이상 적색). 백테스트가 250일 미만이면 '관측 부족'
산출: data/processed/var_summary.csv, data/processed/var_daily.csv(2022년 이후)
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from q import query  # noqa: E402

OUT = Path(__file__).resolve().parents[1] / "data" / "processed"
END = "2026-11-30"
WIN, Q = 250, 0.01
RATES = ["cd91", "ktb3y", "ktb10y", "ktb30y", "spr", "cpcd"]
DIST_K, DIST_FLOOR = 5.0, -0.001
DAILY_FROM = "2022-01-01"


DIST_MIN = 60


def zone(n, days):
    if days < WIN:
        return "관측 부족"
    return "녹색" if n <= 4 else ("황색" if n <= 9 else "적색")


def detect_dist(z):
    """과거 자료만으로 분배락 추정일 판정."""
    y = z["ret"].values
    X = np.column_stack([np.ones(len(y)), z[RATES].values])
    dist = np.zeros(len(y), bool)
    for i in range(DIST_MIN, len(y)):
        idx = np.arange(max(0, i - WIN), i)
        idx = idx[~dist[idx]]
        b, *_ = np.linalg.lstsq(X[idx], y[idx], rcond=None)
        e = y[idx] - X[idx] @ b
        sd = np.median(np.abs(e - np.median(e))) * 1.4826
        if y[i] - X[i] @ b < -DIST_K * sd and y[i] < DIST_FLOOR:
            dist[i] = True
    return pd.Series(dist, index=z.index)


def hist_var(r):
    """r: 분배락 제외 후 수익률(Series, 결측 없음). 직전 WIN개로 계산한 VaR(양수)."""
    return (-r.rolling(WIN, min_periods=WIN).quantile(Q).shift(1)).clip(lower=0)


def hist_es(r):
    """직전 WIN개 중 하위 1% 이하 수익률(250개면 최악 3일)의 평균 손실 = CVaR(기대손실). 하한 0."""
    es = r.rolling(WIN, min_periods=WIN).apply(lambda a: -a[a <= np.quantile(a, Q)].mean(), raw=True)
    return es.shift(1).clip(lower=0)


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
    d = d[~d["isu_nm"].str.contains("리츠")]  # 리츠(주식) 혼합형은 채권 VaR 범위에서 제외

    rows, daily = [], []
    for cd, x in d.groupby("isu_cd"):
        x = x.set_index("bas_dd").sort_index()
        ret = x["nav"].pct_change()
        dr = w.reindex(x.index, method="ffill").diff()
        z = pd.concat([ret.rename("ret"), dr], axis=1).dropna()
        if len(z) < WIN + 20:
            continue
        dist = detect_dist(z)

        r_all = z["ret"]
        r = r_all[~dist]
        var = hist_var(r)
        es = hist_es(r)
        var_raw = hist_var(r_all)
        t = pd.DataFrame({"ret": r, "var99": var}).dropna()
        t["exc"] = (t["ret"] < 0) & (-t["ret"] > t["var99"])
        last = t.iloc[-WIN:]
        traw = pd.DataFrame({"ret": r_all, "var99": var_raw}).dropna()
        traw["exc"] = (traw["ret"] < 0) & (-traw["ret"] > traw["var99"])
        q4 = t.loc["2022-09-01":"2022-11-30"]
        rows.append({
            "isu_cd": cd, "isu_nm": x["isu_nm"].iat[-1], "category": x["category"].iat[-1],
            "sub_category": x["sub_category"].iat[-1], "aum_last": x["aum"].iat[-1],
            "last_date": t.index[-1].date() if len(t) else None,
            "var99_last": var.iloc[-1] if len(var) else np.nan,       # 마지막 관측일(last_date)에 적용한 VaR
            "var99_last_noexcl": var_raw.iloc[-1],
            "cvar99_last": es.iloc[-1] if len(es) else np.nan,      # 같은 날 적용한 CVaR(기대손실)
            "vol_250": r.iloc[-WIN:].std(),
            "obs": len(r_all), "dist_days": int(dist.sum()),
            "test_days": len(t), "exc_all": int(t["exc"].sum()),
            "exc_rate_all": t["exc"].mean() if len(t) else np.nan,
            "test_days_250": len(last), "exc_250": int(last["exc"].sum()),
            "zone_250": zone(int(last["exc"].sum()), len(last)),
            "test_days_noexcl": len(traw), "exc_all_noexcl": int(traw["exc"].sum()),
            "exc_rate_all_noexcl": traw["exc"].mean() if len(traw) else np.nan,
            "dist_days_2022": int(dist.loc["2022-09-01":"2022-11-30"].sum()),
            "test_days_2022": len(q4), "exc_2022": int(q4["exc"].sum()),
            "worst_loss_2022": -q4["ret"].min() if len(q4) else np.nan,
            "var99_2022_08end": var.loc[:"2022-08-31"].iloc[-1] if len(var.loc[:"2022-08-31"].dropna()) else np.nan,
        })
        t2 = pd.DataFrame({"ret": r_all, "var99": var.reindex(r_all.index).ffill(),
                           "cvar99": es.reindex(r_all.index).ffill(), "dist": dist})
        t2 = t2.loc[DAILY_FROM:].dropna(subset=["var99"])
        t2["exc"] = (~t2["dist"]) & (t2["ret"] < 0) & (-t2["ret"] > t2["var99"])
        t2["isu_cd"] = cd
        daily.append(t2.reset_index())

    s = pd.DataFrame(rows).sort_values("aum_last", ascending=False)
    s.to_csv(OUT / "var_summary.csv", index=False, encoding="utf-8-sig")
    dd = pd.concat(daily)
    dd["ret"] = dd["ret"].round(7)
    dd["var99"] = dd["var99"].round(7)
    dd["cvar99"] = dd["cvar99"].round(7)
    dd[["bas_dd", "isu_cd", "ret", "var99", "cvar99", "exc", "dist"]].to_csv(
        OUT / "var_daily.csv", index=False, encoding="utf-8-sig", date_format="%Y-%m-%d")
    pd.set_option("display.width", 250)
    print(len(s), "ETFs")
    print(s.groupby(["category", "sub_category"], dropna=False).agg(
        n=("isu_cd", "size"), var_med=("var99_last", "median"), var_max=("var99_last", "max"),
        exc_rate=("exc_rate_all", "median"), exc_raw=("exc_rate_all_noexcl", "median"), exc250=("exc_250", "median"), zero=("var99_last", lambda v: (v == 0).sum()),
        exc22=("exc_2022", "sum"), dist=("dist_days", "median")).to_string())


if __name__ == "__main__":
    main()
