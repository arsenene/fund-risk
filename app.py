"""단기자금·채권형 ETF 위험 점검 — Streamlit 앱.

data/processed/의 분석 결과 CSV만 읽는다(DB 불필요).
실행: streamlit run app.py
"""
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

PROC = Path(__file__).resolve().parent / "data" / "processed"
ASOF = "2026-12-17"

# 색: 강조(파랑)·비교(주황)·나머지(회색), 상태색은 항상 글자 라벨과 함께
BLUE, ORANGE, GRAY = "#257de0", "#f47230", "#c2c2c2"
INK2, GRID, AXIS = "#666666", "#e7e7e7", "#c2c2c2"
GOOD, WARN, CRIT = "#0aac23", "#fbb315", "#dc3c3d"
FONT = "Malgun Gothic, Apple SD Gothic Neo, Noto Sans KR, sans-serif"

st.set_page_config(page_title="단기자금·채권형 ETF 위험 점검", page_icon="📊", layout="wide")


# ---------- 데이터 ----------
@st.cache_data
def load():
    rd = lambda f: pd.read_csv(PROC / f, encoding="utf-8-sig")  # noqa: E731
    return {
        "stress": rd(f"stress_{ASOF}.csv"),
        "expo": rd(f"exposure_{ASOF}.csv"),
        "limits": rd(f"limits_{ASOF}.csv"),
        "limdef": rd("limits_definition.csv"),
        "comp": rd("composition_2025.csv"),
        "liq": rd("liquidity_stats.csv"),
        "rates22": rd("stress_2022_rates.csv"),
        "etf22": rd("stress_2022_etf.csv"),
    }


D = load()


def style(fig, h=360, y_title=None, y_fmt=None, x_title=None):
    fig.update_layout(
        height=h, margin=dict(l=8, r=8, t=30, b=8), plot_bgcolor="#ffffff", paper_bgcolor="#ffffff",
        font=dict(family=FONT, size=12, color="#191919"), hoverlabel=dict(font_family=FONT),
        legend=dict(orientation="h", y=1.08, x=0, font=dict(color=INK2)), bargap=0.25,
    )
    fig.update_xaxes(showgrid=False, linecolor=AXIS, tickfont=dict(color=INK2), title=x_title)
    fig.update_yaxes(gridcolor=GRID, zeroline=False, linecolor=AXIS, tickfont=dict(color=INK2),
                     title=y_title, tickformat=y_fmt)
    return fig


def pct(x, d=1):
    return "—" if pd.isna(x) else f"{x * 100:.{d}f}%"


def eok(x):
    return f"{x / 1e12:.1f}조" if x >= 1e12 else f"{x / 1e8:,.0f}억"


# ---------- 사이드바 ----------
st.sidebar.title("ETF 위험 점검")
PAGES = ["개요", "유동성 점검 (가정 조정)", "유출 구간 구성 변화", "위기상황 테스트", "노출·모의 한도", "2022 단기 신용경색"]
_q = st.query_params.get("p", "0")
page = st.sidebar.radio("화면", PAGES, index=int(_q) if _q.isdigit() and int(_q) < len(PAGES) else 0)
st.sidebar.caption(
    f"기준일 {ASOF} 구성 · 시세 2020.01~2026.11\n\n공시 자료(KRX 구성종목·일별 시세, 한국은행 ECOS)로 재구성한 외부 추정이며 "
    "운용사 내부 자료와 다를 수 있습니다."
)
st.sidebar.markdown("[코드 · GitHub](https://github.com/arsenene/fund-risk)")

S = D["stress"].copy()
S["유형"] = S["sub_category"]

