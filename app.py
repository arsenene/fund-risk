"""단기자금·채권형 ETF 위험 점검 — Streamlit 앱.

data/processed/의 분석 결과 CSV만 읽는다(DB 불필요).
실행: streamlit run app.py   (화면 지정: ?p=0~5)
"""
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

PROC = Path(__file__).resolve().parent / "data" / "processed"
ASOF = "2026-12-17"
REPO = "https://github.com/arsenene/fund-risk"

# 색: 강조(파랑)·비교(주황)·나머지(회색). 상태색은 항상 글자 라벨과 함께 쓴다.
BLUE, ORANGE, GRAY = "#257de0", "#f47230", "#cfd5de"
NAVY, INK, INK2 = "#14254a", "#191919", "#667085"
GRID, AXIS = "#eef0f3", "#c2c2c2"
GOOD, WARN, CRIT = "#0aac23", "#fbb315", "#dc3c3d"
FONT = "Pretendard, 'Malgun Gothic', 'Apple SD Gothic Neo', 'Noto Sans KR', sans-serif"

st.set_page_config(page_title="단기자금·채권형 ETF 위험 점검", page_icon="📊", layout="wide",
                   initial_sidebar_state="collapsed")

CSS = """
html, body, [class*="css"], .stApp, button, input, textarea, select { font-family: Pretendard, 'Malgun Gothic', sans-serif !important; }
.stApp { background: #f5f7fa; }
[data-testid="stHeader"], [data-testid="stToolbar"], [data-testid="stSidebar"], [data-testid="collapsedControl"],
footer, #MainMenu { display: none !important; }
.block-container { max-width: 1180px; padding-top: 1.2rem; padding-bottom: 3rem; }
h1, h2, h3 { letter-spacing: -0.02em; }

/* 상단 바 */
.topbar { display:flex; justify-content:space-between; align-items:center; padding: 6px 2px 14px; }
.brand { display:flex; align-items:center; gap:10px; font-weight:800; font-size:18px; color:#14254a; }
.brand .logo { width:30px; height:30px; border-radius:8px; background:linear-gradient(135deg,#1b64be,#257de0);
               display:flex; align-items:center; justify-content:center; color:#fff; font-size:15px; }
.topmeta { font-size:12.5px; color:#667085; }
.topmeta a { color:#1b64be; text-decoration:none; font-weight:600; margin-left:10px; }

/* 내비게이션(세그먼트) */
[data-testid="stSegmentedControl"] { margin-bottom: 6px; }
[data-testid="stSegmentedControl"] button { border-radius: 999px !important; padding: 6px 16px !important; font-weight:600; }

/* 히어로 */
.hero { background: linear-gradient(120deg, #14254a 0%, #1b4f9c 60%, #257de0 100%); color:#fff; border-radius:18px;
        padding: 34px 36px 30px; margin: 6px 0 18px; box-shadow: 0 10px 30px rgba(20,37,74,.18); }
.hero .eyebrow { font-size:12.5px; letter-spacing:.08em; opacity:.8; font-weight:600; }
.hero h1 { color:#fff; font-size:34px; font-weight:800; margin:8px 0 8px; padding:0; }
.hero p { margin:0; opacity:.88; font-size:15px; line-height:1.6; }
.hero .chips { margin-top:16px; display:flex; gap:8px; flex-wrap:wrap; }
.hero .chip { background: rgba(255,255,255,.14); border:1px solid rgba(255,255,255,.25); border-radius:999px;
              padding:4px 12px; font-size:12.5px; }

/* 페이지 머리말 */
.phead { margin: 8px 0 14px; }
.phead .eyebrow { color:#1b64be; font-weight:700; font-size:12.5px; letter-spacing:.06em; }
.phead h2 { font-size:26px; font-weight:800; color:#14254a; margin:4px 0 6px; padding:0; }
.phead p { color:#667085; font-size:14px; margin:0; line-height:1.6; }

/* KPI 카드 */
.kpis { display:grid; grid-template-columns: repeat(4, 1fr); gap:14px; margin: 4px 0 16px; }
.kpi { background:#fff; border:1px solid #e6e9ef; border-radius:14px; padding:16px 18px; box-shadow:0 1px 2px rgba(16,24,40,.04); }
.kpi .lab { font-size:13px; color:#667085; font-weight:600; display:flex; align-items:center; gap:6px; }
.kpi .val { font-size:28px; font-weight:800; color:#14254a; margin-top:6px; letter-spacing:-0.02em; }
.kpi .sub { font-size:12px; color:#98a2b3; margin-top:2px; }
.dot { width:9px; height:9px; border-radius:50%; display:inline-block; }

/* 카드(테두리 컨테이너) */
[class*="st-key-card"] { background:#fff; border-radius:14px !important; border-color:#e6e9ef !important;
    box-shadow:0 1px 2px rgba(16,24,40,.04); }
.ctitle { font-weight:700; font-size:15px; color:#14254a; margin:0 0 2px; }
.cdesc { font-size:12.5px; color:#667085; margin:0 0 6px; }

/* 핵심 관찰 카드 */
.finds { display:grid; grid-template-columns: repeat(2, 1fr); gap:14px; }
.find { background:#fff; border:1px solid #e6e9ef; border-radius:14px; padding:18px 20px; }
.find .n { color:#1b64be; font-weight:800; font-size:13px; }
.find h4 { margin:6px 0 6px; font-size:16px; color:#14254a; font-weight:800; padding:0; }
.find p { margin:0; font-size:13.5px; color:#475467; line-height:1.65; }

/* 콜아웃 */
.callout { background:#eef5fe; border:1px solid #cfe1fb; border-radius:12px; padding:14px 16px; font-size:14px; color:#1d2939; line-height:1.65; }
.note { font-size:12.5px; color:#98a2b3; margin-top:8px; line-height:1.6; }
.pill { display:inline-block; padding:2px 10px; border-radius:999px; font-size:12px; font-weight:700; }
.foot { margin-top:28px; padding-top:14px; border-top:1px solid #e6e9ef; font-size:12px; color:#98a2b3; line-height:1.7; }
"""


