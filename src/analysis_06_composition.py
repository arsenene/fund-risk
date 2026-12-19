"""위기 구간 구성 변화 관측: 2022 신용경색(09.30~12.30), 2025 연말 유출(11.14~2026.01.09, 일별 PDF 수집 구간).

구성종목(PDF)을 날짜별로 다시 계산해 유동성 버킷·가중잔존일수·신용물·유동화 추정 비중·최대 발행사 비중과
금액(비중 × 순자산)을 함께 본다. 좌수 변화(환매 압력)와 나란히 놓는다.

해석 원칙(관측과 판단 분리)
  - 비중 변화는 다른 자산이 줄어든 결과일 수도 있다 → 금액(비중 × 순자산)을 같이 본다.
  - 종목이 사라진 것은 '편출 관측'일 뿐 매각 확정이 아니다. 만기 상환, 현물 환매(바스켓) 지급, 교체 매매,
    PDF 표기 변경이 모두 같은 모습으로 보인다. 만기일이 종목명에 있고 그 이전에 사라진 경우만
    '만기 전 편출'로 따로 센다(이 경우도 매각인지 현물 지급인지는 PDF로 구별할 수 없다).
  - 현물 환매는 모든 종목을 비례로 줄이므로 종목이 통째로 사라지게 하지는 않는다(소액 종목은 예외 가능).

산출: data/processed/composition_2022.csv, composition_2025.csv, composition_exits.csv
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from analysis_01_exposure import CREDIT_TYPES, holdings  # noqa: E402
from analysis_04_stress import fund_view  # noqa: E402
from q import query  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from config import PROC  # noqa: E402

WINDOWS = {"2022": ("2022-09-01", "2022-12-31"), "2025": ("2025-11-14", "2026-01-09")}


def dates(lo, hi):
    return query("SELECT DISTINCT bas_dd FROM pdf_holding WHERE bas_dd BETWEEN %s AND %s ORDER BY 1",
                 (lo, hi))["bas_dd"].tolist()


def daily(lo, hi):
    d = query("""SELECT bas_dd, isu_cd etf_cd, list_shrs::float shrs, net_asset::float aum
                 FROM etf_daily WHERE bas_dd BETWEEN %s AND %s""", (lo, hi))
    return d.set_index(["etf_cd", "bas_dd"])


def snapshot(day, aum):
    h = holdings(day)
    h = h[(h["category"] == "단기자금") & (~h["isu_nm"].str.contains("합성"))]
    rows, items = [], []
    for cd, g in h.groupby("etf_cd"):
        g = fund_view(g)
        bw = g.groupby("bucket")["w"].sum()
        a = aum.get((cd, day), (np.nan, np.nan))
        cr = g[g["credit"]]
        r = {"bas_dd": day, "etf_cd": cd, "isu_nm": g["isu_nm"].iat[0], "sub_category": g["sub_category"].iat[0],
             "shrs": a[0], "aum": a[1], "n_hold": len(g),
             **{k: bw.get(k, 0.0) for k in ("L1", "L2", "L3", "L4", "LU")},
             "credit_w": cr["w"].sum(), "spc_w": g.loc[g["spc"], "w"].sum(),
             "top1_w": cr.groupby("issuer")["w"].sum().max() if len(cr) else 0.0,
             "top5_w": cr.groupby("issuer")["w"].sum().nlargest(5).sum() if len(cr) else 0.0,
             # 발행사 HHI: 전체 평가금액 대비 신용물 발행사별 비중의 제곱합 × 10,000
             "hhi": (cr.groupby("issuer")["w"].sum() ** 2).sum() * 1e4 if len(cr) else 0.0,
             "wam_eff_days": (g["w"] * g["days_eff"]).sum(),
             "wam_known_days": (g["w"] * g["days_f"]).sum() / g.loc[g["days_f"].notna(), "w"].sum()
             if g["days_f"].notna().any() else np.nan}
        rows.append(r)
        items.append(g[["etf_cd", "compst_cd", "compst_nm", "type", "w", "mat", "mat_method"]].assign(bas_dd=day))
    return rows, pd.concat(items) if items else pd.DataFrame()


def exits(items, aum):
    """연속 관측일 사이에 사라진 종목. 이름에 만기가 있고 다음 관측일보다 만기가 늦으면 '만기 전 편출'."""
    out = []
    for cd, x in items.groupby("etf_cd"):
        ds = sorted(x["bas_dd"].unique())
        for d0, d1 in zip(ds, ds[1:]):
            a, b = x[x["bas_dd"] == d0], x[x["bas_dd"] == d1]
            gone = a[~a["compst_cd"].isin(b["compst_cd"])]
            if gone.empty:
                continue
            nav0 = aum.get((cd, d0), (np.nan, np.nan))[1]
            for _, z in gone.iterrows():
                # 국고·통안은 이름에 만기 '월'만 있어 일자 비교가 안 되므로 제외. 신용물(일자까지 표기)만 판정
                early = (z["type"] in CREDIT_TYPES and z["mat_method"] == "name" and z["mat"] is not None
                         and pd.Timestamp(z["mat"]) > pd.Timestamp(d1))
                out.append({"etf_cd": cd, "d0": d0, "d1": d1, "compst_nm": z["compst_nm"], "type": z["type"],
                            "w0": z["w"], "amt0": z["w"] * nav0, "mat": z["mat"], "mat_method": z["mat_method"],
                            "early_exit": early,
                            "days_early": (pd.Timestamp(z["mat"]) - pd.Timestamp(d1)).days if early else np.nan})
    return pd.DataFrame(out)


def run(tag):
    lo, hi = WINDOWS[tag]
    aum = daily(lo, hi)
    aum = {k: (v["shrs"], v["aum"]) for k, v in aum.iterrows()}
    rows, items = [], []
    trade_days = {d for _, d in aum}
    for day in dates(lo, hi):
        if day not in trade_days:  # 휴장일 PDF(전일과 동일)는 제외
            continue
        r, it = snapshot(day, aum)
        rows += r
        items.append(it)
    comp = pd.DataFrame(rows)
    for k in ("L1", "L2", "L3", "L4", "LU", "credit_w", "spc_w"):
        comp[f"{k}_amt"] = comp[k] * comp["aum"]
    comp.to_csv(PROC / f"composition_{tag}.csv", index=False, encoding="utf-8-sig")
    ex = exits(pd.concat(items), aum).assign(window=tag)
    return comp, ex


def compare(comp, d0, d1, cond=None):
    a = comp[comp["bas_dd"] == pd.Timestamp(d0).date()].set_index("etf_cd")
    b = comp[comp["bas_dd"] == pd.Timestamp(d1).date()].set_index("etf_cd")
    j = a.join(b, lsuffix="_0", rsuffix="_1", how="inner")
    if cond is not None:
        j = j[cond(j)]
    out = pd.DataFrame({"isu_nm": j["isu_nm_0"], "sub": j["sub_category_0"],
                        "shr_chg": j["shrs_1"] / j["shrs_0"] - 1, "aum0_억": j["aum_0"] / 1e8})
    for k in ("L1", "L2", "LU", "credit_w", "spc_w", "top1_w", "wam_eff_days"):
        out[f"{k}_0"], out[f"{k}_1"] = j[f"{k}_0"], j[f"{k}_1"]
    for k in ("L1", "credit_w"):
        out[f"{k}_amt_chg"] = j[f"{k}_amt_1"] / j[f"{k}_amt_0"] - 1
    return out


def main():
    pd.set_option("display.width", 300)
    pd.set_option("display.max_columns", 40)
    c22, e22 = run("2022")
    c25, e25 = run("2025")
    ex = pd.concat([e22, e25])
    ex.to_csv(PROC / "composition_exits.csv", index=False, encoding="utf-8-sig")

    print("== 2022: 09.30 → 11.30 (단기채·머니마켓)")
    t = compare(c22, "2022-09-30", "2022-11-30", lambda j: j["sub_category_0"].isin(["단기채", "머니마켓"]))
    print(t.round(3).sort_values("aum0_억", ascending=False).to_string())

    print("\n== 2025: 11.28 → 12.30 → 2026.01.09 (머니마켓)")
    for d0, d1 in (("2025-11-28", "2025-12-30"), ("2025-12-30", "2026-01-09")):
        t = compare(c25, d0, d1, lambda j: j["sub_category_0"] == "머니마켓")
        print(d0, "→", d1)
        print(t.round(3).sort_values("aum0_억", ascending=False).head(10).to_string())

    k = c25[c25["isu_nm"] == "KODEX 머니마켓액티브"].sort_values("bas_dd")
    print("\n== KODEX 머니마켓액티브 일별")
    print(k[["bas_dd", "shrs", "aum", "L1", "L2", "L3", "L4", "LU", "credit_w", "spc_w", "top1_w", "top5_w", "hhi", "wam_eff_days",
             "wam_known_days", "n_hold"]].assign(aum=lambda x: x.aum / 1e8).round(3).to_string())

    print("\n== 편출 관측 요약(만기 전 편출 = 이름상 만기보다 먼저 사라짐; 매각 확정 아님)")
    cr = ex[ex["type"].isin(CREDIT_TYPES)]
    s = cr.groupby(["window", "early_exit"]).agg(n=("w0", "size"), amt_억=("amt0", lambda v: v.sum() / 1e8))
    print(s.round(1).to_string())
    e = cr[cr["early_exit"]]
    print("만기 전 편출 남은 일수:", e.groupby("window")["days_early"].describe().round(0).to_string())
    k = cr[cr["etf_cd"] == "488770"]
    print("KODEX MM 신용물 편출:", k.groupby("early_exit").agg(n=("w0", "size"), amt_억=("amt0", lambda v: v.sum() / 1e8))
          .round(0).to_string())
    print(k[k["early_exit"]]["days_early"].describe().round(0).to_string())


if __name__ == "__main__":
    main()