# =====================================================================
if page == "개요":
    st.title("단기자금·채권형 ETF 위험 점검")
    st.caption("공시 자료로 본 시장·신용·유동성 위험과 위기상황 테스트 · 관측과 가정을 구분해 제시합니다.")
    mm = S[S["유형"] == "머니마켓"]
    c = st.columns(4)
    c[0].metric("분석 대상 (실물 단기자금)", f"{len(S)}종")
    c[1].metric("가정에 따라 판정이 바뀜", f"{(S['judge_15'].str.startswith('가정')).sum()}종")
    c[2].metric("충당비율 중앙값 (머니마켓)", f"{mm['cover_15_lu0'].median():.2f}배")
    c[3].metric("결합 시나리오 손실 (머니마켓)",
                f"{mm['combined_15'].min() * 100:.1f}~{mm['combined_15'].max() * 100:.1f}%")
    st.caption(f"대상 {len(S)}종 중 머니마켓형 {len(mm)}종 · 충당비율은 15% 환매, 7일 누적, 만기 미상분 0% 가정 · "
               "결합 시나리오는 금리 +100bp·스프레드 +150bp·15% 환매")
    st.markdown(
        """
**핵심 관찰**
- **유출은 실제로 일어났다.** 머니마켓 최대 상품의 상장좌수는 2025년 마지막 20거래일 동안 22.6% 줄었고, 같은 기준으로 2024년에는 27.8% 늘었다.
- **판정은 만기를 알 수 없는 자산에 좌우된다.** 공시만으로 만기를 확인할 수 없는 신용물이 많아, 그중 7일 내 만기 비율 가정에 따라 15% 환매 충당 여부가 바뀐다. → *유동성 점검* 화면에서 직접 조정해 볼 수 있다.
- **평가손실이 작더라도 환매 대응 여력은 별도로 점검해야 한다.** 금리 +100bp·스프레드 +150bp·15% 환매를 함께 가정해도 손실은 대부분 1% 안팎이다.
- **유출 후 잔존 포트폴리오의 집중도가 올라갔다.** 2025년 말 유출 기간에 7일 내 확인 만기 자산은 줄고 상위 5개 발행사 비중과 HHI는 올랐다.
"""
    )
    st.markdown(
        """
**유동성 버킷** L1 현금·예금·RP·국고·통안 / L2 7일 이내 만기 / L3 8~30일 / L4 30일 초과 / **LU 만기 미상 신용물**
· 충당비율 = 7일 안에 쓸 수 있는 자산 ÷ 현금 지급 필요액 (1배 이상이면 만기 전 매각 없이 대응)
"""
    )