def _inject_css():
    import re as _re
    flat = _re.sub(r"/\*.*?\*/", "", CSS, flags=_re.S)
    flat = " ".join(flat.split())  # 빈 줄이 있으면 마크다운이 <style>을 끊으므로 한 줄로
    st.markdown('<link rel="stylesheet" href="https://cdn.jsdelivr.net/gh/orioncactus/pretendard@v1.3.9/dist/web/static/pretendard.min.css"><style>' + flat + "</style>", unsafe_allow_html=True)


_inject_css()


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
        "rates22": rd("stress_2022_rates.csv"),
        "etf22": rd("stress_2022_etf.csv"),
    }


D = load()
S = D["stress"].copy()
S["유형"] = S["sub_category"]


# ---------- 공통 ----------
def style(fig, h=360, y_title=None, y_fmt=None, x_title=None):
    fig.update_layout(
        height=h, margin=dict(l=4, r=8, t=10, b=4), plot_bgcolor="rgba(0,0,0,0)", paper_bgcolor="rgba(0,0,0,0)",
        font=dict(family=FONT, size=12, color=INK), hoverlabel=dict(font_family=FONT, bgcolor="#ffffff"),
        legend=dict(orientation="h", y=1.06, x=0, font=dict(color=INK2)), bargap=0.28,
    )
    fig.update_xaxes(showgrid=False, linecolor=AXIS, tickfont=dict(color=INK2), title=x_title, title_font_color=INK2)
    fig.update_yaxes(gridcolor=GRID, zeroline=False, linecolor=AXIS, tickfont=dict(color=INK2),
                     title=y_title, tickformat=y_fmt, title_font_color=INK2)
    return fig


def pct(x, d=1):
    return "—" if pd.isna(x) else f"{x * 100:.{d}f}%"


def eok(x):
    return f"{x / 1e12:.1f}조" if x >= 1e12 else f"{x / 1e8:,.0f}억"


_card_n = [0]


def card():
    _card_n[0] += 1
    return st.container(border=True, key=f"card{_card_n[0]}")


def phead(eyebrow, title, desc=""):
    st.markdown(f'<div class="phead"><div class="eyebrow">{eyebrow}</div><h2>{title}</h2><p>{desc}</p></div>',
                unsafe_allow_html=True)


def kpis(items):
    """items: (라벨, 값, 보조문구, 점 색 또는 None)"""
    html = "".join(
        f'<div class="kpi"><div class="lab">{f"<span class=dot style=background:{c}></span>" if c else ""}{l}</div>'
        f'<div class="val">{v}</div><div class="sub">{s}</div></div>' for l, v, s, c in items)
    st.markdown(f'<div class="kpis">{html}</div>', unsafe_allow_html=True)


def ctitle(title, desc=""):
    st.markdown(f'<div class="ctitle">{title}</div>' + (f'<div class="cdesc">{desc}</div>' if desc else ""),
                unsafe_allow_html=True)


def chart(fig):
    st.plotly_chart(fig, width="stretch", config={"displayModeBar": False})


