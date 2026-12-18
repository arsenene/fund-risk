"""위기상황 테스트: 유동성 버킷 × 환매 시나리오 × 금리·스프레드 충격 (단기자금 실물 ETF).

관측(observed): 구성종목 PDF(기준일), 과거 최악 5일 순유출(liquidity_stats.csv), 실증 듀레이션(duration.csv)
가정(assumed, 아래 상수): 충격 크기, 잔존만기 미상 신용물 만기, 매각 할인, 환매 방식(현금 환매)

유동성 버킷
  L1 즉시: 현금·예금·RP·국고·통안
  L2 7일 이내 만기 신용물
  L3 8~30일 만기 신용물
  L4 30일 초과 또는 만기 미상(신용물 등)
환매 지급 순서(워터폴): L1 → L2(만기 도래분 그대로) → L3 → L4 (L3·L4는 할인 매각)

산출: data/processed/stress_<date>.csv
"""
import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from analysis_01_exposure import CREDIT_TYPES, holdings  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from config import PROC  # noqa: E402

# ---- 가정 ----
RATE_SHOCK = 0.01          # 금리 +100bp 평행이동
SPREAD_SHOCK = 0.015       # 단기 신용스프레드 +150bp (2022.10~12 CP91-CD91 6bp→159bp 관측치 반영)
UNKNOWN_DAYS = 180         # 만기 미상 회사채·금융채 잔존일수 가정(보수적)
ASSUMED_DAYS = {"CD": 45, "CP": 45, "전단채": 45}  # 91일물 평균 잔존 근사(가정)
SALE_HAIRCUT = 0.005       # L3·L4 급매 시 추가 할인 50bp(호가 공백 가정)
REDEEM_HYP = 0.15          # 가정 환매: 5영업일 15%
LIQUID_TYPES = {"현금", "예금·RP", "국고·통안"}


def bucket(t, days):
    if t in LIQUID_TYPES:
        return "L1"
    if days is not None and not np.isnan(days):
        if days <= 7:
            return "L2"
        if days <= 30:
            return "L3"
    return "L4"


def fund_view(g):
    g = g.copy()
    g["days_f"] = g["days"].astype(float)
    g["credit"] = g["type"].isin(CREDIT_TYPES)
    assumed = g["type"].map(ASSUMED_DAYS).fillna(pd.Series(np.where(g["credit"], UNKNOWN_DAYS, 0), index=g.index))
    g["days_assumed"] = g["days_f"].isna() & g["credit"]
    g["days_eff"] = np.where(g["days_f"].notna(), g["days_f"], assumed)
    # 버킷은 관측 만기만으로 나눈다(가정 만기 종목은 L4) → 유동성은 보수적으로 본다
    g["bucket"] = [bucket(t, d) for t, d in zip(g["type"], g["days_f"])]
    return g