# =====================================================================
elif page == "유동성 점검 (가정 조정)":
    st.title("유동성 점검: 가정에 따른 판정 변화")
    st.caption("7일 누적 기준, 만기 전 매각 없이 L1+L2와 만기 미상분 중 7일 내 만기분으로 환매를 감당할 수 있는지 봅니다.")
    a, b, c, d = st.columns(4)
    r = a.slider("환매율 (7일 누적)", 5, 30, 15, 1, format="%d%%") / 100
    p = b.slider("만기 미상분 중 7일 내 만기 비율", 0, 100, 0, 5, format="%d%%") / 100
    cash = c.slider("현금 환매 비중", 25, 100, 100, 5, format="%d%%") / 100
    grp = d.selectbox("유형", ["전체", "머니마켓", "단기채"])

    T = S if grp == "전체" else S[S["유형"] == grp]
    T = T.copy()
    known = T["L1"] + T["L2"]
    keep = 1 - r * (1 - cash)  # 바스켓(현물) 지급분이 모든 자산을 같은 비율로 덜어 간다는 모형 가정
    need = r * cash
    T["avail"] = (known + p * T["LU"]) * keep
    T["cover"] = T["avail"] / need
    lo, hi = known * keep / need, (known + T["LU"]) * keep / need
    T["판정"] = ["확인분만으로 충당" if l >= 1 else ("미상분 모두 넣어도 부족" if h < 1 else "가정에 따라 달라짐")
                for l, h in zip(lo, hi)]
    T["필요 최소 LU 만기 비중"] = ((need / keep - known) / T["LU"]).where(T["LU"] > 0).clip(lower=0)
    T.loc[T["판정"] != "가정에 따라 달라짐", "필요 최소 LU 만기 비중"] = float("nan")

    k = st.columns(4)
    k[0].metric("충당 (현재 가정)", f"{(T['cover'] >= 1).sum()} / {len(T)}종")
    k[1].metric("✅ 확인분만으로 충당", f"{(T['판정'] == '확인분만으로 충당').sum()}종")
    k[2].metric("⚠️ 가정에 따라 달라짐", f"{(T['판정'] == '가정에 따라 달라짐').sum()}종")
    k[3].metric("⛔ 미상분 모두 넣어도 부족", f"{(T['판정'] == '미상분 모두 넣어도 부족').sum()}종")

    T = T.sort_values("cover", ascending=True)
    sel = st.selectbox("강조할 상품", T.sort_values("aum", ascending=False)["isu_nm"].tolist())
    colors = [BLUE if n == sel else GRAY for n in T["isu_nm"]]
    XMAX = 3.0  # 국고·통안 위주 상품은 6배 이상이라 축을 3배에서 자르고 막대 끝에 실제 값 표시
    fig = go.Figure(go.Bar(
        x=T["cover"].clip(upper=XMAX), y=T["isu_nm"],
        text=[f"{v:.1f}배 ▸" if v > XMAX else "" for v in T["cover"]], textposition="inside", insidetextanchor="end",
        textfont=dict(color="#191919", size=11), orientation="h", marker=dict(color=colors, line=dict(width=0)),
        customdata=pd.DataFrame({"a": T["L1"] + T["L2"], "lu": T["LU"], "j": T["판정"], "c": T["cover"]}).values,
        hovertemplate="<b>%{y}</b><br>충당비율 %{customdata[3]:.2f}배<br>L1+L2 %{customdata[0]:.1%} · 만기 미상 %{customdata[1]:.1%}"
                      "<br>%{customdata[2]}<extra></extra>",
    ))
    fig.add_vline(x=1, line=dict(color="#474747", width=1, dash="dash"), annotation_text="1.0배 (충당 기준)",
                  annotation_position="bottom right", annotation_font_color=INK2)
    style(fig, h=max(360, 18 * len(T) + 60), x_title="충당비율 (배)")
    fig.update_layout(uniformtext=dict(minsize=10, mode="show"))
    fig.update_xaxes(showgrid=True, gridcolor=GRID, range=[0, XMAX * 1.02])
    st.plotly_chart(fig, width="stretch")

    s = T[T["isu_nm"] == sel].iloc[0]
    st.markdown(
        f"**{sel}** — 순자산 {eok(s['aum'])}, L1+L2 {pct(s['L1'] + s['L2'])}, 만기 미상 {pct(s['LU'])} → "
        f"충당비율 **{s['cover']:.2f}배** ({s['판정']}). "
        + (f"만기 전 매각 없이 감당하려면 만기 미상분 중 **{pct(s['필요 최소 LU 만기 비중'])} 이상**이 7일 안에 만기가 와야 합니다."
           if pd.notna(s["필요 최소 LU 만기 비중"]) else "")
    )
    st.caption(
        f"참고(고정 가정, 15% 환매·전액 현금·만기 미상 0%): 첫날 일시 청구 T+1 지급 {s['cover_front15']:.2f}배, "
        f"5일 분산 청구 {s['cover_even15']:.2f}배. 투자설명서상 환매자산은 청구 다음 영업일(T+1)에 지급됩니다. "
        "Repo 조달은 반영하지 않았습니다."
    )
    with st.expander("표로 보기"):
        out = T[["isu_nm", "유형", "aum", "L1", "L2", "LU", "cover", "판정", "필요 최소 LU 만기 비중"]].sort_values("aum", ascending=False)
        out = out.assign(aum=out["aum"].map(eok), **{c: out[c].map(pct) for c in ["L1", "L2", "LU", "필요 최소 LU 만기 비중"]},
                         cover=out["cover"].map(lambda v: f"{v:.2f}배"))
        st.dataframe(out.rename(columns={"isu_nm": "ETF", "aum": "순자산", "LU": "만기 미상", "cover": "충당비율"}),
                     hide_index=True, width="stretch")