# ---------- 상단 바 · 내비게이션 ----------
st.markdown(
    f'<div class="topbar"><div class="brand"><div class="logo">◆</div>단기자금·채권형 ETF 위험 점검</div>'
    f'<div class="topmeta">기준일 {ASOF.replace("-", ".")} · 공시 자료 기반 외부 추정<a href="{REPO}" target="_blank">GitHub ↗</a></div></div>',
    unsafe_allow_html=True,
)
PAGES = ["개요", "유동성 점검", "유출 구간 구성", "위기상황 테스트", "노출·모의 한도", "2022 신용경색"]
_q = st.query_params.get("p", "0")
_default = PAGES[int(_q)] if _q.isdigit() and int(_q) < len(PAGES) else PAGES[0]
page = st.segmented_control("화면", PAGES, default=_default, label_visibility="collapsed") or PAGES[0]

# =====================================================================
if page == "개요":
    mm = S[S["유형"] == "머니마켓"]
    st.markdown(
        f"""<div class="hero"><div class="eyebrow">시장 · 신용 · 유동성 위험 점검</div>
<h1>단기자금·채권형 ETF 위험 점검</h1>
<p>공시된 구성종목과 시세로 국내 단기자금·채권형 ETF의 위험 노출을 재구성하고, 환매가 몰릴 때 만기 전 매각 없이 대응할 수 있는지 점검합니다.<br>
관측(공시·시장 자료에서 그대로 계산한 값)과 가정(충격 크기, 만기 추정)을 구분해 제시합니다.</p>
<div class="chips"><span class="chip">일별 시세 176종 · 2020.01~2026.11</span><span class="chip">구성종목 공시 126종</span>
<span class="chip">위기상황 테스트 35종</span><span class="chip">구성 기준일 {ASOF.replace("-", ".")}</span></div></div>""",
        unsafe_allow_html=True,
    )
    kpis([
        ("분석 대상 (실물 단기자금)", f"{len(S)}종", f"그중 머니마켓형 {len(mm)}종", None),
        ("가정에 따라 판정이 바뀜", f"{(S['judge_15'].str.startswith('가정')).sum()}종", "만기 미상 자산 확인이 먼저 필요", WARN),
        ("충당비율 중앙값 (머니마켓)", f"{mm['cover_15_lu0'].median():.2f}배", "15% 환매 · 7일 누적 · 만기 미상 0%", None),
        ("결합 시나리오 손실 (머니마켓)", f"{mm['combined_15'].min() * 100:.1f}~{mm['combined_15'].max() * 100:.1f}%",
         "금리 +100bp · 스프레드 +150bp · 15% 환매", None),
    ])
    finds = [
        ("유출은 실제로 일어났다", "머니마켓 최대 상품인 KODEX 머니마켓액티브의 상장좌수는 2025년 마지막 20거래일 동안 22.6% 줄었다. 같은 기준으로 2024년에는 27.8% 늘어, 연말 유출을 반복적 계절 현상으로 보기는 어렵다."),
        ("판정은 만기를 알 수 없는 자산에 좌우된다", "공시만으로 만기를 확인할 수 없는 신용물이 많아, 그중 7일 내 만기 비율 가정에 따라 15% 환매 충당 여부가 바뀐다. 유동성 점검 화면에서 직접 조정해 볼 수 있다."),
        ("평가손실이 작더라도 환매 대응 여력은 별도로 점검해야 한다", "금리·스프레드 충격과 15% 환매를 함께 가정해도 손실은 대부분 1% 안팎의 평가손실이다. 반면 만기 전 매각 없이 감당할 수 있는지는 상품별로 크게 갈린다."),
        ("유출 후 잔존 포트폴리오의 집중도가 올라갔다", "KODEX 머니마켓액티브는 2025년 말 유출 기간에 7일 내 확인 만기 자산이 9.0%에서 1.8%로 줄고, 상위 5개 발행사 비중은 17.5%에서 24.3%로, HHI는 164에서 229로 올랐다."),
    ]
    st.markdown('<div class="finds">' + "".join(
        f'<div class="find"><div class="n">관찰 {i}</div><h4>{h}</h4><p>{b}</p></div>' for i, (h, b) in enumerate(finds, 1))
        + "</div>", unsafe_allow_html=True)
    st.markdown(
        '<div class="foot"><b>유동성 버킷</b> L1 현금·예금·RP·국고·통안 / L2 7일 이내 만기 / L3 8~30일 / L4 30일 초과 / LU 만기 미상 신용물<br>'
        "<b>충당비율</b> = 7일 안에 쓸 수 있는 자산 ÷ 현금 지급 필요액. 1배 이상이면 만기 전 매각 없이 대응할 수 있다.<br>"
        "자료: KRX ETF 일별 시세·구성종목, 한국은행 ECOS 금리. 운용사 내부 자료와 다를 수 있는 외부 추정이다.</div>",
        unsafe_allow_html=True)

