"""정기 위험 점검표·일별 유출 경보·경보 기준 검증 (공시 자료로 구현한 모의 점검 도구).

기준(경보선·한도)은 이 분석을 위해 정한 **모의 내부 기준**이며 규정 수치가 아니다. limits_config.csv에서 바꿔 다시 돌릴 수 있다.
입력: exposure_<날짜>.csv, stress_<날짜>.csv(두 기준일), 구성종목(DB), 일별 시세(DB), liquidity_stats.csv
출력: data/processed/monitor/
  limits_config.csv       점검 기준 설정표
  check_snapshot.csv      정기 점검표(상품×지표, 직전 기준일 대비 변화 분류)
  check_drivers.csv       원인 추적(상품×발행사, 두 기준일 비중)
  check_holdings.csv      원인 추적(상품×종목)
  flow_alerts_daily.csv   일별 유출 경보(5·20거래일 좌수 감소율)
  alert_backtest.csv      경보 기준별 발생 빈도·연속 구간·2025년 말 첫 경보일
  python src/monitor.py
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

CUR, PREV = "2026-12-17", "2026-11-30"
OUT = PROC / "monitor"

# metric, label, unit, applies_to, direction, warn, limit, source, note
CONFIG = [
    ("issuer_top1", "1위 발행사 비중", "ratio", "머니마켓|단기채", "high_bad", 0.05, 0.07, "exposure", "신용물, 순자산 대비"),
    ("issuer_top5", "상위 5개 발행사 비중", "ratio", "머니마켓|단기채", "high_bad", 0.25, 0.30, "exposure", "신용물, 순자산 대비"),
    ("spc_w", "유동화 관련 추정 비중", "ratio", "머니마켓|단기채", "high_bad", 0.40, 0.50, "exposure",
     "발행사명 기준 추정, 법적 자산유동화증권과 정의가 다름"),
    ("wam_eff_days", "가중평균 잔존일수(가정 포함)", "days", "머니마켓", "high_bad", 60, 90, "stress", "만기 미상분은 가정 일수"),
    ("cover_15_lu0", "7일 내 현금화분 ÷ 15% 환매", "x", "머니마켓", "low_bad", 1.0, 0.5, "stress",
     "만기 미상분 0% 인정, 미상분을 전부 인정할 때 판정이 바뀌면 판단보류"),
    ("cover_front15", "T+1 지급 가능분 ÷ 15% 일시 환매", "x", "머니마켓", "low_bad", 1.0, 0.5, "stress",
     "청구 다음 영업일 지급, 만기 미상분 0% 인정"),
    ("liab_w", "순부채 비중(음수 원화현금)", "ratio", "머니마켓|단기채", "high_bad", 0.10, 0.25, "stress",
     "증권 평가액이 순자산을 넘는 부분. Repo 차입 등으로 추정되나 구성은 미확인"),
    ("swap_top1", "최대 스왑 거래상대방 비중", "ratio", "CD금리|KOFR", "high_bad", 0.25, 0.35, "exposure", "합성형"),
]
MIN_ID_RATE = 0.80      # 만기 식별률 데이터 경보선
CASH_GAP_TOL = 0.01     # (증권+원화현금)/설정현금액 차이 허용치
# 초과 상태에서 이보다 작은 변동은 악화·개선으로 보지 않고 유지로 둔다(경보 남발 방지)
MATERIAL = {"ratio": 0.005, "days": 5.0, "x": 0.05}
FLOW_RULES = {5: (0.05, 0.10), 20: (0.10, 0.15)}   # 창: (주의, 경보)
BT_THRESH = {5: (0.05, 0.10, 0.12, 0.15, 0.20), 20: (0.10, 0.15, 0.20, 0.25)}


def status(v, direction, warn, lim):
    if v is None or pd.isna(v):
        return None
    if direction == "high_bad":
        return "초과" if v > lim else "주의" if v > warn else "정상"
    return "초과" if v < lim else "주의" if v < warn else "정상"


def worse(a, b, direction):
    return (a > b) if direction == "high_bad" else (a < b)


def change(st, pst, v, pv, direction, unit="ratio"):
    if st in ("판단보류", "데이터부족", "해당없음") or pst is None or pst in ("판단보류", "데이터부족", "해당없음"):
        return "비교불가" if pst is None or st != pst else "유지"
    if st == "초과" and pst != "초과":
        return "신규 초과"
    if st == "초과":
        if pd.notna(v) and pd.notna(pv) and abs(v - pv) >= MATERIAL[unit]:
            return "초과 악화" if worse(v, pv, direction) else "초과 개선"
        return "유지"
    if pst == "초과":
        return "해소"
    if st == "주의" and pst == "정상":
        return "신규 주의"
    if st == "정상" and pst == "주의":
        return "주의 해소"
    return "유지"


def snapshot(day):
    ex = pd.read_csv(PROC / f"exposure_{day}.csv", dtype={"etf_cd": str})
    st = pd.read_csv(PROC / f"stress_{day}.csv", dtype={"etf_cd": str})
    ex = ex[ex["category"] == "단기자금"]
    st = st.assign(cover_best=(st.L1 + st.L2 + st.LU) / 0.15)
    df = ex.merge(st[["etf_cd", "wam_eff_days", "cover_15_lu0", "cover_front15", "cover_best", "liab_w",
                      "mat_id_rate", "cash_check"]], on="etf_cd", how="left")
    return df.set_index("etf_cd")


def build_snapshot():
    cur, prev = snapshot(CUR), snapshot(PREV)
    rows = []
    for cd, r in cur.iterrows():
        p = prev.loc[cd] if cd in prev.index else None
        sub = r["sub_category"] if isinstance(r["sub_category"], str) else ""
        for m, label, unit, applies, d, w, lim, _, note in CONFIG:
            o = {"asof": CUR, "prev_asof": PREV, "etf_cd": cd, "isu_nm": r["isu_nm"], "sub_category": sub,
                 "aum": r["net_asset"], "metric": m, "label": label, "unit": unit, "warn": w, "limit": lim}
            if sub not in applies.split("|"):
                continue

            def evaluate(x):
                if x is None:
                    return np.nan, None, ""
                v = x.get(m, np.nan)
                if m in ("issuer_top1", "issuer_top5", "spc_w") and x.get("credit_w", 0) < 0.2:
                    return np.nan, "해당없음", "신용물 20% 미만(국공채·합성형)"
                if m == "swap_top1" and (not x.get("swap_w") or str(x["isu_nm"]).startswith("TIGER")):
                    return np.nan, "데이터부족", "스왑 종목명에 거래상대방 없음"
                if pd.isna(v):
                    return np.nan, "데이터부족", "지표 산출 불가"
                s = status(v, d, w, lim)
                reason = ""
                if m == "cover_15_lu0" and status(x.get("cover_best"), d, w, lim) != s:
                    s, reason = "판단보류", "만기 미상분 처리에 따라 판정이 바뀜(만기 확인 필요)"
                return v, s, reason

            v, s, reason = evaluate(r)
            pv, ps, _ = evaluate(p) if p is not None else (np.nan, None, "")
            o.update(value=v, status=s, reason=reason, prev_value=pv, prev_status=ps,
                     change=change(s, ps, v, pv, d, unit) if p is not None else "비교불가")
            rows.append(o)
        # 데이터 품질 행(판정과 별개)
        idr, gap = r.get("mat_id_rate"), r.get("cash_check")
        for m, label, v, bad, why in (
            ("mat_id_rate", "만기 식별률(신용물·특수채)", idr, pd.notna(idr) and idr < MIN_ID_RATE, "만기 식별률 80% 미만"),
            ("cash_check", "(증권+원화현금)÷설정현금액−1", gap, pd.notna(gap) and abs(gap) > CASH_GAP_TOL,
             "구성종목 합계가 설정현금액과 1% 넘게 차이"),
        ):
            if pd.isna(v):
                continue
            pvv = p.get(m) if p is not None else np.nan
            pbad = (pvv < MIN_ID_RATE) if m == "mat_id_rate" else (abs(pvv) > CASH_GAP_TOL) if pd.notna(pvv) else None
            rows.append({"asof": CUR, "prev_asof": PREV, "etf_cd": cd, "isu_nm": r["isu_nm"], "sub_category": sub,
                         "aum": r["net_asset"], "metric": m, "label": label, "unit": "ratio", "warn": np.nan, "limit": np.nan,
                         "value": v, "status": "데이터부족" if bad else "정상", "reason": why if bad else "",
                         "prev_value": pvv, "prev_status": None if pd.isna(pvv) else ("데이터부족" if pbad else "정상"),
                         "change": "비교불가" if pd.isna(pvv) else ("유지" if bool(bad) == bool(pbad) else ("신규 이상" if bad else "해소"))})
    df = pd.DataFrame(rows)
    # 구성금액 불일치가 있는 상품의 초과·악화는 자료 확인 후 재판정 대상으로 표시
    gap_bad = set(df.loc[(df.metric == "cash_check") & (df.status == "데이터부족"), "etf_cd"])
    df["data_check"] = np.where(df.etf_cd.isin(gap_bad) & df.change.isin(["신규 초과", "초과 악화"]),
                                "구성금액 불일치(자료 확인 후 재판정)", "")
    return df


def build_drivers():
    hs = []
    for day in (CUR, PREV):
        h = holdings(day)
        h = h[h["category"] == "단기자금"]
        h = pd.concat([fund_view(g) for _, g in h.groupby("etf_cd")])
        h["asof"] = day
        hs.append(h)
    h = pd.concat(hs)
    cr = h[h["type"].isin(CREDIT_TYPES)]
    iss = cr.pivot_table(index=["etf_cd", "issuer"], columns="asof", values="w", aggfunc="sum").fillna(0)
    iss = iss.rename(columns={CUR: "w_now", PREV: "w_prev"}).reset_index()
    iss["delta"] = iss.w_now - iss.w_prev
    iss["rank"] = iss.groupby("etf_cd").w_now.rank(ascending=False, method="first").astype(int)
    iss["spc"] = iss.issuer.isin(set(cr.loc[cr.spc, "issuer"]))
    keep = ["etf_cd", "issuer", "compst_cd", "compst_nm", "type", "days_f", "bucket", "w"]
    a = h[h["asof"] == CUR][keep].rename(columns={"w": "w_now", "days_f": "days"})
    b = h[h["asof"] == PREV][["etf_cd", "compst_cd", "w"]].rename(columns={"w": "w_prev"})
    b = b.groupby(["etf_cd", "compst_cd"], as_index=False).w_prev.sum()
    hold = a.merge(b, on=["etf_cd", "compst_cd"], how="outer")
    hold["status"] = np.select([hold.w_prev.isna(), hold.w_now.isna()], ["신규 편입", "편출"], "유지")
    # 편출 종목의 이름·발행사 보완
    old = h[h["asof"] == PREV][keep[:6]].drop_duplicates(["etf_cd", "compst_cd"]).set_index(["etf_cd", "compst_cd"])
    idx = hold.compst_nm.isna()
    for c in ("issuer", "compst_nm", "type"):
        hold.loc[idx, c] = [old[c].get((e, k)) for e, k in zip(hold.loc[idx, "etf_cd"], hold.loc[idx, "compst_cd"])]
    hold[["w_now", "w_prev"]] = hold[["w_now", "w_prev"]].fillna(0)
    hold["delta"] = hold.w_now - hold.w_prev
    return iss.sort_values(["etf_cd", "rank"]), hold.sort_values(["etf_cd", "w_now"], ascending=[True, False])


def build_flows():
    liq = pd.read_csv(PROC / "liquidity_stats.csv", dtype={"isu_cd": str}).set_index("isu_cd")
    d = query("""SELECT d.bas_dd, d.isu_cd etf_cd, e.isu_nm, e.sub_category, d.list_shrs, d.net_asset
                 FROM etf_daily d JOIN dim_etf e ON e.isu_cd = d.isu_cd
                 WHERE e.category = '단기자금' AND e.isu_nm NOT LIKE '%%합성%%' ORDER BY d.isu_cd, d.bas_dd""")
    d["bas_dd"] = pd.to_datetime(d.bas_dd)
    d[["list_shrs", "net_asset"]] = d[["list_shrs", "net_asset"]].astype(float)
    bad = set(liq.index[(liq.get("split_suspect", 0) == 1) | (liq.get("dated", False) == True)])  # noqa: E712
    d = d[~d.etf_cd.isin(bad)]
    out = []
    for cd, g in d.groupby("etf_cd"):
        g = g.copy()
        s = g.list_shrs
        for n, (w, a) in FLOW_RULES.items():
            drop = 1 - s / s.shift(n)
            g[f"drop{n}"] = drop
            g[f"alert{n}"] = np.select([drop.isna(), drop >= a, drop >= w], ["산출불가", "경보", "주의"], "정상")
        out.append(g)
    return pd.concat(out)


def episodes(flag):
    return int((flag & ~flag.shift(1, fill_value=False)).sum())


def build_backtest(fl):
    rows = []
    mm = fl[fl.sub_category == "머니마켓"]
    for cd, g in mm.groupby("etf_cd"):
        g = g.set_index("bas_dd")
        for n, ths in BT_THRESH.items():
            x = g[f"drop{n}"]
            obs = int(x.notna().sum())
            for t in ths:
                f = (x >= t).fillna(False)
                q4, dec = f["2025-10-01":"2025-12-31"], f["2025-12-01":"2025-12-31"]
                rows.append({"scope": cd, "isu_nm": g.isu_nm.iat[0], "window": n, "threshold": t,
                             "alert_days": int(f.sum()), "episodes": episodes(f), "obs_days": obs,
                             "alert_rate": f.sum() / obs if obs else np.nan,
                             "first_alert_2025q4": q4[q4].index.min(), "first_alert_202512": dec[dec].index.min()})
    bt = pd.DataFrame(rows)
    agg = (bt.groupby(["window", "threshold"])
           .agg(alert_days=("alert_days", "sum"), episodes=("episodes", "sum"), obs_days=("obs_days", "sum"),
                products_alerted=("alert_days", lambda s: int((s > 0).sum())), products=("scope", "nunique"))
           .reset_index())
    agg["alert_rate"] = agg.alert_days / agg.obs_days
    agg["scope"], agg["isu_nm"] = "머니마켓 전체", "머니마켓 전체"
    return pd.concat([agg, bt], ignore_index=True)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    cfg = pd.DataFrame(CONFIG, columns=["metric", "label", "unit", "applies_to", "direction", "warn", "limit", "source", "note"])
    cfg.to_csv(OUT / "limits_config.csv", index=False, encoding="utf-8-sig")
    snap = build_snapshot()
    snap.to_csv(OUT / "check_snapshot.csv", index=False, encoding="utf-8-sig")
    iss, hold = build_drivers()
    iss.to_csv(OUT / "check_drivers.csv", index=False, encoding="utf-8-sig")
    hold.to_csv(OUT / "check_holdings.csv", index=False, encoding="utf-8-sig")
    fl = build_flows()
    fl.to_csv(OUT / "flow_alerts_daily.csv", index=False, encoding="utf-8-sig")
    bt = build_backtest(fl)
    bt.to_csv(OUT / "alert_backtest.csv", index=False, encoding="utf-8-sig")
    print("점검표", len(snap), "행 /", snap.etf_cd.nunique(), "종")
    print(snap.groupby("status", dropna=False).size().to_dict())
    print(snap.groupby("change").size().to_dict())
    print("원인 발행사", len(iss), "/ 종목", len(hold), "/ 일별 경보", len(fl), "/ 검증", len(bt))


if __name__ == "__main__":
    main()