# =====================================================================
elif page == "유출 구간 구성 변화":
    st.title("2025년 말 유출 구간 구성 변화")
    st.caption("2025.12.01~2026.01.09 일별 구성종목(관측). 편출은 관측일 뿐 매각 확정이 아닙니다(만기 상환·교체·현물 환매도 같은 모습).")
    C = D["comp"].copy()
    C["bas_dd"] = pd.to_datetime(C["bas_dd"])
    C = C[C["bas_dd"] >= "2025-12-01"]  # 11/28은 일부 상품의 좌수 반영이 하루 늦어 제외
    order = C.groupby("isu_nm")["aum"].max().sort_values(ascending=False).index.tolist()
    sel = st.selectbox("상품", order)
    X = C[C["isu_nm"] == sel].sort_values("bas_dd")
    base = X.iloc[0]
    X = X.assign(shr_idx=X["shrs"] / base["shrs"] - 1, known7=X["L1"] + X["L2"])
    panels = [
        ("상장좌수 변화 (12/01 대비)", "shr_idx", ".0%"),
        ("7일 내 확인 만기 자산 (L1+L2)", "known7", ".1%"),
        ("상위 5개 발행사 비중", "top5_w", ".1%"),
        ("발행사 HHI", "hhi", ",.0f"),
    ]
    cols = st.columns(2)
    for i, (title, col, fmt) in enumerate(panels):
        f = go.Figure(go.Scatter(x=X["bas_dd"], y=X[col], mode="lines", line=dict(color=BLUE, width=2),
                                 hovertemplate="%{x|%m/%d} %{y:" + fmt + "}<extra></extra>"))
        style(f, h=250, y_fmt=fmt).update_layout(title=dict(text=title, font=dict(size=13), x=0))
        cols[i % 2].plotly_chart(f, width="stretch")
    last = X.iloc[-1]
    st.markdown(
        f"12/01 → {last['bas_dd']:%m/%d}: 좌수 {pct(last['shr_idx'])}, 7일 내 확인 만기 {pct(base['L1'] + base['L2'])} → "
        f"{pct(last['known7'])}, 상위 5개 발행사 {pct(base['top5_w'])} → {pct(last['top5_w'])}, HHI {base['hhi']:.0f} → {last['hhi']:.0f}"
    )
    st.caption("만기 미상 자산 비중이 크면 전체 유동성 완충분의 변화는 확정할 수 없고, 집중도 상승이 곧 신용위험 상승을 뜻하지도 않습니다.")
    with st.expander("표로 보기"):
        st.dataframe(X[["bas_dd", "shrs", "aum", "L1", "L2", "LU", "top1_w", "top5_w", "hhi", "wam_eff_days", "n_hold"]]
                     .assign(bas_dd=X["bas_dd"].dt.date), hide_index=True, width="stretch")