# =====================================================================
elif page == "유동성 점검":
    phead("유동성 위험", "가정에 따라 환매 대응 판정이 어떻게 달라지나",
          "7일 누적 기준으로, 만기 전 매각 없이 현금·단기 만기 자산(L1+L2)과 만기 미상분 중 7일 내 만기분으로 환매를 감당할 수 있는지 봅니다.")
    with card():
        ctitle("가정 설정")
        a, b, c, d = st.columns(4)
        r = a.slider("환매율 (7일 누적)", 5, 30, 15, 1, format="%d%%") / 100
        p = b.slider("만기 미상분 중 7일 내 만기", 0, 100, 0, 5, format="%d%%") / 100
        cash = c.slider("현금 환매 비중", 25, 100, 100, 5, format="%d%%") / 100
        grp = d.selectbox("유형", ["전체", "머니마켓", "단기채"])

    T = (S if grp == "전체" else S[S["유형"] == grp]).copy()
    known = T["L1"] + T["L2"]
    keep = 1 - r * (1 - cash)  # 바스켓(현물) 지급분이 모든 자산을 같은 비율로 덜어 간다는 모형 가정
    need = r * cash
    T["cover"] = (known + p * T["LU"]) * keep / need
    lo, hi = known * keep / need, (known + T["LU"]) * keep / need
    T["판정"] = ["확인분만으로 충당" if l >= 1 else ("미상분 모두 넣어도 부족" if h < 1 else "가정에 따라 달라짐")
                for l, h in zip(lo, hi)]
    T["필요 최소 LU 만기 비중"] = ((need / keep - known) / T["LU"]).where(T["LU"] > 0).clip(lower=0)
    T.loc[T["판정"] != "가정에 따라 달라짐", "필요 최소 LU 만기 비중"] = float("nan")

    kpis([
        ("현재 가정에서 충당", f"{(T['cover'] >= 1).sum()} / {len(T)}종", "충당비율 1배 이상", BLUE),
        ("확인분만으로 충당", f"{(T['판정'] == '확인분만으로 충당').sum()}종", "만기 미상분 없이도 1배 이상", GOOD),
        ("가정에 따라 달라짐", f"{(T['판정'] == '가정에 따라 달라짐').sum()}종", "만기 자료 확인 우선 대상", WARN),
        ("미상분 모두 넣어도 부족", f"{(T['판정'] == '미상분 모두 넣어도 부족').sum()}종", "만기 전 매각 또는 조달 필요", CRIT),
    ])

    left, right = st.columns([1.55, 1])
    with left, card():
        T = T.sort_values("cover", ascending=True)
        sel = st.session_state.get("liq_sel") or T.sort_values("aum", ascending=False)["isu_nm"].iloc[0]
        ctitle("상품별 충당비율", "파란 막대가 선택한 상품 · 점선은 1.0배(충당 기준) · 3배 초과는 막대 끝에 실제 값")
        XMAX = 3.0
        fig = go.Figure(go.Bar(
            x=T["cover"].clip(upper=XMAX), y=T["isu_nm"], orientation="h",
            marker=dict(color=[BLUE if n == sel else GRAY for n in T["isu_nm"]], line=dict(width=0)),
            text=[f"{v:.1f}배 ▸" if v > XMAX else "" for v in T["cover"]], textposition="inside",
            insidetextanchor="end", textfont=dict(color=INK, size=11),
            customdata=pd.DataFrame({"a": known.loc[T.index], "lu": T["LU"], "j": T["판정"], "c": T["cover"]}).values,
            hovertemplate="<b>%{y}</b><br>충당비율 %{customdata[3]:.2f}배<br>L1+L2 %{customdata[0]:.1%} · 만기 미상 %{customdata[1]:.1%}"
                          "<br>%{customdata[2]}<extra></extra>",
        ))
        fig.add_vline(x=1, line=dict(color="#475467", width=1, dash="dot"))
        style(fig, h=max(380, 17 * len(T) + 40), x_title="충당비율 (배)")
        fig.update_layout(uniformtext=dict(minsize=10, mode="show"))
        fig.update_xaxes(showgrid=True, gridcolor=GRID, range=[0, XMAX * 1.02])
        fig.update_yaxes(tickfont=dict(size=11))
        chart(fig)
    with right:
        with card():
            ctitle("상품 상세")
            sel = st.selectbox("상품", T.sort_values("aum", ascending=False)["isu_nm"].tolist(), key="liq_sel",
                               label_visibility="collapsed")
            s = T[T["isu_nm"] == sel].iloc[0]
            ok = s["cover"] >= 1
            now = ("현재 가정에서 충당", GOOD, "#e7f7ea") if ok else ("현재 가정에서 부족", CRIT, "#fdecec")
            robust = {"확인분만으로 충당": "만기 미상 자산의 만기와 관계없이 충당됩니다.",
                      "가정에 따라 달라짐": "만기 미상 자산의 실제 만기에 따라 판정이 바뀔 수 있습니다.",
                      "미상분 모두 넣어도 부족": "만기 미상 자산이 모두 7일 안에 만기가 와도 부족합니다."}[s["판정"]]
            st.markdown(
                f'<div style="margin:6px 0 8px"><span class="pill" style="color:{now[1]};background:{now[2]}">{now[0]}</span></div>'
                f'<div style="font-size:40px;font-weight:800;color:{NAVY};letter-spacing:-.02em">{s["cover"]:.2f}<span style="font-size:18px">배</span></div>'
                f'<div class="cdesc">현재 가정에서의 충당비율</div>'
                f'<div class="note" style="margin:2px 0 4px"><b>{s["판정"]}</b> · {robust}</div>',
                unsafe_allow_html=True)
            g = go.Figure()
            for lab, v, col in (("L1 현금·국고", s["L1"], NAVY), ("L2 7일 내 만기", s["L2"], BLUE),
                                ("L3 8~30일", s["L3"], "#84b9f3"), ("L4 30일 초과", s["L4"], "#cce3fd"), ("LU 만기 미상", s["LU"], ORANGE)):
                g.add_bar(x=[v], y=[""], orientation="h", name=lab, marker=dict(color=col, line=dict(color="#fff", width=2)),
                          hovertemplate=f"{lab} %{{x:.1%}}<extra></extra>")
            style(g, h=130).update_layout(barmode="stack", showlegend=True, bargap=0.1,
                                          legend=dict(y=-0.08, yanchor="top", x=0, traceorder="normal", font=dict(size=11)),
                                          margin=dict(l=0, r=0, t=0, b=0))
            g.update_xaxes(range=[0, 1], showgrid=False, showticklabels=False, showline=False)
            g.update_yaxes(showline=False)
            chart(g)
            need_txt = (f"만기 전 매각 없이 감당하려면 만기 미상분 중 <b>{pct(s['필요 최소 LU 만기 비중'])} 이상</b>이 7일 안에 만기가 와야 합니다."
                        if pd.notna(s["필요 최소 LU 만기 비중"]) else "")
            st.markdown(f'<div class="callout">순자산 {eok(s["aum"])} · L1+L2 {pct(s["L1"] + s["L2"])} · 만기 미상 {pct(s["LU"])}<br>{need_txt}</div>',
                        unsafe_allow_html=True)
            st.markdown(
                f'<div class="note">참고(15% 환매·전액 현금·만기 미상 0% 고정): 첫날 일시 청구 T+1 지급 {s["cover_front15"]:.2f}배, '
                f'5일 분산 청구 {s["cover_even15"]:.2f}배. KODEX 머니마켓액티브 투자설명서의 지급 일정(청구 다음 영업일, T+1)을 모든 상품에 공통 적용했으며, 실제 지급 조건은 상품별로 다를 수 있습니다. Repo 조달은 반영하지 않았습니다.</div>',
                unsafe_allow_html=True)
    with st.expander("표로 보기"):
        out = T[["isu_nm", "유형", "aum", "L1", "L2", "LU", "cover", "판정", "필요 최소 LU 만기 비중"]].sort_values("aum", ascending=False)
        out = out.assign(aum=out["aum"].map(eok), **{c: out[c].map(pct) for c in ["L1", "L2", "LU", "필요 최소 LU 만기 비중"]},
                         cover=out["cover"].map(lambda v: f"{v:.2f}배"))
        st.dataframe(out.rename(columns={"isu_nm": "ETF", "aum": "순자산", "LU": "만기 미상", "cover": "충당비율"}),
                     hide_index=True, width="stretch")

