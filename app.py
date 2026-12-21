"""단기자금·채권형 ETF 위험 점검 — Streamlit 앱.

data/processed/의 분석 결과 CSV만 읽는다(DB 불필요).
실행: streamlit run app.py   (화면 지정: ?p=0~6)
"""
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st
import report_views as reports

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

/* 콜아웃 */
.callout { background:#eef5fe; border:1px solid #cfe1fb; border-radius:12px; padding:14px 16px; font-size:14px; color:#1d2939; line-height:1.65; }
.note { font-size:12.5px; color:#98a2b3; margin-top:8px; line-height:1.6; }
.pill { display:inline-block; padding:2px 10px; border-radius:999px; font-size:12px; font-weight:700; }
 .foot {border-top:1px solid #ced9e3;padding-top:15px;font-size:13px;color:#536579;line-height:1.65}
.stApp{background:#f5f7fa;color:#152b44}
.block-container{padding:16px 32px 40px;max-width:1216px}
.topbar,.brand,.phead,.kpis,.hero,.finds,.ctitle,.cdesc,.callout,.note,.foot{word-break:keep-all;overflow-wrap:anywhere;font-variant-numeric:tabular-nums}
.brand .logo{background:#123758;display:flex;gap:3px;align-items:end;padding:7px;border-radius:7px}
.logo i{width:3px;background:#64e3cf;height:7px}.logo i+i{height:12px}.logo i:last-child{height:16px;background:#fff}
.topbar{padding-bottom:14px}.topmeta,.note,.cdesc,.kpi .sub{color:#536579;font-size:13px}
.finds{margin:10px 0 16px}.finds :is(p,h4),.hero :is(p,h1),.phead :is(h2,p){word-break:keep-all!important;text-wrap:pretty}.st-key-risk_nav [role="radiogroup"]{display:flex;gap:8px;width:100%;border:0}
.st-key-risk_nav button[data-variant="segmented_control"]{flex:1;background:#e6edf5;border:0!important;border-radius:8px!important;padding:8px 3px;color:#27435c;box-shadow:none}
.st-key-risk_nav button[data-variant="segmented_control"]:hover{background:#d6e5f6}
.st-key-risk_nav button[data-variant="segmented_control"][aria-checked="true"]{background:#143e65;color:white}
.st-key-risk_nav button p{font-size:14px;font-weight:650;color:inherit}
.finds a,.actions a{text-decoration:none!important}
.hero{color:white;background:#102e4d;display:grid;grid-template-columns:1fr 1fr;gap:40px;border-radius:16px;padding:30px 34px;align-items:center}
.hero h1{color:white;font-size:clamp(23px,2.2vw,32px);line-height:1.34;letter-spacing:-.035em;padding:8px 0 10px;margin:0}
.hero p{color:#d3e4f7;font-size:14px;line-height:1.65;margin:0}
.hero .over{font-size:13px;color:#8ee4d3;font-weight:700;letter-spacing:.04em}
.actions a{display:inline-block;background:#b4f4e6;color:#082d3b;font-weight:700;font-size:14px;padding:9px 15px;border-radius:7px;margin-top:18px}
.actions a:hover{background:#fff}
.mix{background:#1b4062;border-radius:12px;padding:20px}
.actions{display:flex;gap:9px;flex-wrap:wrap}
.actions a+a{background:#254b6a;color:white;box-shadow:inset 0 0 0 1px #64879f}
.actions a:hover{color:#082d3b}
.summary-title{margin-top:8px;font-size:19px}
.result-head{display:flex;align-items:center;justify-content:space-between;gap:6px;flex-wrap:wrap}
.result-head strong{font-size:26px;color:#13599b;letter-spacing:-0.035em}
.finding{font-size:17px;color:#102f4f;font-weight:700;margin:8px 0 5px;line-height:1.42}
.mix strong{font-size:18px}.mix small{display:block;color:#d1e1f2;font-size:12px;margin-top:6px}
.bar{display:flex;height:16px;gap:3px;border-radius:4px;overflow:hidden;margin:18px 0 10px}
.keyline{display:grid;grid-template-columns:10px 1fr auto;align-items:center;gap:10px;font-size:14px;padding:4px 0;color:#f2f8ff}
.keyline i{height:9px;border-radius:2px}.keyline b{font-size:16px}
.kpis{grid-template-columns:repeat(4,minmax(0,1fr));gap:12px}
.kpi{min-width:0;box-shadow:none;padding:16px;border-radius:11px;border-color:#dce4ec}
.kpi .val{font-size:26px;color:#153554}.kpi .lab{font-size:14px;font-weight:600;color:#364d65}
.finds{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:14px}
.finds a{display:block;border:1px solid #dbe4ef;border-radius:12px;padding:18px 20px;background:white}
.finds a:hover{border-color:#2470bb;background:#fafdff}
.finds b{font-size:13px;color:#155ea6}.finds h4{color:#102f4f;font-size:18px;padding:6px 0;line-height:1.42}
.finds p{font-size:14px;line-height:1.65;color:#405672;margin:0}
.phead p{color:#475f77}.ctitle{font-size:16px}
[data-testid="stDataFrame"]{max-width:100%}
@media(max-width:900px){.hero{gap:16px;padding:20px}.kpis{grid-template-columns:repeat(2,minmax(0,1fr))}}
@media(max-width:760px){
.block-container{padding:12px 14px 32px}.topbar{align-items:flex-start;flex-direction:column;gap:7px}
.brand{font-size:16px}.topmeta{font-size:11.5px}.topmeta a{margin-left:5px}
.st-key-risk_nav [role="radiogroup"]{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:4px}
.st-key-risk_nav button[data-variant="segmented_control"]{width:100%;min-width:0;padding:8px 0}
.st-key-risk_nav button p{font-size:clamp(11px,3.3vw,13px)}
.hero,.finds{grid-template-columns:minmax(0,1fr)}
.actions{gap:4px}.actions a{font-size:12px;padding:10px 5px;margin-top:10px;flex:auto;text-align:center;white-space:nowrap}
.mix strong{font-size:15px}.finding{font-size:15px}.result-head strong{font-size:21px}
.result-head b{font-size:11px}.finds a{padding:15px}.hero{padding:18px}.mix{padding:13px}.keyline{font-size:12px}
.hero h1{font-size:clamp(18px,5.4vw,22px)}.hero p,.finds p{font-size:13px}.actions a{margin-top:12px}
.kpis{gap:8px}.kpi{padding:11px}.kpi .lab,.kpi .sub{font-size:12px}.kpi .val{font-size:21px}
.finds h4{font-size:16px}.phead h2{font-size:21px;line-height:1.38}.phead p{font-size:13px}
[data-testid="stColumn"]{min-width:0!important;width:100%!important;flex:1 1 100%!important}
[data-testid="stHorizontalBlock"]{flex-wrap:wrap!important}
}
"""


def _inject_css():
    import re as _re
    flat = _re.sub(r"/\*.*?\*/", "", CSS, flags=_re.S)
    flat = " ".join(flat.split())  # 빈 줄이 있으면 마크다운이 <style>을 끊으므로 한 줄로
    st.markdown('<style>' + flat + "</style>", unsafe_allow_html=True)


_inject_css()


# ---------- 데이터 ----------
@st.cache_data
def load(stamp):
    rd = lambda f: pd.read_csv(PROC / f, encoding="utf-8-sig")  # noqa: E731
    return {
        "stress": rd(f"stress_{ASOF}.csv"),
        "comp": rd("composition_2025.csv"),
        "rates22": rd("stress_2022_rates.csv"),
        "etf22": rd("stress_2022_etf.csv"),
    }


D = load(tuple(f.stat().st_mtime_ns for f in sorted(PROC.glob("*.csv"))))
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
    if any(getattr(t, "orientation", None) == "h" and len(t.y) > 1 for t in fig.data if t.y is not None):
        fig.update_yaxes(automargin=True, tickfont_size=10)
        fig.update_xaxes(nticks=5)
    st.plotly_chart(fig, width="stretch", config={"displayModeBar": False})


# ---------- 상단 바 · 내비게이션 ----------
st.markdown(
    f'<div class="topbar"><div class="brand"><div class="logo" aria-hidden="true"><i></i><i></i><i></i></div>단기자금·채권형 ETF 위험 점검</div>'
    f'<div class="topmeta">기준일 {ASOF.replace("-", ".")} · 공시 자료 기반 외부 추정<a href="{REPO}" target="_blank">GitHub ↗</a></div></div>',
    unsafe_allow_html=True,
)
from html import escape
from urllib.parse import urlencode
import daily_checks as monitor_ui

# Keep the old numeric links independent of the position in the menu.
PAGES = ["종합 현황","시장위험","신용위험","유동성위험","성과분석","위기상황 테스트","정기 보고"]
ROUTES = [('0',''),('2','var'),('7',''),('1',''),('6',''),('3',''),('4','report')]
def go_to(index,etf='',metric=''):
    p,mode=ROUTES[index]
    st.session_state.risk_nav=PAGES[index]
    if index==6:st.session_state.pop('check_short_view',None)
    if index==1:st.session_state.pop('check_bond_view',None)
    params={'p':p}
    if mode:params['mode']=mode
    if etf:params['etf']=etf
    if metric:params['metric']=metric
    st.query_params.from_dict(params)

def change_page():
    go_to(PAGES.index(st.session_state.risk_nav or PAGES[0]))

q=st.query_params.get('p','0')
mode=st.query_params.get('mode','')
# 예전 주소 호환: ?p=2(유출 경보)는 유동성위험으로, ?p=2&mode=var는 시장위험으로 연결
idx={'0':0,'1':3,'2':1 if mode=='var' else 3,'3':5,'4':1 if mode=='bond' else 6,'5':5,'6':4,'7':2}.get(q,0)
if st.session_state.get('risk_nav') not in PAGES:
    st.session_state.risk_nav=PAGES[idx]
page=st.segmented_control("화면",PAGES,key='risk_nav',on_change=change_page,
                          label_visibility='collapsed',width='stretch') or PAGES[0]

if page=="종합 현황":
    import overview
    overview.show(PROC,ASOF)
elif page == "유동성위험":
    lview=st.radio("유동성 보기",["환매 대응 여력","자금 유출 모니터링"],horizontal=True,index=1 if (mode=="flow" or q=="2") else 0,label_visibility="collapsed")
    if lview=="자금 유출 모니터링":
        def history_2025():
            st.caption("일별 구성종목으로 본 변화입니다. 편출은 관측일 뿐 매각 확정이 아닙니다(만기 상환·교체 매매·현물 환매도 같은 모습).")
            C = D["comp"].copy()
            C["bas_dd"] = pd.to_datetime(C["bas_dd"])
            C = C[C["bas_dd"] >= "2025-12-01"]  # 11/28은 일부 상품의 좌수 반영이 하루 늦어 제외
            C = reports.manager(C,"history_manager")
            order = C.groupby("isu_nm")["aum"].max().sort_values(ascending=False).index.tolist()
            sel = st.selectbox("상품", order,key="history_product_"+st.session_state.history_manager)
            X = C[C["isu_nm"] == sel].sort_values("bas_dd")
            cut = st.radio("비교 종료일", ["전체 기간", "2025.12.30", "2026.01.02"], horizontal=True, index=1 if st.query_params.get("end")=="dec" else 0, key="history_cut")
            if cut != "전체 기간":
                X = X[X.bas_dd <= pd.Timestamp(cut)]
            if X.empty:
                st.info("이 기간에 공시 자료가 없습니다. 전체 기간을 선택하세요.")
                return
            base, last = X.iloc[0], X.iloc[-1]
            st.caption(f"비교 기간 {base['bas_dd']:%Y.%m.%d} ~ {last['bas_dd']:%Y.%m.%d}")
            X = X.assign(shr_idx=X["shrs"] / base["shrs"] - 1, known7=X["L1"] + X["L2"])
            lastk = last["L1"] + last["L2"]
            kpis([
                ("상장좌수 변화", pct(last["shrs"] / base["shrs"] - 1), f"{base['bas_dd']:%m/%d} → {last['bas_dd']:%m/%d}", None),
                ("7일 내 가용자산 추정", pct(lastk), f"{base['bas_dd']:%m/%d} {pct(base['L1'] + base['L2'])}", None),
                ("상위 5개 발행사 비중", pct(last["top5_w"]), f"{base['bas_dd']:%m/%d} {pct(base['top5_w'])}", None),
            ])
            panels = [(f"상장좌수 변화 ({base.bas_dd:%m/%d} 대비)", "shr_idx", ".0%"), ("7일 내 가용자산 추정 (L1+L2)", "known7", ".1%"),
                      ("상위 5개 발행사 비중", "top5_w", ".1%")]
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
            st.markdown('<div class="note">순현금(현금 − 미지급금)이 양수면 전액 인정, 음수면 0으로 봅니다. 만기 미상 자산 비중이 크면 전체 유동성 완충분의 변화는 확정할 수 없고, 집중도 상승이 곧 신용위험 상승을 뜻하지도 않습니다.</div>',
                        unsafe_allow_html=True)
            if st.toggle("표로 보기", key="history_table"):
                st.dataframe(X[["bas_dd", "shrs", "aum", "L1", "L2", "LU", "top1_w", "top5_w", "hhi", "wam_eff_days", "n_hold"]]
                             .assign(bas_dd=X["bas_dd"].dt.date), hide_index=True, width="stretch")

        phead("유동성 위험", "자금 유출 모니터링 · 일별 유출 경보")
        monitor_ui.alerts(card,ctitle,kpis,style,chart)
        with st.expander("사례: 2025년 말 대량 유출 전후 포트폴리오 변화 (2025.12 ~ 2026.01)"):
            history_2025()
    else:
        phead("유동성 위험", "환매 가정별 자금 충당 여부",
              "7일 누적 기준으로, 만기 전 매각 없이 현금·단기 만기 자산(L1+L2)과 만기 미상분 중 7일 내 만기분으로 환매를 감당할 수 있는지 봅니다.")
        st.caption("순현금(현금 − 미지급금)이 양수면 전액 가용, 음수면 0으로 보고 별도 표시합니다. 15%는 평소 나쁜 주(약 8%)와 역대 최악 5일(중앙값 약 28%) 사이의 가정값입니다.")
        with card():
            ctitle("가정 설정 · 7일 누적")
            a, b, c, d = st.columns(4)
            r = a.slider("환매율 (7일 누적)", 5, 30, 15, 1, format="%d%%") / 100
            p = b.slider("만기 미상분 중 7일 내 만기", 0, 100, 0, 5, format="%d%%") / 100
            cash = c.slider("현금 환매 비중", 25, 100, 100, 5, format="%d%%") / 100
            grp = d.selectbox("유형", ["전체", "머니마켓", "단기채"])

        T = reports.manager(S if grp == "전체" else S[S["유형"] == grp],"liq_manager")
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

        bars=[(label,int(T["판정"].eq(label).sum()),col) for label,col in [('확인분만으로 충당','#147b73'),('가정에 따라 달라짐','#e8a32b'),('미상분 모두 넣어도 부족','#c95055')]]
        strips=''.join(f'<i style="flex:{n};background:{col}"></i>' for _,n,col in bars if n)
        st.markdown(f'<div class="bar" style="margin:0 0 6px" aria-hidden="true">{strips}</div>',unsafe_allow_html=True)
        st.caption("왼쪽부터 확인분으로 충당 · 만기 가정에 따라 달라짐 · 미상분을 모두 넣어도 부족 순입니다. 비중은 선택한 상품 수 기준입니다.")
        right, left = st.columns([1, 1.55])
        with left, card():
            T = T.sort_values("cover", ascending=True)
            target = st.query_params.get("etf","")
            initial = T.loc[T.etf_cd.astype(str).eq(target),"isu_nm"]
            liq_names = T.sort_values("aum",ascending=False).isu_nm.tolist()
            liq_index = liq_names.index(initial.iloc[0]) if len(initial) else 0
            liq_key = f"liq_sel_{target}_{grp}_{st.session_state.liq_manager}"
            sel = st.session_state.get(liq_key) or liq_names[liq_index]
            if sel not in T["isu_nm"].values:
                sel = T.sort_values("aum", ascending=False)["isu_nm"].iloc[0]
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
                sel = st.selectbox("상품", T.sort_values("aum", ascending=False)["isu_nm"].tolist(), key=liq_key,index=liq_index,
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
                g.update_xaxes(range=[0, 1+s["liab_w"]], showgrid=False, showticklabels=False, showline=False)
                g.update_yaxes(showline=False)
                chart(g)
                need_txt = (f"만기 전 매각 없이 감당하려면 만기 미상분 중 <b>{pct(s['필요 최소 LU 만기 비중'])} 이상</b>이 7일 안에 만기가 와야 합니다."
                            if pd.notna(s["필요 최소 LU 만기 비중"]) else "")
                worst = (f'이 상품의 역대 최악 5거래일 유출은 <b>{pct(s["obs_worst5d"])}</b>입니다. 7일 확보분(L1+L2) {pct(s["L1"] + s["L2"])}'
                         + ('로 충당됩니다.' if s["L1"] + s["L2"] >= s["obs_worst5d"] else '로는 부족합니다.')) if pd.notna(s["obs_worst5d"]) else ''
                st.markdown(f'<div class="callout">순자산 {eok(s["aum"])} · L1+L2 {pct(s["L1"] + s["L2"])} · 만기 미상 {pct(s["LU"])}<br>{need_txt}<br>{worst}</div>',
                            unsafe_allow_html=True)
                st.markdown(
                    f'<div class="note">참고(15% 환매·전액 현금·미상분의 7일 내 만기 0% 고정): 첫날 일시 청구 시 내일(T+1) 쓸 수 있는 자산은 순자산의 {pct(s["avail_front"])}(필요 15%), '
                    f'5일 분산 청구 시 지급일별 최저 충당 {s["cover_even15"]:.2f}배. KODEX 머니마켓액티브 투자설명서의 지급 일정(청구 다음 영업일, T+1)을 모든 상품에 공통 적용했으며, 실제 지급 조건은 상품별로 다를 수 있습니다. Repo 조달은 반영하지 않았습니다.</div>',
                    unsafe_allow_html=True)
                st.caption("아래 비교는 7일·15% 전액 현금 환매, 만기 미상분 제외 기준으로 고정됩니다.")
                if s.cash_w>0:
                    st.write(f"순현금 {s.cash_w:.1%} · 인정 비율별 충당비율")
                    st.write(f"0% → {s.cover_15_cashrec0:.2f}배　 50% → {s.cover_15_cashrec50:.2f}배　 100% → {s.cover_15_cashrec100:.2f}배")
                elif s.liab_w>0:
                    st.write(f"순현금 {s.cash_w:.1%}(미지급금이 현금보다 많음) · 이를 7일 확보분에서 빼면 {s.cover_15_liabded:.2f}배")
                if pd.notna(s.cash_check) and abs(s.cash_check)>0.01:
                    st.warning(f"구성금액과 설정현금액 차이 {s.cash_check:.2%} · 원자료 확인 필요")
        gap = S[(S.cover_15_lu0 >= 1) & (S.cover_front15 < 1)].sort_values("cover_front15")
        if len(gap):
            with st.expander("고정 사례 · 15% 전액 현금 환매 시 지급일 비교"):
                ctitle(f"사례: 7일 기준으로는 충당되지만 다음 영업일(T+1) 지급은 부족한 상품 · {len(S[S.cover_15_lu0 >= 1])}종 중 {len(gap)}종",
                       "15% 전액 현금 환매, 만기 미상분 제외 기준으로 고정한 결과입니다. 총량 기준(7일)과 지급일 기준(T+1)을 나란히 봅니다.")
                st.dataframe(pd.DataFrame({"ETF": gap["isu_nm"], "내일 쓸 수 있는 자산": gap["avail_front"].map(pct),
                                           "7일 안 확보": (gap["L1"] + gap["L2"]).map(pct), "가정 환매": "15%",
                                           "역대 최악 5일 유출": gap["obs_worst5d"].map(lambda v: pct(v) if pd.notna(v) else "—"),
                                           "확인 사항": "지급일별 가용자금과 만기 일정"}), hide_index=True, width="stretch")
                st.caption("T+1은 KODEX 머니마켓액티브의 지급 일정(청구 다음 영업일)을 모든 상품에 공통 적용한 가정이며, 실제 지급 조건은 상품별로 다를 수 있습니다. Repo 조달은 반영하지 않았습니다.")
        with st.expander("표로 보기"):
            out = T[["isu_nm", "유형", "aum", "L1", "L2", "LU", "cover", "판정", "필요 최소 LU 만기 비중"]].sort_values("aum", ascending=False)
            out = out.assign(aum=out["aum"].map(eok), **{c: out[c].map(pct) for c in ["L1", "L2", "LU", "필요 최소 LU 만기 비중"]},
                             cover=out["cover"].map(lambda v: f"{v:.2f}배"))
            st.dataframe(out.rename(columns={"isu_nm": "ETF", "aum": "순자산", "LU": "만기 미상", "cover": "충당비율"}),
                         hide_index=True, width="stretch")

# =====================================================================
elif page == "시장위험":
    import var_view
    phead("시장위험","1일 99% 역사적 VaR · CVaR · DV01","직전 자료로 추정한 손실 기준과 실제 NAV 수익률을 비교합니다.")
    src=(mode,st.query_params.get('etf',''))
    if st.session_state.get('_bond_src')!=src or 'check_bond_view' not in st.session_state:   # 주소가 바뀌면(링크 이동) 주소의 mode를 따름
        st.session_state['_bond_src']=src
        st.session_state['check_bond_view']=mode=='bond'
    if st.session_state['check_bond_view']:
        import bond_view
        bond_view.show(card,ctitle,kpis,go_to)
    else:
        var_view.show(PROC,card,ctitle,kpis,style,chart)
    st.toggle('채권형 모의 한도 점검표 보기',key='check_bond_view',help='자체 설정한 예시 기준으로 채권형 상품을 점검한 표입니다. 실제 규정과 다릅니다.')
elif page == "신용위험":
    import credit_view
    phead("신용위험","발행사와 스왑 거래상대방 집중도")
    credit_view.show(PROC,ASOF,kpis)

    # =====================================================================
elif page == "성과분석":
    import perf_view
    perf_view.show(PROC,card,ctitle,kpis,style,chart)

elif page == "위기상황 테스트":
    view=st.radio("시나리오",["결합 충격","2022 신용경색"],horizontal=True,index=int(q=="5"),label_visibility="collapsed")
    if view=="결합 충격":
        phead("시장 · 신용 · 유동성 결합", "위기상황 테스트: 결합 시나리오",
              "순현금(현금 − 미지급금)이 양수면 전액 인정, 음수면 0. 금리 +100bp · 단기 신용스프레드 +150bp · 5영업일 15% 환매. 유동자산부터 지급하고, L3 이후 매각분에만 급매 할인 50bp를 적용했습니다.")
        S = reports.manager(S,"stress_manager")
        kpis([
            ("결합 손실 중앙값", pct(S["combined_15"].median(), 2), f"{len(S)}종", None),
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
            style(fig, h=17 * len(T) + 100, x_title="잔존 투자자 손실").update_layout(
                barmode="stack", legend_traceorder="normal",
                margin=dict(t=36), legend=dict(y=1.0, yanchor="bottom"))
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
    else:
        phead("관측 · 2022.10 ~ 11", "2022년 단기 신용경색 재현",
              "한국은행 ECOS 금리로 계산한 스프레드와, 좌수 변화 × NAV로 추정한 단기채 ETF 순유출입입니다.")
        R = D["rates22"].copy()
        R["bas_dd"] = pd.to_datetime(R["bas_dd"])
        R=R[R.bas_dd.between('2022-09-30','2022-11-30')].sort_values('bas_dd')
        P = D["etf22"]
        P = P[P["sub_category"] == "단기채"].assign(amt=lambda x: x["flow_1004_1130"] / x["aum_0930"]).sort_values("amt", ascending=False)
        tot = P["flow_1004_1130"].sum() / P["aum_0930"].sum()
        kpis([
            ('CP91 − CD91',f"{R.cp_cd_bp.iloc[0]:.0f} → {R.cp_cd_bp.iloc[-1]:.0f}bp",f"기간 최대 {R.cp_cd_bp.max():.0f}bp",None),
            ('회사채 AA− − 국고 3년',f"{R.aa_ktb3_bp.iloc[0]:.0f} → {R.aa_ktb3_bp.iloc[-1]:.0f}bp",f"기간 최대 {R.aa_ktb3_bp.max():.0f}bp",None),
            ("단기채 ETF 합산 순유출입", pct(tot), f"{len(P)}종 · 10/04~11/30 · 9월 말 순자산 대비", None),
            ("좌수 20% 이상 감소", f"{(P['shr_chg_0930_1130'] <= -0.2).sum()}종", "9/30 → 11/30", None),
        ])
        c1, c2 = st.columns(2)
        with c1, card():
            ctitle("신용스프레드 (bp)", "2022.09.30 → 2022.11.30")
            f1 = go.Figure()
            f1.add_scatter(x=R["bas_dd"], y=R["cp_cd_bp"], mode="lines", name="CP91 − CD91", line=dict(color=BLUE, width=2),
                           hovertemplate="%{x|%Y-%m-%d} %{y:.0f}bp<extra>CP91−CD91</extra>")
            f1.add_scatter(x=R["bas_dd"], y=R["aa_ktb3_bp"], mode="lines", name="회사채 AA− 국고 3년 대비", line=dict(color=ORANGE, width=2),
                           hovertemplate="%{x|%Y-%m-%d} %{y:.0f}bp<extra>AA−국고3년</extra>")
            style(f1, h=390)
            f1.update_layout(legend=dict(y=-0.19, yanchor="top"))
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

elif page == "정기 보고":
    phead("정기 보고","ETF 위험 점검과 보고자료")
    src=(mode,st.query_params.get('etf',''))
    if st.session_state.get('_short_src')!=src or 'check_short_view' not in st.session_state:   # 주소가 바뀌면(링크 이동) 주소의 mode를 따름
        st.session_state['_short_src']=src
        st.session_state['check_short_view']=mode=='monitor'
    if st.session_state['check_short_view']:
        monitor_ui.review(card,ctitle,kpis,go_to)
    else:
        import risk_report
        risk_report.show(PROC,ASOF,card,ctitle)
    st.toggle('단기자금 모의 한도 점검표 보기',key='check_short_view',help='자체 설정한 예시 기준으로 단기자금 상품을 점검한 표입니다. 실제 규정과 다릅니다.')
with st.expander("점검 대상과 계산 기준" if page=="종합 현황" else "계산 기준과 용어"):
    if page=="종합 현황" and st.query_params.get('etf',''):
        st.write('선택한 상품의 시장·신용·유동성·성과 지표를 한 화면에 모았습니다. 카드를 누르면 해당 위험 화면에서 같은 상품을 엽니다.')
        st.write('유동성은 순자산 15% 환매를 전액 현금으로 지급한다는 가정이며, 이 상품의 역대 최악 5거래일 유출과 7일 확보분을 함께 비교합니다. 단기자금 실물형 상품만 산출합니다.')
        st.write('직전 점검과 비교는 2026.11.30 기준값과 비교한 것입니다. 모의 한도 판정은 점검표에서 볼 수 있습니다.')
    elif page=="종합 현황":
        st.write('상단 카드 4개와 아래 패널 4개는 같은 위험 유형끼리 짝입니다(같은 색·라벨). 카드는 선택 범위의 집계, 패널은 그 지표로 본 상위 5종이며 모의 한도 초과 여부는 쓰지 않습니다. 공시 자료 이상(만기 식별률 80% 미만, 구성종목 합계와 설정금액 차이 1% 초과)이 새로 생긴 상품은 위험 신호가 아니므로 패널 아래에 따로 적습니다.')
        st.write('선택 범위 안에서 지표별로 비교 가능한 상품만 집계합니다. 각 카드의 분모가 다른 이유입니다. 그래프의 상품명을 누르면 개별 ETF를 조회할 수 있습니다.')
        st.write('시장위험은 최근 검증 관측이 250개인 상품, 집중도는 두 기준일 모두 신용물 상위 5개 발행사 비중이 산출된 단기자금 상품, 성과는 총수익지수 비교 가능 상품이 대상입니다.')
        st.write('유동성 카드는 7일 안에는 순자산 15% 이상을 확보하지만 내일(다음 영업일) 쓸 수 있는 자산은 15%에 못 미치는 상품 수입니다. 실제 현금 내역과 환매 조건에 따라 결과가 달라집니다.')
        st.write('카드 링크는 해당 상세 화면으로 연결합니다. 전체 조회의 운용사·유형 필터는 종합 현황에 한해 적용됩니다.')
    st.markdown("""
**공통**
- **모의 기준(한도)** 공시 자료에 맞춰 자체 설정한 위험관리 기준이며 실제 운용 규정과 다릅니다. 실제 규정 위반 여부는 판단하지 않습니다.
- **경보·초과**는 관측된 변화에 대한 확인 신호이며, 발생 빈도만으로 예측력이나 적정 기준을 판단하지 않습니다.
- **관측 구간** 일별 시세 2020.01~2026.12.17, 구성 기준 2026.12.17. 직전 비교 기준일은 2026.11.30입니다.

**유동성·위기상황**
- **충당비율**은 기한 내 쓸 수 있는 자산(순자산 대비)을 가정 환매 15%로 나눈 값입니다. 예: 내일 쓸 수 있는 자산이 4.4%면 4.4÷15 = 0.30배. 1배 미만은 모형상 추가 재원이 필요하다는 뜻입니다.
- **가정 환매 15%**는 규정이 아닌 가정값입니다. 단기자금 상품의 5거래일 상장좌수 감소율 기준으로 평소 나쁜 주(하위 5%, 중앙값 약 8%)보다 크고 역대 최악 5일(중앙값 약 28%)보다 작습니다. 상품별 역대 최악 5일 유출도 함께 표시합니다.
- **L1** 현금·예금·RP·국고·통안 / **L2** 7일 이내 만기 / **L3** 8~30일 / **L4** 30일 초과 / **LU** 만기 미상 신용물·특수채
- **순현금(원화현금)** 공시상 순자산에서 증권 평가액을 뺀 값입니다. 매수 결제 대기·환매 대금·보수 등 미지급금이 현금보다 많으면 음수가 됩니다(은행 잔고가 마이너스라는 뜻은 아님). 양수는 전액 가용, 음수는 0으로 봅니다.
- **현물 환매**는 바스켓 지급분만큼 모든 자산이 비례해 감소한다고 가정했습니다. 실제 지급 방식은 상품과 청구 조건에 따라 다릅니다.
- **1bp**는 0.01%p입니다. 시나리오 손실은 실제 발생한 손실이나 미래 손실 예상치가 아닙니다.

**시장위험(VaR·DV01)**
- **VaR 구간**은 바젤 신호등 기준(250일 중 초과 0–4회 녹색, 5–9회 황색, 10회 이상 적색)을 빌린 모의 기준입니다. 최근 검증일이 250일 미만인 상품은 구간을 매기지 않습니다. '5회 이상' 열의 분모는 최근 250일 검증일이 다 찬 상품입니다.
- **VaR 초과 횟수**는 상품의 문제가 아니라 VaR 모형이 위험을 낮게 잡는지 점검하는 신호입니다. 전 기간 초과율은 상품×일 관측을 합산한 값이며, 관측이 서로 독립적이지 않아 Kupiec 등 정식 검정은 하지 않았습니다.
- **분배락 처리(VaR)** 분배금 원자료가 없어, 그날 이전 250일 자료로 추정한 금리 모형으로 설명되지 않는 급락일(잔차 −5σ 미만, 수익률 −0.1% 미만)을 분배락으로 보고 검증에서 뺐습니다. 미래 자료는 쓰지 않으며, 실제 급락이 빠질 수 있어 분배락 포함 시 결과를 함께 적었습니다.
- **듀레이션**은 NAV(채권형 점검표는 ETF 총수익률과 기초지수 수익률 각각)를 국고 3·5·10년 평균 금리 변화에 회귀해 구한 실증값이라, 보유종목으로 계산한 듀레이션과 다를 수 있습니다. 단기자금형은 설명력이 낮아 참고값으로만 보며, 금리연동형은 금리가 오르면 수익도 오르는 구조라 0 근처입니다. 신용스프레드 민감도는 금리와 함께 움직여 회귀로 안정적으로 분리되지 않아 따로 표시하지 않았습니다.

**성과분석**
- **초과수익률**은 보수 차감 후 값이라 0보다 약간 낮은 것이 보통입니다. 머니마켓형이 지수보다 높은 경우는 지수 산출 방식을 확인해야 합니다. **추적오차**는 주간 수익률 차이의 표준편차를 연율화한 값입니다.
- **분배락 처리(성과)** KRX가 공시하는 기초지수 종가와 NAV를 비교했습니다. 총수익지수 추종 상품은 NAV가 지수보다 0.1% 넘게, 그리고 평소 추적 차이(직전 120일)의 6배 넘게 떨어진 날을 분배락일로 보고 그날 수익률을 지수 수익률로 바꿨습니다. 금리 모형 방식과 두 방법 모두 추정이며 실제 분배금 공시와 대조한 것은 아닙니다.
- **요인분해** 캐리는 회귀 절편 기반 추정치라 실제 이자수익과 같지 않고, 잔차를 종목선택 효과로 해석하지 않습니다. 분배락일은 따로 뺐습니다.
""")
st.markdown(f'<div class="foot">공시 자료(KRX 구성종목·일별 시세, 한국은행 ECOS)로 재구성한 외부 추정이며 운용사 내부 자료와 다를 수 있습니다. '
            f'코드와 산출 과정: <a href="{REPO}" target="_blank">{REPO.replace("https://", "")}</a></div>', unsafe_allow_html=True)