# =====================================================================
elif page == "위기상황 테스트":
    st.title("위기상황 테스트: 결합 시나리오")
    st.caption("금리 +100bp · 단기 신용스프레드 +150bp · 5영업일 15% 환매. 유동자산부터 지급하고 L3 이후 매각분에만 급매 할인 50bp 적용.")
    T = S.sort_values("combined_15")
    fig = go.Figure()
    for lab, col, color in (("금리 평가손실", "loss_rate100", BLUE), ("스프레드 평가손실", "loss_spr150", ORANGE)):
        fig.add_bar(y=T["isu_nm"], x=T[col], name=lab, orientation="h", marker=dict(color=color, line=dict(color="#ffffff", width=2)),
                    hovertemplate="%{y}<br>" + lab + " %{x:.2%}<extra></extra>")
    fig.add_scatter(y=T["isu_nm"], x=T["combined_15"], mode="markers", name="결합 손실(할인비용 포함)",
                    marker=dict(color="#191919", size=8, symbol="line-ns-open", line=dict(width=2)),
                    hovertemplate="%{y}<br>결합 손실 %{x:.2%}<extra></extra>")
    style(fig, h=18 * len(T) + 80, x_title="잔존 투자자 손실", y_fmt=None).update_layout(barmode="stack", legend_traceorder="normal")
    fig.update_xaxes(tickformat=".1%", showgrid=True, gridcolor=GRID)
    st.plotly_chart(fig, width="stretch")
    st.caption("손실은 대부분 평가손실입니다. 유동자산부터 지급하므로 환매 후 1위 발행사 비중이 오르는 상품이 많습니다.")
    with st.expander("표로 보기"):
        o = T[["isu_nm", "유형", "loss_rate100", "loss_spr150", "sold_discounted_15", "sale_cost_15", "combined_15", "top1_before", "top1_after_15"]]
        o = o.sort_values("combined_15", ascending=False)
        st.dataframe(o.assign(**{c: o[c].map(lambda v: pct(v, 2)) for c in o.columns[2:]}).rename(columns={
            "isu_nm": "ETF", "loss_rate100": "금리 평가손실", "loss_spr150": "스프레드 평가손실", "sold_discounted_15": "만기 전 할인 매각",
            "sale_cost_15": "할인비용", "combined_15": "결합 손실", "top1_before": "1위 발행사(전)", "top1_after_15": "1위 발행사(후)"}),
            hide_index=True, width="stretch")

# =====================================================================
elif page == "노출·모의 한도":
    st.title("위험 노출 진단과 모의 한도")
    st.caption(f"{ASOF} 구성, 순자산은 2026.11.30 기준. 한도 수치는 분석용 예시이며 규정 수치가 아닙니다.")
    E = D["expo"].copy()
    cats = ["전체"] + E["sub_category"].dropna().value_counts().index.tolist()
    g = st.selectbox("유형", cats, index=cats.index("머니마켓") if "머니마켓" in cats else 0)
    if g != "전체":
        E = E[E["sub_category"] == g]
    E = E.sort_values("net_asset", ascending=False)
    o = pd.DataFrame({
        "ETF": E["isu_nm"], "순자산": E["net_asset"].map(eok), "신용물": E["credit_w"].map(pct),
        "1위 발행사": E["issuer_top1"].map(pct), "상위 5개": E["issuer_top5"].map(pct), "HHI": (E["issuer_hhi"] * 1e4).round(0),
        "유동화 관련 추정": E["spc_w"].map(pct), "만기 확인 비중": E["mat_known_w"].map(pct),
        "스왑 최대 거래상대방": E["swap_top1"].map(pct),
    })
    st.dataframe(o, hide_index=True, width="stretch")
    st.subheader("모의 한도표")
    LD = D["limdef"]
    is_pct = ~LD["지표"].isin(["wam_eff_days", "cover_15_lu0", "cover_obs_lu0"])
    fmtv = lambda v, ip, unit: "—" if pd.isna(v) else (pct(v) if ip else (f"{v:.0f}{unit}" if unit == "일" else f"{v:.2f}{unit}"))  # noqa: E731
    unit = LD["지표"].map({"wam_eff_days": "일", "cover_15_lu0": "배", "cover_obs_lu0": "배"}).fillna("")
    st.dataframe(pd.DataFrame({
        "지표": LD["설명"], "방향": LD["방향"].map({"high": "높을수록 위험", "low": "낮을수록 위험"}),
        "경보선": [fmtv(v, i, u) for v, i, u in zip(LD["경보선"], is_pct, unit)],
        "한도": [fmtv(v, i, u) for v, i, u in zip(LD["한도"], is_pct, unit)],
        "머니마켓 25/50/75분위": [" / ".join(fmtv(x, i, u) for x in r) for r, i, u in
                              zip(LD[["머니마켓_p25", "머니마켓_p50", "머니마켓_p75"]].values, is_pct, unit)],
    }), hide_index=True, width="stretch")
    L = D["limits"].sort_values("aum_억", ascending=False)
    if g != "전체":
        L = L[L["sub_category"] == g]
    st.markdown("**상품별 판정** (정상·주의·초과, 만기 식별률 80% 미만은 데이터 경보)")
    cell = lambda v, s, f: "—" if pd.isna(v) else f"{f(v)} ({s})"  # noqa: E731
    st.dataframe(pd.DataFrame({
        "ETF": L["isu_nm"], "순자산": (L["aum_억"] * 1e8).map(eok),
        "1위 발행사": [cell(v, s, pct) for v, s in zip(L["issuer_top1"], L["issuer_top1_상태"])],
        "상위 5개": [cell(v, s, pct) for v, s in zip(L["issuer_top5"], L["issuer_top5_상태"])],
        "유동화 관련": [cell(v, s, pct) for v, s in zip(L["spc_w"], L["spc_w_상태"])],
        "가중잔존일수": [cell(v, s, lambda x: f"{x:.0f}일") for v, s in zip(L["wam_eff_days"], L["wam_eff_days_상태"])],
        "충당비율(15%)": [cell(v, s, lambda x: f"{x:.2f}배") for v, s in zip(L["cover_15_lu0"], L["cover_15_lu0_상태"])],
        "초과": L["초과수"], "주의": L["주의수"], "만기 식별률": L["만기식별률"].map(pct), "데이터 경보": L["데이터경보"].fillna(""),
    }), hide_index=True, width="stretch")