# =====================================================================
elif page == "유출 구간 구성":
    phead("관측 · 2025.12 ~ 2026.01", "유출 구간에 잔존 포트폴리오는 어떻게 바뀌었나",
          "일별 구성종목으로 본 변화입니다. 편출은 관측일 뿐 매각 확정이 아닙니다(만기 상환·교체 매매·현물 환매도 같은 모습).")
    C = D["comp"].copy()
    C["bas_dd"] = pd.to_datetime(C["bas_dd"])
    C = C[C["bas_dd"] >= "2025-12-01"]  # 11/28은 일부 상품의 좌수 반영이 하루 늦어 제외
    order = C.groupby("isu_nm")["aum"].max().sort_values(ascending=False).index.tolist()
    sel = st.selectbox("상품", order)
    X = C[C["isu_nm"] == sel].sort_values("bas_dd")
    base, last = X.iloc[0], X.iloc[-1]
    X = X.assign(shr_idx=X["shrs"] / base["shrs"] - 1, known7=X["L1"] + X["L2"])
    lastk = last["L1"] + last["L2"]
    kpis([
        ("상장좌수 변화", pct(last["shrs"] / base["shrs"] - 1), f"12/01 → {last['bas_dd']:%m/%d}", None),
        ("7일 내 확인 만기 자산", pct(lastk), f"12/01 {pct(base['L1'] + base['L2'])}", None),
        ("상위 5개 발행사 비중", pct(last["top5_w"]), f"12/01 {pct(base['top5_w'])}", None),
        ("발행사 HHI", f"{last['hhi']:.0f}", f"12/01 {base['hhi']:.0f}", None),
    ])
    panels = [("상장좌수 변화 (12/01 대비)", "shr_idx", ".0%"), ("7일 내 확인 만기 자산 (L1+L2)", "known7", ".1%"),
              ("상위 5개 발행사 비중", "top5_w", ".1%"), ("발행사 HHI", "hhi", ",.0f")]
    cols = st.columns(2)
    for i, (title, col, fmt) in enumerate(panels):
        with cols[i % 2], card():
            ctitle(title)
            f = go.Figure(go.Scatter(x=X["bas_dd"], y=X[col], mode="lines", line=dict(color=BLUE, width=2),
                                     fill="tozeroy" if col != "shr_idx" else None, fillcolor="rgba(37,125,224,0.06)",
                                     hovertemplate="%{x|%m/%d} %{y:" + fmt + "}<extra></extra>"))
            style(f, h=230, y_fmt=fmt)
            f.update_xaxes(tickformat="%m/%d")
            chart(f)
    st.markdown('<div class="note">만기 미상 자산 비중이 크면 전체 유동성 완충분의 변화는 확정할 수 없고, 집중도 상승이 곧 신용위험 상승을 뜻하지도 않습니다.</div>',
                unsafe_allow_html=True)
    with st.expander("표로 보기"):
        st.dataframe(X[["bas_dd", "shrs", "aum", "L1", "L2", "LU", "top1_w", "top5_w", "hhi", "wam_eff_days", "n_hold"]]
                     .assign(bas_dd=X["bas_dd"].dt.date), hide_index=True, width="stretch")

