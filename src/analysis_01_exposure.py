"""1부. 위험 노출 진단: ETF별 자산 구성·발행사 집중도·유동화 비중·거래상대방·잔존만기.

구성종목(PDF)의 평가금액(CU당 VALU_AMT) 비중으로 계산한다. 분모는 증권 + 원화현금(=설정단위 순자산)이다.
음수 평가금액(선물 매도 등)은 비중 계산에서 빼고, 음수 원화현금은 순부채로 남긴다.
  python src/analysis_01_exposure.py [--date 2026-12-17]
-> data/processed/exposure_<date>.csv, exposure_issuers_<date>.csv
"""
import argparse
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from holdings import asset_type, is_spc, issuer, maturity_ext  # noqa: E402
from q import query  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from config import PROC  # noqa: E402

CREDIT_TYPES = {"CP", "전단채", "회사채", "금융채", "CD"}
CASH_NAMES = {"원화현금", "원화예금", "현금"}


def holdings(day):
    h = query(
        """SELECT h.bas_dd, h.etf_cd, e.isu_nm, e.category, e.sub_category, h.compst_cd, h.compst_nm,
                  h.mkt_id, h.secugrp_id, h.valu_amt, h.compst_amt
           FROM pdf_holding h JOIN dim_etf e ON e.isu_cd = h.etf_cd
           WHERE h.bas_dd = %s""", (day,))
    h["valu_amt"] = h.valu_amt.astype(float)
    # 원화현금·원화예금: 평가금액(VALU_AMT)이 비어 있고 금액이 COMPST_AMT에 있다.
    # 2026.11.30 검증: 증권 평가금액 + 원화현금 = 설정단위 순자산(35종 모두 ±1% 이내) → 순자산에서 증권을 뺀 잔액.
    # 양수는 현금성 자산(현금·예금·RP·미수 등 혼재), 음수는 순부채로 보고 부호 그대로 둔다(보수적 가정).
    cash = h.compst_nm.isin(CASH_NAMES) & h.valu_amt.isna()
    h.loc[cash, "valu_amt"] = h.loc[cash, "compst_amt"].astype(float)
    h["is_cash_line"] = cash
    h = h[(h.valu_amt > 0) | cash].copy()
    h = h[h.groupby("etf_cd").is_cash_line.transform("min") == False].copy()  # 증권 없이 현금만 공시된 ETF 제외(기존 정의 유지)
    h["type"] = [asset_type(n, m, g, c) for n, m, g, c in zip(h.compst_nm, h.mkt_id, h.secugrp_id, h.compst_cd)]
    h["issuer"] = [issuer(n) if t not in ("현금", "예금·RP", "선물") else t for n, t in zip(h.compst_nm, h.type)]
    h.loc[h.type == "국고·통안", "issuer"] = "정부·한국은행"
    h["spc"] = [is_spc(n) and t in ("CP", "전단채", "회사채", "금융채") for n, t in zip(h.compst_nm, h.type)]
    mm = [maturity_ext(n, c, d) for n, c, d in zip(h.compst_nm, h.compst_cd, h.bas_dd)]
    h["mat"] = [m for m, _ in mm]
    h["mat_method"] = [k for _, k in mm]  # name / tenor(발행월 추정, ±15일) / None
    h["days"] = [(m - d).days if m else None for m, d in zip(h.mat, h.bas_dd)]
    h["w"] = h.valu_amt / h.groupby("etf_cd").valu_amt.transform("sum")
    return h


def summarize(h):
    out = []
    for etf, g in h.groupby("etf_cd"):
        r = {"etf_cd": etf, "isu_nm": g.isu_nm.iat[0], "category": g.category.iat[0],
             "sub_category": g.sub_category.iat[0], "n_holdings": len(g)}
        for t, w in g.groupby("type").w.sum().items():
            r[f"w_{t}"] = w
        credit = g[g.type.isin(CREDIT_TYPES)]
        iss = credit.groupby("issuer").w.sum().sort_values(ascending=False)
        r["credit_w"] = credit.w.sum()
        r["issuer_top1"] = iss.iloc[0] if len(iss) else 0
        r["issuer_top1_nm"] = iss.index[0] if len(iss) else ""
        r["issuer_top5"] = iss.head(5).sum()
        r["issuer_hhi"] = ((iss / iss.sum()) ** 2).sum() if iss.sum() > 0 else None  # 신용물 안에서의 집중도
        r["spc_w"] = g[g.spc].w.sum()
        sw = g[g.type == "스왑"].groupby("issuer").w.sum()
        r["swap_w"] = sw.sum()
        r["swap_cpty_n"] = len(sw)
        r["swap_top1"] = sw.max() if len(sw) else 0
        known = g[g.days.notna()]
        r["mat_known_w"] = known.w.sum()
        if len(known):
            r["wam_days_known"] = (known.days * known.w).sum() / known.w.sum()
        liquid = g.type.isin(["현금", "예금·RP", "국고·통안"])
        r["w_liquid"] = g[liquid].w.sum()
        for n in (7, 30, 90):
            r[f"w_mat_{n}d"] = g[(g.days.notna()) & (g.days <= n)].w.sum()
        out.append(r)
    return pd.DataFrame(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default="2026-12-17")
    a = ap.parse_args()
    h = holdings(a.date)
    s = summarize(h)
    na = query("""SELECT DISTINCT ON (isu_cd) isu_cd etf_cd, net_asset FROM etf_daily
                  WHERE bas_dd <= %s ORDER BY isu_cd, bas_dd DESC""", (a.date,))
    s = s.merge(na, on="etf_cd", how="left").sort_values("net_asset", ascending=False)
    PROC.mkdir(parents=True, exist_ok=True)
    s.to_csv(PROC / f"exposure_{a.date}.csv", index=False, encoding="utf-8-sig")
    iss = (h[h.type.isin(CREDIT_TYPES)].groupby(["etf_cd", "isu_nm", "issuer", "spc"]).w.sum()
           .reset_index().sort_values(["etf_cd", "w"], ascending=[True, False]))
    iss.to_csv(PROC / f"exposure_issuers_{a.date}.csv", index=False, encoding="utf-8-sig")
    print(f"{len(s)}개 ETF, 구성종목 {len(h):,}행")


if __name__ == "__main__":
    main()