def redeem(g, out_pct):
    """워터폴 지급. 반환: 매각손실(펀드 대비), 잔존 투자자 기준 SPC·1위 발행사 비중, L4 매각 여부."""
    need = out_pct
    loss = 0.0
    remaining = g[["w", "bucket", "days_eff", "spc", "issuer", "credit"]].copy()
    remaining["left"] = remaining["w"]
    for b in ["L1", "L2", "L3", "L4"]:
        if need <= 1e-12:
            break
        idx = remaining.index[remaining["bucket"] == b]
        avail = remaining.loc[idx, "left"].sum()
        take = min(avail, need)
        if avail > 0:
            frac = take / avail
            if b in ("L3", "L4"):
                # 할인 매각: 스프레드 충격 × 잔존기간 + 급매 할인
                hc = (SPREAD_SHOCK * remaining.loc[idx, "days_eff"] / 365 + SALE_HAIRCUT)
                loss += (remaining.loc[idx, "left"] * frac * hc).sum()
            remaining.loc[idx, "left"] *= (1 - frac)
        need -= take
    left = remaining["left"].sum()
    spc_after = remaining.loc[remaining["spc"], "left"].sum() / left if left > 0 else np.nan
    iss = remaining[remaining["credit"]].groupby("issuer")["left"].sum()
    top_after = iss.max() / left if left > 0 and len(iss) else np.nan
    return loss, spc_after, top_after, need > 1e-9


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default="2026-12-17")
    a = ap.parse_args()
    h = holdings(a.date)
    h = h[(h["category"] == "단기자금") & (~h["isu_nm"].str.contains("합성"))]
    liq = pd.read_csv(PROC / "liquidity_stats.csv", dtype={"isu_cd": str}).set_index("isu_cd")
    dur = pd.read_csv(PROC / "duration.csv", dtype={"isu_cd": str}).set_index("isu_cd")
    aum = pd.read_csv(PROC / f"exposure_{a.date}.csv", dtype={"etf_cd": str}).set_index("etf_cd")["net_asset"]

    rows = []
    for cd, g in h.groupby("etf_cd"):
        g = fund_view(g)
        bw = g.groupby("bucket")["w"].sum()
        L1, L2, L3, L4 = (bw.get(k, 0.0) for k in ("L1", "L2", "L3", "L4"))
        credit = g[g["credit"]]
        # 시장 충격 손실(보유 유지 가정, 잔존기간 1년 상한)
        tenor = np.minimum(g["days_eff"], 365) / 365
        rate_loss = (g["w"] * tenor).sum() * RATE_SHOCK
        spr_loss = (credit["w"] * np.minimum(credit["days_eff"], 365) / 365).sum() * SPREAD_SHOCK
        obs5 = -liq["worst_5d"].get(cd, np.nan)
        r = {"etf_cd": cd, "isu_nm": g["isu_nm"].iat[0], "sub_category": g["sub_category"].iat[0],
             "aum": aum.get(cd, np.nan), "L1": L1, "L2": L2, "L3": L3, "L4": L4,
             "unknown_mat_credit_w": credit.loc[credit["days_f"].isna(), "w"].sum(),
             "mat_by_tenor_w": g.loc[g["mat_method"] == "tenor", "w"].sum(),
             "wam_eff_days": (g["w"] * g["days_eff"]).sum(),
             "dur_emp": dur["dur_level"].get(cd, np.nan),
             "loss_rate100": rate_loss, "loss_spr150": spr_loss,
             "obs_worst5d": obs5, "cover_obs": (L1 + L2) / obs5 if obs5 and obs5 > 0 else np.nan,
             "cover_15": (L1 + L2) / REDEEM_HYP}
        # 시장성 우량물(특수채·은행채): 만기 전 매각이 비교적 쉬운 L3·L4 보유분 — 보조 지표
        mkt = g["bucket"].isin(["L3", "L4"]) & (
            (g["type"] == "특수채") | ((g["type"] == "금융채") & g["issuer"].str.contains("은행")))
        r["mkt_hg_w"] = g.loc[mkt, "w"].sum()
        r["cover_15_mkt"] = (L1 + L2 + r["mkt_hg_w"]) / REDEEM_HYP
        for tag, o in (("obs", obs5), ("15", REDEEM_HYP)):
            if np.isnan(o):
                continue
            loss, spc_a, top_a, short = redeem(g, o)
            # 매각손실은 잔존 투자자 부담 → 잔존 자산 대비
            r[f"sale_loss_{tag}"] = loss / (1 - o)
            r[f"spc_after_{tag}"] = spc_a
            r[f"top1_after_{tag}"] = top_a
        r["spc_before"] = g.loc[g["spc"], "w"].sum()
        r["top1_before"] = credit.groupby("issuer")["w"].sum().max() if len(credit) else 0
        r["combined_15"] = r["loss_rate100"] + r["loss_spr150"] + r.get("sale_loss_15", 0)
        rows.append(r)
    out = pd.DataFrame(rows).sort_values("aum", ascending=False)
    out.to_csv(PROC / f"stress_{a.date}.csv", index=False, encoding="utf-8-sig")
    pd.set_option("display.width", 260)
    pd.set_option("display.max_columns", 40)
    cols = ["isu_nm", "aum", "L1", "L2", "L3", "L4", "unknown_mat_credit_w", "wam_eff_days",
            "obs_worst5d", "cover_obs", "cover_15", "loss_rate100", "loss_spr150", "sale_loss_15",
            "combined_15", "spc_before", "spc_after_15", "top1_before", "top1_after_15"]
    print(out[cols].head(20).round(4).to_string())


if __name__ == "__main__":
    main()