# =====================================================================
elif page == "위기상황 테스트":
    phead("시장 · 신용 · 유동성 결합", "위기상황 테스트: 결합 시나리오",
          "금리 +100bp · 단기 신용스프레드 +150bp · 5영업일 15% 환매. 유동자산부터 지급하고, L3 이후 매각분에만 급매 할인 50bp를 적용했습니다.")
    mm = S[S["유형"] == "머니마켓"]
    kpis([
        ("결합 손실 중앙값 (전체)", pct(S["combined_15"].median(), 2), f"{len(S)}종", None),
        ("결합 손실 최대", pct(S["combined_15"].max(), 2), S.loc[S["combined_15"].idxmax(), "isu_nm"], None),
        ("만기 전 할인 매각 발생", f"{(S['sold_discounted_15'] > 0).sum()}종", "L1·L2로 부족해 L3 이후 매각", WARN),
        ("환매 후 1위 발행사 비중 상승", f"{(S['top1_after_15'] > S['top1_before']).sum()}종", "유동자산부터 지급한 결과", None),
    ])
    with card():
        ctitle("상품별 잔존 투자자 손실", "막대 = 금리·스프레드 평가손실, 검은 눈금 = 할인비용까지 더한 결합 손실")
        T = S.sort_values("combined_15")
        fig = go.Figure()
        for lab, col, color in (("금리 평가손실", "loss_rate100", BLUE), ("스프레드 평가손실", "loss_spr150", ORANGE)):
            fig.add_bar(y=T["isu_nm"], x=T[col], name=lab, orientation="h", marker=dict(color=color, line=dict(color="#ffffff", width=2)),
                        hovertemplate="%{y}<br>" + lab + " %{x:.2%}<extra></extra>")
        fig.add_scatter(y=T["isu_nm"], x=T["combined_15"], mode="markers", name="결합 손실",
                        marker=dict(color=INK, size=9, symbol="line-ns-open", line=dict(width=2)),
                        hovertemplate="%{y}<br>결합 손실 %{x:.2%}<extra></extra>")
        style(fig, h=17 * len(T) + 70, x_title="잔존 투자자 손실").update_layout(barmode="stack", legend_traceorder="normal")
        fig.update_xaxes(tickformat=".1%", showgrid=True, gridcolor=GRID)
        fig.update_yaxes(tickfont=dict(size=11))
        chart(fig)
    with st.expander("표로 보기"):
        o = S[["isu_nm", "유형", "loss_rate100", "loss_spr150", "sold_discounted_15", "sale_cost_15", "combined_15", "top1_before", "top1_after_15"]]
        o = o.sort_values("combined_15", ascending=False)
        st.dataframe(o.assign(**{c: o[c].map(lambda v: pct(v, 2)) for c in o.columns[2:]}).rename(columns={
            "isu_nm": "ETF", "loss_rate100": "금리 평가손실", "loss_spr150": "스프레드 평가손실", "sold_discounted_15": "만기 전 할인 매각",
            "sale_cost_15": "할인비용", "combined_15": "결합 손실", "top1_before": "1위 발행사(전)", "top1_after_15": "1위 발행사(후)"}),
            hide_index=True, width="stretch")

