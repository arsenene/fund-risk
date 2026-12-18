"""모의 한도 모니터링표: 단기자금 ETF별 지표 → 정상 / 주의(경보선) / 초과(한도).

한도·경보선은 이 분석을 위해 정한 **모의 내부 기준**이다(규정 수치 아님).
입력: exposure_<date>.csv, stress_<date>.csv  →  출력: limits_<date>.csv
"""
import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from config import PROC  # noqa: E402

# 지표, 방향(high=클수록 위험), 경보선, 한도, 설명
LIMITS = [
    ("issuer_top1", "high", 0.05, 0.07, "동일 발행사(신용물) 비중"),
    ("issuer_top5", "high", 0.25, 0.30, "상위 5개 발행사 비중"),
    ("spc_w", "high", 0.40, 0.50, "유동화 관련 추정 비중(발행사명 기준, 신용보강기관 미반영)"),
    ("wam_eff_days", "high", 60, 90, "가중평균 잔존일수(가정 포함)"),
    ("cover_15_lu0", "low", 1.0, 0.5, "7일 내 현금화분 / 15% 환매"),
    ("cover_obs_lu0", "low", 1.0, 0.5, "7일 내 현금화분 / 과거 최악 5일 유출"),
    ("swap_top1", "high", 0.25, 0.35, "최대 스왑 거래상대방 비중"),
]


MIN_ID_RATE = 0.8  # 신용물 만기 식별률 데이터 품질 경보선(판정과는 별개)


def status(v, direction, warn, lim):
    if v is None or (isinstance(v, float) and np.isnan(v)):
        return "-"
    if direction == "high":
        return "초과" if v > lim else "주의" if v > warn else "정상"
    return "초과" if v < lim else "주의" if v < warn else "정상"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default="2026-12-17")
    a = ap.parse_args()
    ex = pd.read_csv(PROC / f"exposure_{a.date}.csv", dtype={"etf_cd": str})
    st = pd.read_csv(PROC / f"stress_{a.date}.csv", dtype={"etf_cd": str})
    ex = ex[ex["category"] == "단기자금"]
    df = ex.merge(st[["etf_cd", "wam_eff_days", "cover_15_lu0", "cover_obs_lu0", "mat_id_rate",
                      "L1", "L2", "LU", "obs_worst5d"]], on="etf_cd", how="left")
    # 만기 미상분이 전부 7일 내 만기라고 볼 때의 상한값 → 하한(LU 0%)과 상태가 다르면 '가정 의존'
    best7 = df["L1"] + df["L2"] + df["LU"]
    df["cover_15_lu0_best"] = best7 / 0.15
    df["cover_obs_lu0_best"] = best7 / df["obs_worst5d"]
    df = df.sort_values("net_asset", ascending=False)
    rows = []
    for _, r in df.iterrows():
        o = {"etf_cd": r["etf_cd"], "isu_nm": r["isu_nm"], "sub_category": r["sub_category"],
             "aum_억": round(r["net_asset"] / 1e8)}
        n_breach = n_warn = 0
        for col, d, w, lim, _ in LIMITS:
            v = r.get(col)
            if col == "swap_top1" and (not r.get("swap_w") or str(r["isu_nm"]).startswith("TIGER")):
                v = np.nan  # TIGER 합성은 TRS 종목명에 거래상대방이 없어 측정 불가
            if col in ("wam_eff_days", "cover_15_lu0", "cover_obs_lu0") and r["sub_category"] != "머니마켓":
                v = np.nan  # 잔존일수·환매 대응 한도는 머니마켓형에만 적용
            if col in ("issuer_top1", "issuer_top5", "spc_w") and r.get("credit_w", 0) < 0.2:
                v = np.nan  # 신용물이 거의 없는 ETF(국공채·합성)는 신용 집중 한도 비대상
            s = status(v, d, w, lim)
            if col.startswith("cover_") and s != "-":
                s_best = status(r[col + "_best"], d, w, lim)
                if s_best != s:
                    s = "판단보류"  # 만기 미상분 처리에 따라 판정이 바뀜 → 만기 확인 필요
            o[col] = v
            o[col + "_상태"] = s
            n_breach += s == "초과"
            n_warn += s == "주의"
        o["초과수"], o["주의수"] = n_breach, n_warn
        idr = r.get("mat_id_rate")
        o["만기식별률"] = idr
        o["데이터경보"] = "식별률 80% 미만" if pd.notna(idr) and idr < MIN_ID_RATE else ""
        rows.append(o)
    out = pd.DataFrame(rows)
    out.to_csv(PROC / f"limits_{a.date}.csv", index=False, encoding="utf-8-sig")
    # 한도 근거 보강: 동종(머니마켓형) 상품의 실제 분포와 나란히 둔다
    peer = out[out["sub_category"] == "머니마켓"]
    defs = pd.DataFrame(LIMITS, columns=["지표", "방향", "경보선", "한도", "설명"])
    for q in (0.25, 0.5, 0.75):
        defs[f"머니마켓_p{int(q * 100)}"] = [pd.to_numeric(peer[c], errors="coerce").quantile(q)
                                         for c in defs["지표"]]
    defs.to_csv(PROC / "limits_definition.csv", index=False, encoding="utf-8-sig")
    print(defs.drop(columns="설명").round(3).to_string())
    pd.set_option("display.width", 250)
    show = ["isu_nm"] + [c + "_상태" for c, *_ in LIMITS] + ["초과수", "주의수", "데이터경보"]
    print(out[show].head(25).to_string())


if __name__ == "__main__":
    main()