# =====================================================================
elif page == "2022 단기 신용경색":
    st.title("2022년 10~11월 단기 신용경색 재현 (관측)")
    R = D["rates22"].copy(); R["bas_dd"] = pd.to_datetime(R["bas_dd"])
    c1, c2 = st.columns(2)
    f1 = go.Figure()
    f1.add_scatter(x=R["bas_dd"], y=R["cp_cd_bp"], mode="lines", name="CP91 − CD91", line=dict(color=BLUE, width=2),
                   hovertemplate="%{x|%Y-%m-%d} %{y:.0f}bp<extra>CP91−CD91</extra>")
    f1.add_scatter(x=R["bas_dd"], y=R["aa_ktb3_bp"], mode="lines", name="회사채 AA− 국고 3년 대비", line=dict(color=ORANGE, width=2),
                   hovertemplate="%{x|%Y-%m-%d} %{y:.0f}bp<extra>AA−국고3년</extra>")
    style(f1, h=320, y_title="스프레드 (bp)").update_layout(title=dict(text="단기 신용스프레드", font=dict(size=13), x=0))
    c1.plotly_chart(f1, width="stretch")
    P = D["etf22"]
    P = P[P["sub_category"] == "단기채"].assign(amt=lambda x: x["flow_1004_1130"] / x["aum_0930"]).sort_values("amt", ascending=False)
    f2 = go.Figure(go.Bar(y=P["isu_nm"], x=P["amt"], orientation="h", marker=dict(color=BLUE, line=dict(width=0)),
                          customdata=P["shr_chg_0930_1130"],
                          hovertemplate="%{y}<br>순유출입 %{x:.1%} (9월 말 순자산 대비)<br>좌수 변화 %{customdata:.1%}<extra></extra>"))
    style(f2, h=320).update_layout(title=dict(text="단기채 ETF별 순유출입 (10/04~11/30, 9월 말 순자산 대비)", font=dict(size=13), x=0))
    f2.update_xaxes(tickformat=".0%", showgrid=True, gridcolor=GRID)
    c2.plotly_chart(f2, width="stretch")
    tot = P["flow_1004_1130"].sum() / P["aum_0930"].sum()
    st.markdown(f"단기채 ETF {len(P)}종 합산 순유출입: **{tot:.1%}** (9월 말 순자산 대비)")
    st.caption("스프레드는 한국은행 ECOS 금리로 계산. 순유출입은 좌수 변화 × NAV로 추정한 값입니다.")
    with st.expander("표로 보기"):
        st.dataframe(R[["bas_dd", "cd91", "cp91", "cp_cd_bp", "aa_ktb3_bp"]].assign(bas_dd=R["bas_dd"].dt.date),
                     hide_index=True, width="stretch")