# =====================================================================
elif page == "노출·모의 한도":
    phead("위험 노출 · 한도 관리", "위험 노출 진단과 모의 한도",
          f"{ASOF.replace('-', '.')} 구성, 순자산은 2026.11.30 기준. 한도 수치는 분석용 예시이며 규정 수치가 아닙니다.")
    E = D["expo"].copy()
    cats = ["전체"] + E["sub_category"].dropna().value_counts().index.tolist()
    g = st.selectbox("유형", cats, index=cats.index("머니마켓") if "머니마켓" in cats else 0)
    if g != "전체":
        E = E[E["sub_category"] == g]
    E = E.sort_values("net_asset", ascending=False)
    with card():
        ctitle("위험 노출 진단", "신용물·발행사 집중·유동화 관련 비중(발행사명 기준 추정)·만기 확인 비중·스왑 거래상대방")
        st.dataframe(pd.DataFrame({
            "ETF": E["isu_nm"], "순자산": E["net_asset"].map(eok), "신용물": E["credit_w"].map(pct),
            "1위 발행사": E["issuer_top1"].map(pct), "상위 5개": E["issuer_top5"].map(pct), "HHI": (E["issuer_hhi"] * 1e4).round(0),
            "유동화 관련 추정": E["spc_w"].map(pct), "만기 확인 비중": E["mat_known_w"].map(pct),
            "스왑 최대 거래상대방": E["swap_top1"].map(pct),
        }), hide_index=True, width="stretch", height=320)
    with card():
        ctitle("모의 한도표", "경보선 도달 → 운용역 통보 · 한도 초과 → 위원회 보고")
        LD = D["limdef"]
        unit = LD["지표"].map({"wam_eff_days": "일", "cover_15_lu0": "배", "cover_obs_lu0": "배"}).fillna("")
        def fmtv(v, u):
            if pd.isna(v):
                return "—"
            return pct(v) if u == "" else (f"{v:.0f}{u}" if u == "일" else f"{v:.2f}{u}")
        st.dataframe(pd.DataFrame({
            "지표": LD["설명"], "경보선": [fmtv(v, u) for v, u in zip(LD["경보선"], unit)],
            "한도": [fmtv(v, u) for v, u in zip(LD["한도"], unit)],
            "머니마켓 중앙값": [fmtv(v, u) for v, u in zip(LD["머니마켓_p50"], unit)],
        }), hide_index=True, width="stretch")
    with card():
        L = D["limits"].sort_values("aum_억", ascending=False)
        if g != "전체":
            L = L[L["sub_category"] == g]
        ctitle("상품별 판정", "정상 · 주의 · 초과 / 만기 식별률 80% 미만은 데이터 경보")
        cell = lambda v, s, f: "—" if pd.isna(v) else f"{f(v)} ({s})"  # noqa: E731
        st.dataframe(pd.DataFrame({
            "ETF": L["isu_nm"],
            "1위 발행사": [cell(v, s, pct) for v, s in zip(L["issuer_top1"], L["issuer_top1_상태"])],
            "상위 5개": [cell(v, s, pct) for v, s in zip(L["issuer_top5"], L["issuer_top5_상태"])],
            "유동화 관련": [cell(v, s, pct) for v, s in zip(L["spc_w"], L["spc_w_상태"])],
            "잔존일수": [cell(v, s, lambda x: f"{x:.0f}일") for v, s in zip(L["wam_eff_days"], L["wam_eff_days_상태"])],
            "충당비율": [cell(v, s, lambda x: f"{x:.2f}배") for v, s in zip(L["cover_15_lu0"], L["cover_15_lu0_상태"])],
            "초과": L["초과수"], "주의": L["주의수"], "데이터 경보": L["데이터경보"].fillna(""),
        }), hide_index=True, width="stretch")

