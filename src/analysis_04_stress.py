"""위기상황 테스트: 금리·스프레드 충격 → 재평가 → 환매 지급(워터폴) → 매각 비용 (단기자금 실물 ETF).

관측(observed): 구성종목 PDF(기준일), 과거 최악 5일 순유출(liquidity_stats.csv), 실증 듀레이션(duration.csv)
가정(assumed, 아래 상수): 충격 크기, 만기 미상 종목의 잔존일수, 급매 할인, 현금 환매

계산 순서
  1. 금리·신용스프레드 충격으로 보유자산 재평가 (평가손실, 전 종목)
  2. 환매액 = 환매 비율 × 충격 후 순자산 (ETF는 NAV로 환매)
  3. 지급: L1 → L2(만기 도래) → L3 → L4·LU 비례 매각
  4. L3 이후 매각분에만 급매 할인 적용. 할인만큼 더 팔아야 하므로 매각액 = 필요액 / (1 - 할인)
     스프레드 충격은 1단계에서 이미 반영 → 매각 단계에서 다시 넣지 않는다
  5. 잔존 투자자 손실 = 평가손실 + 매각 할인비용 / 잔존 순자산

듀레이션(모형): 고정금리 = 잔존일수/365, 변동금리채(종목명 '변') = min(잔존일수, 91)/365 (재설정 주기 근사).
  스프레드 듀레이션은 신용물 전체 잔존일수/365. 1년 상한 없음.
유동성 버킷: L1 현금·예금·RP·국고·통안 / L2 7일 이내 만기 / L3 8~30일 / L4 30일 초과 / LU 만기 미상 신용물
  LU는 '만기가 길다'가 아니라 '만기를 모른다'이므로 따로 두고, LU 중 7일 내 만기 비율(0%·20%·50%) 민감도를 함께 낸다.
지급기한: 청구일 포함 제2영업일 = T+1 지급(신탁계약서 제23조⑦, 투자설명서 일자별 환매절차 요약).
  일시 청구(첫날 15% → T+1)와 균등 청구(5영업일 매일 3% → T+1~T+5)로 지급일까지 만기 도래분을 누적 비교한다.
  다른 운용사 ETF에도 같은 조건을 적용한 공통 모의 시나리오다(상품별 약관 확인 필요).
현금 환매 비중: 나머지는 바스켓(현물) 지급. 현물분이 모든 자산을 비례로 덜어 간다고 가정한다.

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
SPREAD_SHOCK = 0.015       # 단기 신용스프레드 +150bp (2022.10.04→11.30 CP91-CD91 6bp→158bp 관측치 반영)
UNKNOWN_DAYS = 180         # 만기 미상 회사채·금융채 잔존일수 가정(보수적)
ASSUMED_DAYS = {"CD": 45, "CP": 45, "전단채": 45}  # 91일물 평균 잔존 근사(가정)
SALE_HAIRCUT = 0.005       # L3 이후 급매 시 추가 할인 50bp(호가 공백 가정)
REDEEM_HYP = 0.15          # 가정 환매: 5영업일 15%
FRN_RESET_DAYS = 91        # 변동금리채 금리 재설정 주기 근사
LU_IN7_SENS = (0.0, 0.2, 0.5)  # 만기 미상분 중 7일 내 만기 비율 가정(민감도)
LIQUID_TYPES = {"현금", "예금·RP", "국고·통안"}
# 지급 일정: 청구일 포함 제2영업일(T+1) 지급(KODEX 머니마켓액티브 신탁계약서 제23조⑦, 투자설명서 환매절차표)
PAY_LAG = 1  # 청구일 포함 제2영업일 = T+1 (투자설명서 일자별 환매절차: T 청구, T+1 환매자산 수령)
KR_HOLIDAYS = pd.to_datetime(["2026-12-25", "2026-12-31", "2027-01-01"])  # 성탄절·연말휴장·신정
EVEN_DAYS = 5              # 균등 청구: 5영업일 동안 매일 3%
# 현금 환매 비중 민감도: 나머지는 바스켓(현물) 지급. 현물분은 모든 보유자산을 비례로 덜어낸다고 가정
CASH_SHARE_SENS = (0.25, 0.5, 0.75, 1.0)
CASH_RECOG_SENS = (0.0, 0.5, 1.0)  # 원화현금(양수) 중 가용 현금으로 인정하는 비율(민감도)


def pay_offsets(asof, n_req):
    """청구일 i(0=기준일)의 지급일까지 달력일수. 기준일 장마감 보유 기준, 지급일 이전 만기분만 쓸 수 있다."""
    bd = pd.bdate_range(asof, periods=n_req + PAY_LAG + 5, freq="C", holidays=KR_HOLIDAYS)
    t0 = pd.Timestamp(asof)
    return [(bd[i + PAY_LAG] - t0).days for i in range(n_req)]


def bucket(t, days, credit):
    if t in LIQUID_TYPES:
        return "L1"
    if days is None or np.isnan(days):
        return "LU" if credit else "L4"
    if days <= 7:
        return "L2"
    if days <= 30:
        return "L3"
    return "L4"


def fund_view(g):
    g = g.copy()
    g["days_f"] = g["days"].astype(float)
    g["credit"] = g["type"].isin(CREDIT_TYPES)
    g["lu_type"] = g["credit"] | (g["type"] == "특수채")  # 특수채도 만기를 모르면 '만기 미상'(L4로 보내지 않음)
    assumed = g["type"].map(ASSUMED_DAYS).fillna(
        pd.Series(np.where(g["lu_type"], UNKNOWN_DAYS, 0), index=g.index))
    g["days_eff"] = np.where(g["days_f"].notna(), g["days_f"], assumed)
    g["frn"] = g["compst_nm"].str.contains(r"\(변\)|변이|변동", regex=True)
    rate_days = np.where(g["frn"], np.minimum(g["days_eff"], FRN_RESET_DAYS), g["days_eff"])
    g["rate_dur"] = np.where(g["type"].isin(["현금", "예금·RP"]), 0, rate_days / 365)
    g["spr_dur"] = np.where(g["credit"], g["days_eff"] / 365, 0)
    g["bucket"] = [bucket(t, d, c) for t, d, c in zip(g["type"], g["days_f"], g["lu_type"])]
    # 음수 원화현금(순부채): 만기를 알 수 없어 기본값에서는 유동자산에서 차감하지 않고 별도 표시(LIAB), 차감은 민감도로
    g.loc[g["is_cash_line"] & (g["w"] < 0), "bucket"] = "LIAB"
    return g


def shocked(g, dr=RATE_SHOCK, ds=SPREAD_SHOCK):
    """충격 후 종목별 가치(기준 순자산 = 1)."""
    return g["w"] * (1 - g["rate_dur"] * dr - g["spr_dur"] * ds).clip(lower=0)


def redeem(g, val, out_pct, haircut=SALE_HAIRCUT):
    """val: 충격 후 종목별 가치. 반환 dict: 매각 할인비용(잔존 순자산 대비), 할인 매각액, 잔존 구성 지표."""
    V = val.sum()
    need = out_pct * V
    left = val.copy()
    cost = sold_disc = 0.0
    for grp in (["L1"], ["L2"], ["L3"], ["L4", "LU"]):
        if need <= 1e-12:
            break
        idx = g.index[g["bucket"].isin(grp)]
        avail = left[idx].sum()
        if avail <= 0:
            continue
        disc = haircut if grp[0] not in ("L1", "L2") else 0.0
        gross = min(avail, need / (1 - disc))       # 할인만큼 더 판다
        left[idx] *= 1 - gross / avail
        need -= gross * (1 - disc)
        cost += gross * disc
        if disc:
            sold_disc += gross
    rem = left.sum()
    iss = left[g["credit"]].groupby(g.loc[g["credit"], "issuer"]).sum()
    return {
        "sale_cost_abs": cost,                               # 매각 할인비용(기준 순자산 1 대비)
        "sold_discounted": sold_disc / V,                    # 만기 전 할인 매각 비중(충격 후 순자산 대비)
        "shortfall": max(need, 0) / V,
        "spc_after": left[g["spc"]].sum() / rem if rem > 0 else np.nan,
        "top1_after": iss.max() / rem if rem > 0 and len(iss) else np.nan,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default="2026-12-17")
    a = ap.parse_args()
    h = holdings(a.date)
    h = h[(h["category"] == "단기자금") & (~h["isu_nm"].str.contains("합성"))]
    liq = pd.read_csv(PROC / "liquidity_stats.csv", dtype={"isu_cd": str}).set_index("isu_cd")
    dur = pd.read_csv(PROC / "duration.csv", dtype={"isu_cd": str}).set_index("isu_cd")
    aum = pd.read_csv(PROC / f"exposure_{a.date}.csv", dtype={"etf_cd": str}).set_index("etf_cd")["net_asset"]

    from q import query
    cc = query("""SELECT etf_cd, compst_nm, compst_amt, valu_amt FROM pdf_holding WHERE bas_dd = %s""", (a.date,))
    cc["v"] = cc.valu_amt.astype(float).clip(lower=0)
    cc["c"] = np.where(cc.compst_nm.isin(["원화현금", "원화예금", "현금"]), cc.compst_amt.astype(float), 0)
    cc["s"] = np.where(cc.compst_nm.eq("설정현금액"), cc.compst_amt.astype(float), 0)
    agg = cc.groupby("etf_cd")[["v", "c", "s"]].sum()
    cash_check = ((agg.v + agg.c) / agg.s - 1).where(agg.s > 0)
    offs = pay_offsets(a.date, EVEN_DAYS)
    print("지급일까지 달력일수(청구일 T..T+4):", offs)
    rows = []
    for cd, g in h.groupby("etf_cd"):
        g = fund_view(g)
        bw = g.groupby("bucket")["w"].sum()
        L = {k: bw.get(k, 0.0) for k in ("L1", "L2", "L3", "L4", "LU")}
        credit_w = g.loc[g["credit"], "w"].sum()
        obs5 = -liq["worst_5d"].get(cd, np.nan)
        r = {"etf_cd": cd, "isu_nm": g["isu_nm"].iat[0], "sub_category": g["sub_category"].iat[0],
             "aum": aum.get(cd, np.nan), **L,
             "credit_w": credit_w,
             "mat_id_rate": 1 - L["LU"] / g.loc[g["lu_type"], "w"].sum() if g["lu_type"].any() else np.nan,  # 신용물·특수채 만기 식별률
             "cash_w": g.loc[g["is_cash_line"], "w"].sum(),          # 원화현금(순자산 - 증권), 음수 = 순부채
             "cash_check": cash_check.get(cd, np.nan),               # (증권+원화현금) / 설정현금액 - 1
             "mat_by_tenor_w": g.loc[g["mat_method"] == "tenor", "w"].sum(),
             "frn_w": g.loc[g["frn"], "w"].sum(),
             "wam_eff_days": (g["w"] * g["days_eff"]).sum(),
             # 듀레이션 3종 비교: 모형(잔존만기 기반) vs 실증(NAV 회귀)
             "dur_model": (g["w"] * g["rate_dur"]).sum(),
             "spr_dur_model": (g["w"] * g["spr_dur"]).sum(),
             # 실증 민감도 2종: 설명력 최고 단일 만기 금리 기준 / 국고 3·5·10년 평균(수준) 기준
             "emp_dur_best": dur["dur_1f"].get(cd, np.nan),
             "emp_best_tenor": dur["tenor"].get(cd, None),
             "emp_best_r2": dur["r2_1f"].get(cd, np.nan),
             "emp_dur_level": dur["dur_level"].get(cd, np.nan),
             "obs_worst5d": obs5}
        # 1) 평가손실
        r["loss_rate100"] = r["dur_model"] * RATE_SHOCK
        r["loss_spr150"] = r["spr_dur_model"] * SPREAD_SHOCK
        # 2) 7일 내 현금화분 / 환매 — 관측만기 기준 + 만기 미상분 민감도
        known7 = L["L1"] + L["L2"]
        for p in LU_IN7_SENS:
            liq7 = known7 + p * L["LU"]
            r[f"cover_15_lu{int(p*100)}"] = liq7 / REDEEM_HYP
            r[f"cover_obs_lu{int(p*100)}"] = liq7 / obs5 if obs5 and obs5 > 0 else np.nan
        # 원화현금 인정 비율 민감도(양수분만 조정, 음수는 그대로 차감)
        r["liab_w"] = -g.loc[g["bucket"] == "LIAB", "w"].sum()        # 순부채 비중(양수로 표시)
        r["cover_15_liabded"] = (known7 - r["liab_w"]) / REDEEM_HYP   # 순부채 전액 차감 시(보수적)
        cpos = max(r["cash_w"], 0.0)
        for k in CASH_RECOG_SENS:
            r[f"cover_15_cashrec{int(k*100)}"] = (known7 - (1 - k) * cpos) / REDEEM_HYP
        # 역스트레스: 만기 미상분 중 최소 몇 %가 7일 내 만기여야 15% 환매를 감당하는가
        if known7 >= REDEEM_HYP:
            r["lu_needed_15"], r["judge_15"] = 0.0, "확인분만으로 충당"
        elif known7 + L["LU"] < REDEEM_HYP:
            r["lu_needed_15"], r["judge_15"] = np.nan, "미상분 전부 포함해도 부족"
        else:
            r["lu_needed_15"] = (REDEEM_HYP - known7) / L["LU"]
            r["judge_15"] = "가정에 따라 달라짐(만기 확인 필요)"
        # 2-b) 지급기한 반영(만기 미상분 0% 가정): 지급일까지 쓸 수 있는 자산 = L1 + 그날까지 만기 도래분
        def avail_by(off):
            return L["L1"] + g.loc[(g["bucket"] != "L1") & (g["days_f"] <= off), "w"].sum()
        r["pay_front_days"] = offs[0]
        r["avail_front"] = avail_by(offs[0])
        r["cover_front15"] = r["avail_front"] / REDEEM_HYP          # 첫날 15% 일시 청구 → T+1 지급
        ratios = [avail_by(o) / (REDEEM_HYP / EVEN_DAYS * (k + 1)) for k, o in enumerate(offs)]
        k = int(np.argmin(ratios))
        r["cover_even15"], r["even_bind_day"] = ratios[k], f"T+{k + PAY_LAG}"  # 매일 3% → 지급일별 누적 비교
        # 2-c) 현금 환매 비중 민감도(7일 기준, 미상분 0%): 현물 지급분이 유동자산도 비례로 덜어 간다
        for c in CASH_SHARE_SENS:
            r[f"cover_cash{int(c*100)}"] = known7 * (1 - REDEEM_HYP * (1 - c)) / (c * REDEEM_HYP)
        # 3) 결합 시나리오: 충격 후 환매
        val = shocked(g)
        for tag, o in (("15", REDEEM_HYP), ("obs", obs5)):
            if np.isnan(o):
                continue
            res = redeem(g, val, o)
            for k, v in res.items():
                r[f"{k}_{tag}"] = v
            # 잔존 투자자 1좌당 손실: 1 - [V(1-r) - C] / (1-r)   (V 충격 후 가치, r 환매율, C 할인비용)
            V, C = val.sum(), res["sale_cost_abs"]
            r[f"combined_{tag}"] = 1 - (V * (1 - o) - C) / (1 - o)
            r[f"sale_cost_{tag}"] = C / (1 - o)  # 할인비용의 잔존 투자자 부담분(1좌당)
        r["spc_before"] = g.loc[g["spc"], "w"].sum()
        r["top1_before"] = g[g["credit"]].groupby("issuer")["w"].sum().max() if credit_w > 0 else 0
        rows.append(r)
    out = pd.DataFrame(rows).sort_values("aum", ascending=False)
    out.to_csv(PROC / f"stress_{a.date}.csv", index=False, encoding="utf-8-sig")
    pd.set_option("display.width", 280)
    pd.set_option("display.max_columns", 40)
    cols = ["isu_nm", "L1", "L2", "LU", "mat_id_rate", "obs_worst5d", "lu_needed_15", "judge_15", "dur_model", "emp_dur_best",
            "cover_15_lu0", "cover_15_lu20", "cover_15_lu50", "loss_rate100", "loss_spr150",
            "sold_discounted_15", "sale_cost_15", "combined_15"]
    print(out[cols].head(20).round(4).to_string())
    cols2 = ["isu_nm", "sub_category", "avail_front", "cover_front15", "cover_even15", "even_bind_day",
             "cover_15_lu0"] + [f"cover_cash{int(c*100)}" for c in CASH_SHARE_SENS]
    print(out[cols2].head(20).round(3).to_string())


if __name__ == "__main__":
    main()