# =====================================================================
elif page == "2022 신용경색":
    phead("관측 · 2022.10 ~ 11", "2022년 단기 신용경색 재현",
          "한국은행 ECOS 금리로 계산한 스프레드와, 좌수 변화 × NAV로 추정한 단기채 ETF 순유출입입니다.")
    R = D["rates22"].copy()
    R["bas_dd"] = pd.to_datetime(R["bas_dd"])
    P = D["etf22"]
    P = P[P["sub_category"] == "단기채"].assign(amt=lambda x: x["flow_1004_1130"] / x["aum_0930"]).sort_values("amt", ascending=False)
    tot = P["flow_1004_1130"].sum() / P["aum_0930"].sum()
    kpis([
        ("CP91 − CD91 최대", f"{R['cp_cd_bp'].max():.0f}bp", f"평시 {R['cp_cd_bp'].iloc[:20].median():.0f}bp 안팎", CRIT),
        ("회사채 AA− 국고 3년 대비 최대", f"{R['aa_ktb3_bp'].max():.0f}bp", f"8월 초 {R['aa_ktb3_bp'].iloc[0]:.0f}bp", WARN),
        ("단기채 ETF 합산 순유출입", pct(tot), f"{len(P)}종 · 10/04~11/30 · 9월 말 순자산 대비", None),
        ("좌수 20% 이상 감소", f"{(P['shr_chg_0930_1130'] <= -0.2).sum()}종", "9/30 → 11/30", None),
    ])
    c1, c2 = st.columns(2)
    with c1, card():
        ctitle("단기 신용스프레드 (bp)")
        f1 = go.Figure()
        f1.add_scatter(x=R["bas_dd"], y=R["cp_cd_bp"], mode="lines", name="CP91 − CD91", line=dict(color=BLUE, width=2),
                       hovertemplate="%{x|%Y-%m-%d} %{y:.0f}bp<extra>CP91−CD91</extra>")
        f1.add_scatter(x=R["bas_dd"], y=R["aa_ktb3_bp"], mode="lines", name="회사채 AA− 국고 3년 대비", line=dict(color=ORANGE, width=2),
                       hovertemplate="%{x|%Y-%m-%d} %{y:.0f}bp<extra>AA−국고3년</extra>")
        style(f1, h=360)
        f1.update_xaxes(tickformat="%Y.%m")
        chart(f1)
    with c2, card():
        ctitle("단기채 ETF별 순유출입", "10/04~11/30, 9월 말 순자산 대비")
        f2 = go.Figure(go.Bar(y=P["isu_nm"], x=P["amt"], orientation="h", marker=dict(color=BLUE, line=dict(width=0)),
                              customdata=P["shr_chg_0930_1130"],
                              hovertemplate="%{y}<br>순유출입 %{x:.1%}<br>좌수 변화 %{customdata:.1%}<extra></extra>"))
        style(f2, h=360)
        f2.update_xaxes(tickformat=".0%", showgrid=True, gridcolor=GRID)
        f2.update_yaxes(tickfont=dict(size=11))
        chart(f2)
    with st.expander("표로 보기"):
        st.dataframe(R[["bas_dd", "cd91", "cp91", "cp_cd_bp", "aa_ktb3_bp"]].assign(bas_dd=R["bas_dd"].dt.date),
                     hide_index=True, width="stretch")

st.markdown(f'<div class="foot">공시 자료(KRX 구성종목·일별 시세, 한국은행 ECOS)로 재구성한 외부 추정이며 운용사 내부 자료와 다를 수 있습니다. '
            f'코드와 산출 과정: <a href="{REPO}" target="_blank">{REPO.replace("https://", "")}</a></div>', unsafe_allow_html=True)
