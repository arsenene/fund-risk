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
        "expo": rd(f"exposure_{ASOF}.csv"),
        "limits": rd(f"limits_{ASOF}.csv"),
        "limdef": rd("limits_definition.csv"),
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
PAGES = ["종합 현황","정기 점검","일별 모니터링","성과분석","유동성 점검","위기상황 테스트","정기 보고"]
ROUTES = [('0',''),('4','monitor'),('2','monitor'),('6',''),('1',''),('3',''),('4','report')]
def go_to(index,etf='',metric=''):
    p,mode=ROUTES[index]
    st.session_state.risk_nav=PAGES[index]
    params={'p':p}
    if mode:params['mode']=mode
    if etf:params['etf']=etf
    if metric:params['metric']=metric
    st.query_params.from_dict(params)

def change_page():
    go_to(PAGES.index(st.session_state.risk_nav or PAGES[0]))

q=st.query_params.get('p','0')
mode=st.query_params.get('mode','')
idx={'0':0,'1':4,'2':2,'3':5,'4':6 if mode=='report' else 1,'5':5,'6':3}.get(q,0)
if st.session_state.get('risk_nav') not in PAGES:
    st.session_state.risk_nav=PAGES[idx]
page=st.segmented_control("화면",PAGES,key='risk_nav',on_change=change_page,
                          label_visibility='collapsed',width='stretch') or PAGES[0]

if page=="종합 현황":
    checks=monitor_ui.data(['check_snapshot'])[0]
    checks=checks[checks['asof']==checks['asof'].max()]
    new=checks[checks.change.eq('신규 초과')]
    issues=checks[checks.change.eq('신규 이상')]
    resolved=checks[checks.change.eq('해소')]
    both=new[new.data_check.notna()]
    bond=monitor_ui.data(['bond_check'])[0]
    bond_new=bond[bond.change.eq('신규 초과')]
    bond_over=bond[bond.status.eq('초과') & bond.metric.ne('var_exc_250')]
    st.markdown("""<style>
    .desk{background:#102f50;color:white;padding:22px 26px;border-radius:14px;margin:4px 0 18px;word-break:keep-all}
    .desk small{font-size:13px;color:#9eeada;font-weight:650}
    .desk h1{color:white;font-size:28px;letter-spacing:-.035em;padding:7px 0 5px}
    .desk p{color:#dce8f4;margin:0;font-size:15px}
    .queue{margin:10px 0;display:grid;gap:5px}
    .queue a{display:grid;grid-template-columns:105px 1.1fr 1.1fr .82fr 18px;align-items:center;gap:10px;padding:13px 10px;background:#f5f8fc;border-radius:8px;text-decoration:none!important;color:#153553!important;font-size:14px}
    .queue a:hover,.jobs a:hover{background:#eaf4ff;box-shadow:inset 0 0 0 1px #bdd7ec}
    .queue span{font-weight:700;color:#aa3632;font-size:13px}
    .queue .check{color:#175f9d}
    .queue small{display:block;color:#5b7088;font-size:12px;margin-top:3px}
    .queue em{font-style:normal;font-variant-numeric:tabular-nums;font-weight:650}
    .flow{display:grid;grid-template-columns:repeat(5,1fr);gap:6px;margin-top:16px}
    .flow div{background:rgba(255,255,255,.08);border-radius:8px;padding:9px 11px;font-size:12.5px;color:#b9cde0;line-height:1.45}
    .flow b{display:block;color:white;font-size:14px;margin-bottom:2px}
    .finds{display:grid;grid-template-columns:repeat(3,1fr);gap:10px;margin:6px 0 18px}
    .finds a{display:block;background:white;border:1px solid #dae5ee;border-radius:12px;padding:16px 18px;text-decoration:none!important;color:#456079!important;font-size:13.5px;word-break:keep-all;line-height:1.5}
    .finds a:hover{background:#f5faff;box-shadow:inset 0 0 0 1px #bdd7ec}
    .finds .tag{font-size:12.5px;font-weight:700;color:#175f9d}
    .finds .num{font-size:30px;font-weight:750;color:#102f50;letter-spacing:-.03em;font-variant-numeric:tabular-nums;margin:4px 0 2px}
    .finds .lab{color:#153553;font-weight:650;font-size:14px;margin-bottom:6px}
    .finds .so{display:block;margin-top:8px;padding-top:8px;border-top:1px solid #e8eef4;color:#2b4a66}
    .finds .go{display:block;margin-top:8px;color:#175f9d;font-weight:650}
    .jobs{display:grid;grid-template-columns:repeat(4,1fr);gap:10px;margin:8px 0}
    .jobs a{background:white;border:1px solid #dae5ee;border-radius:11px;padding:16px;word-break:keep-all;color:#456079!important;text-decoration:none!important;font-size:14px}
    .jobs b{display:block;color:#164b75;font-size:16px;margin-bottom:6px}
    @media(max-width:800px){.desk{padding:16px}.desk h1{font-size:22px}.desk p{font-size:13px}
    .flow{grid-template-columns:1fr;gap:4px}.flow div{display:flex;gap:8px;align-items:baseline;padding:6px 10px}.flow b{font-size:13px;margin:0;white-space:nowrap}
    .finds{grid-template-columns:1fr}.finds .num{font-size:26px}
    .queue a{grid-template-columns:1fr auto;gap:5px;font-size:13px}.queue b{grid-column:1/-1;grid-row:1}
    .queue span{grid-column:1}.queue em{grid-column:2;grid-row:2}.queue i{display:none}
    .queue div{grid-column:1/-1}.jobs{grid-template-columns:repeat(2,1fr)}.jobs a{font-size:13px;padding:12px}.jobs b{font-size:14px}}
    </style>""",unsafe_allow_html=True)
    asof=checks['asof'].max().replace('-','.')
    steps=[('데이터 수집','KRX 시세·구성종목, ECOS 금리'),('위험 측정','VaR·DV01·집중도·유동성'),('이상 징후 선별','모의 한도·유출 경보'),
           ('원인 분석','발행사·종목·성과요인'),('정기 보고','점검 의견·Excel')]
    flow=''.join(f'<div><b>{i+1}. {a}</b>{b}</div>' for i,(a,b) in enumerate(steps))
    st.markdown(f"""<div class="desk"><small>기준일 {asof}　·　공시자료 기반 모의 점검</small>
    <h1>ETF 위험 점검·보고</h1><p>국내 단기자금·채권형 ETF의 시장·신용·유동성 위험과 운용 성과를 분석하고, 이상 징후 선별부터 원인 확인과 보고자료 작성까지 지원합니다.</p>
    <div class="flow">{flow}</div></div>""",unsafe_allow_html=True)
    # 주요 분석 결과: 모두 결과 CSV에서 계산
    V=pd.read_csv(PROC/"var_summary.csv")
    vb=V[V.category.eq('채권')]
    vk,vn=int(vb.exc_all.sum()),int(vb.test_days.sum())
    finds=[]
    finds.append(('시장위험','?p=2&mode=var',f'{vk/vn:.2%}','채권형 ETF 1일 99% VaR 초과율',
                  f'기대 초과율 1%보다 높았다(검증 {vn:,}개 관측 중 {vk:,}건, 분배락 추정일 제외).',
                  '최근 1년 자료만 쓰는 VaR는 급변기 손실을 낮게 잡는다. 위기상황 테스트로 보완한다.','시장위험 화면'))
    bd=bond[bond.metric.isin(['dur_gap','excess_250']) & bond.status.eq('초과')]
    both_b=bd.groupby('isu_nm').metric.nunique()
    if (both_b==2).any():
        nm=both_b[both_b==2].index[0]; r=bond[bond.isu_nm==nm].set_index('metric')
        finds.append(('성과·금리위험','?p=4&mode=bond',monitor_ui.fmt(r.at['dur_gap','value'],'years',True),f'{escape(nm)}의 기초지수 대비 듀레이션 차이',
                      f'금리가 오른 최근 250일 성과는 기초지수보다 {r.at["excess_250","value"]*100:+.2f}%p였다.'.replace('-','−'),
                      '추가 금리 위험이 의도한 운용 범위인지, 부진에 얼마나 기여했는지 확인한다.','채권형 점검표'))
    ok7=S[S.cover_15_lu0>=1]; gap1=ok7[ok7.cover_front15<1]
    finds.append(('유동성위험','?p=1',f'{len(ok7)}종 중 {len(gap1)}종','7일 기준으로는 충당되지만 다음 영업일(T+1) 지급이 부족',
                  f'실물 단기자금 {len(S)}종, 15% 환매를 전액 현금으로 지급한다고 가정했다.',
                  '유동자산 총량과 지급일별 가용자금을 함께 확인해야 한다.','유동성 점검'))
    ctitle('주요 분석 결과','공시자료와 모형 가정으로 추정한 결과입니다. 카드를 누르면 근거 화면으로 이동합니다.')
    st.markdown('<div class="finds">'+''.join(
        f'<a target="_self" href="{escape(u)}"><span class="tag">{t}</span><div class="num">{n}</div><div class="lab">{l}</div>{f}<span class="so">→ {so}</span><span class="go">{g} ›</span></a>'
        for t,u,n,l,f,so,g in finds)+'</div>',unsafe_allow_html=True)
    ctitle('정기 위험 점검',f'단기자금 {checks.etf_cd.nunique()}종·채권형 {bond.etf_cd.nunique()}종의 위험지표를 직전 기준일({checks.prev_asof.max().replace("-",".")})과 비교했습니다. 모의 한도는 공시자료로 정한 예시 기준이며 실제 운용 규정이 아닙니다.')
    kpis([('점검 대상',f'{checks.etf_cd.nunique()+bond.etf_cd.nunique()}종',f'단기자금 {checks.etf_cd.nunique()}종 · 채권형 {bond.etf_cd.nunique()}종',BLUE),
          ('신규 모의 한도 초과',f'{len(new)+len(bond_new)}건',f'직전엔 한도 안 · 단기자금 {len(new)}건 · 채권형 {len(bond_new)}건',CRIT),
          ('초과 악화',f'{checks.change.eq("초과 악화").sum()}건','이미 초과였는데 더 나빠짐 · 단기자금',WARN),
          ('신규 데이터 이상',f'{len(issues)}건','원자료 확인 후 재판정 · 단기자금','#365477')])
    with card():
        ctitle('우선 확인이 필요한 항목','무엇이 바뀌었고 다음에 무엇을 확인할지 함께 적었습니다. 항목을 누르면 원인 발행사와 편입 내역으로 이동합니다.')
        queue=[]
        for metric in ('issuer_top5','cover_front15','cash_check'):
            pool=pd.concat([new,issues])
            match=pool[pool.metric==metric].sort_values('value',ascending=metric!='issuer_top5')
            if metric=='cover_front15':
                # Prefer cases where the seven-day cash test masks a payment-day gap.
                eligible=S.loc[S.cover_15_lu0>=1,'etf_cd']
                day_gap=match[match.etf_cd.isin(eligible)]
                if len(day_gap):match=day_gap
            if not len(match):continue
            row=match.iloc[0]
            label={'issuer_top5':'특정 발행사에 돈이 몰렸다(상위 5개 비중)','cover_front15':'다음 날 환매대금이 부족할 수 있다','cash_check':'구성금액이 맞지 않는다(자료 오류 가능)'}[metric]
            action={'issuer_top5':'다음 조치: 신규 편입 사유와 발행사별 신용한도 확인','cover_front15':'다음 조치: 지급일별 가용자금과 만기 일정 확인','cash_check':'다음 조치: 원자료 확인 후 재판정'}[metric]
            flag=metric=='cash_check'
            url=escape('?'+urlencode(dict(p=4,mode='monitor',etf=row.etf_cd,metric=metric)))
            queue.append(f'<a href="{url}" target="_self"><span class="{"check" if flag else ""}">{"자료 확인" if flag else "신규 초과"}</span><b>{escape(row.isu_nm)}</b><div>{label}<small>{action}</small></div><em>{monitor_ui.fmt(row.prev_value,row.unit)} → {monitor_ui.fmt(row.value,row.unit)}</em><i>›</i></a>')
        b=bond_over.sort_values('value').groupby('isu_nm').size().sort_values(ascending=False)
        if len(b):
            nm=b.index[0]; r=bond_over[bond_over.isu_nm==nm]
            g=r[r.metric=='dur_gap']
            url=escape('?'+urlencode(dict(p=4,mode='bond')))
            queue.append(f'<a href="{url}" target="_self"><span>채권형 초과</span><b>{escape(nm)}</b><div>기초지수보다 금리 위험을 더 지고 성과가 뒤처졌다({len(r)}개 지표)<small>다음 조치: 듀레이션 운용 범위와 부진 사유 확인</small></div><em>{"듀레이션 차이 "+monitor_ui.fmt(g.value.iat[0],"years",True) if len(g) else ""}</em><i>›</i></a>')
        st.markdown('<div class="queue">'+''.join(queue)+'</div>',unsafe_allow_html=True)
        if len(both):
            st.caption(f'신규 초과 {len(new)}건 중 {len(both)}건은 같은 상품에 신규 데이터 이상도 있습니다. 원자료를 먼저 확인하세요.')
        b1,b2,_=st.columns([1,1,2])
        b1.button('전체 점검 결과 보기 →',on_click=go_to,args=(1,),type='primary',use_container_width=True)
        b2.button('정기 보고자료 보기 →',on_click=go_to,args=(6,),use_container_width=True)
    ctitle('업무별 상세 화면','확인하고 싶은 질문을 누르면 해당 화면으로 이동합니다.')
    items=[('어떤 상품이 기준을 넘었나?','정기 점검 · 원인 발행사·종목','?p=4&mode=monitor'),
           ('시장이 움직이면 얼마나 잃나?','일별 모니터링 · VaR·CVaR·DV01','?p=2&mode=var'),
           ('자금이 빠르게 빠지는 상품은?','일별 모니터링 · 유출 경보','?p=2&mode=monitor'),
           ('수익·손실은 어디서 났나?','성과분석 · 기초지수 대비·요인 분해','?p=6'),
           ('내일 환매대금을 낼 수 있나?','유동성 점검 · 지급일별 충당','?p=1'),
           ('위기가 겹치면 괜찮은가?','위기상황 테스트 · 결합 충격·2022 재현','?p=3'),
           ('무엇을 보고하나?','정기 보고 · 점검 의견·Excel','?p=4&mode=report'),
           ('채권형은 지수와 다르게 운용되나?','정기 점검 · 채권형 점검표','?p=4&mode=bond')]
    links=''.join(f'<a target="_self" href="{escape(u)}"><b>{q_} →</b>{d}</a>' for q_,d,u in items)
    st.markdown('<div class="jobs">'+links+'</div>',unsafe_allow_html=True)
    st.caption(f'공시자료로 재구성한 모의 점검입니다. 실제 규정 위반 여부는 판단하지 않습니다. 일별 시세는 {asof}까지 사용합니다.')

elif page == "유동성 점검":
    phead("유동성 위험", "환매 가정별 자금 충당 여부",
          "7일 누적 기준으로, 만기 전 매각 없이 현금·단기 만기 자산(L1+L2)과 만기 미상분 중 7일 내 만기분으로 환매를 감당할 수 있는지 봅니다.")
    st.caption("양수 원화현금은 전액 가용하다고 가정하고 음수는 별도 표시합니다. 실제 지급 가능액은 다를 수 있습니다.")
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
        liq_key = f"liq_sel_{grp}_{st.session_state.liq_manager}"
        sel = st.session_state.get(liq_key) or T.sort_values("aum", ascending=False)["isu_nm"].iloc[0]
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
            sel = st.selectbox("상품", T.sort_values("aum", ascending=False)["isu_nm"].tolist(), key=liq_key,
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
            st.markdown(f'<div class="callout">순자산 {eok(s["aum"])} · L1+L2 {pct(s["L1"] + s["L2"])} · 만기 미상 {pct(s["LU"])}<br>{need_txt}</div>',
                        unsafe_allow_html=True)
            st.markdown(
                f'<div class="note">참고(15% 환매·전액 현금·미상분의 7일 내 만기 0% 고정): 첫날 일시 청구 T+1 지급 {s["cover_front15"]:.2f}배, '
                f'5일 분산 청구 {s["cover_even15"]:.2f}배. KODEX 머니마켓액티브 투자설명서의 지급 일정(청구 다음 영업일, T+1)을 모든 상품에 공통 적용했으며, 실제 지급 조건은 상품별로 다를 수 있습니다. Repo 조달은 반영하지 않았습니다.</div>',
                unsafe_allow_html=True)
            st.caption("아래 비교는 7일·15% 전액 현금 환매, 만기 미상분 제외 기준으로 고정됩니다.")
            if s.cash_w>0:
                st.write(f"원화현금 {s.cash_w:.1%} · 인정 비율별 충당비율")
                st.write(f"0% → {s.cover_15_cashrec0:.2f}배　 50% → {s.cover_15_cashrec50:.2f}배　 100% → {s.cover_15_cashrec100:.2f}배")
            elif s.liab_w>0:
                st.write(f"음수 원화현금 {s.cash_w:.1%} · 전액 차감 시 {s.cover_15_liabded:.2f}배")
            if pd.notna(s.cash_check) and abs(s.cash_check)>0.01:
                st.warning(f"구성금액과 설정현금액 차이 {s.cash_check:.2%} · 원자료 확인 필요")
    with st.expander("표로 보기"):
        out = T[["isu_nm", "유형", "aum", "L1", "L2", "LU", "cover", "판정", "필요 최소 LU 만기 비중"]].sort_values("aum", ascending=False)
        out = out.assign(aum=out["aum"].map(eok), **{c: out[c].map(pct) for c in ["L1", "L2", "LU", "필요 최소 LU 만기 비중"]},
                         cover=out["cover"].map(lambda v: f"{v:.2f}배"))
        st.dataframe(out.rename(columns={"isu_nm": "ETF", "aum": "순자산", "LU": "만기 미상", "cover": "충당비율"}),
                     hide_index=True, width="stretch")

# =====================================================================
elif page == "일별 모니터링":
    view=st.radio("유출 분석",["일별 유출 경보","시장위험(VaR·DV01)","2025년 유출 전후 구성"],horizontal=True,index=1 if mode=="var" else 2 if q=="2" and mode!="monitor" else 0,label_visibility="collapsed")
    if view=="시장위험(VaR·DV01)":
        import var_view
        phead("일별 모니터링","시장위험 · 1일 99% 역사적 VaR","직전 자료로 추정한 손실 기준과 실제 NAV 수익률을 비교합니다.")
        var_view.show(PROC,card,ctitle,kpis,style,chart)
    elif view=="일별 유출 경보":
        phead("위험 모니터링", "일별 유출 경보")
        monitor_ui.alerts(card,ctitle,kpis,style,chart)
    else:
        phead("관측 · 2025.12 ~ 2026.01", "유출 전후 포트폴리오 변화",
              "일별 구성종목으로 본 변화입니다. 편출은 관측일 뿐 매각 확정이 아닙니다(만기 상환·교체 매매·현물 환매도 같은 모습).")
        C = D["comp"].copy()
        C["bas_dd"] = pd.to_datetime(C["bas_dd"])
        C = C[C["bas_dd"] >= "2025-12-01"]  # 11/28은 일부 상품의 좌수 반영이 하루 늦어 제외
        C = reports.manager(C,"history_manager")
        order = C.groupby("isu_nm")["aum"].max().sort_values(ascending=False).index.tolist()
        sel = st.selectbox("상품", order,key="history_product_"+st.session_state.history_manager)
        X = C[C["isu_nm"] == sel].sort_values("bas_dd")
        cut = st.radio("비교 종료일", ["전체 기간", "2025.12.30", "2026.01.02"], horizontal=True, index=1 if st.query_params.get("end")=="dec" else 0)
        if cut != "전체 기간":
            X = X[X.bas_dd <= pd.Timestamp(cut)]
        if X.empty:
            st.info("이 기간에 공시 자료가 없습니다. 전체 기간을 선택하세요.")
            st.stop()
        base, last = X.iloc[0], X.iloc[-1]
        st.caption(f"비교 기간 {base['bas_dd']:%Y.%m.%d} ~ {last['bas_dd']:%Y.%m.%d} · HHI는 발행사별 비중(%)의 제곱합으로, 높을수록 일부 발행사에 집중됩니다.")
        X = X.assign(shr_idx=X["shrs"] / base["shrs"] - 1, known7=X["L1"] + X["L2"])
        lastk = last["L1"] + last["L2"]
        kpis([
            ("상장좌수 변화", pct(last["shrs"] / base["shrs"] - 1), f"{base['bas_dd']:%m/%d} → {last['bas_dd']:%m/%d}", None),
            ("7일 내 가용자산 추정", pct(lastk), f"{base['bas_dd']:%m/%d} {pct(base['L1'] + base['L2'])}", None),
            ("상위 5개 발행사 비중", pct(last["top5_w"]), f"{base['bas_dd']:%m/%d} {pct(base['top5_w'])}", None),
            ("발행사 HHI", f"{last['hhi']:.0f}", f"{base['bas_dd']:%m/%d} {base['hhi']:.0f}", None),
        ])
        panels = [(f"상장좌수 변화 ({base.bas_dd:%m/%d} 대비)", "shr_idx", ".0%"), ("7일 내 가용자산 추정 (L1+L2)", "known7", ".1%"),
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
        st.markdown('<div class="note">양수 원화현금 전액 인정·음수 미차감 가정입니다. 만기 미상 자산 비중이 크면 전체 유동성 완충분의 변화는 확정할 수 없고, 집중도 상승이 곧 신용위험 상승을 뜻하지도 않습니다.</div>',
                    unsafe_allow_html=True)
        with st.expander("표로 보기"):
            st.dataframe(X[["bas_dd", "shrs", "aum", "L1", "L2", "LU", "top1_w", "top5_w", "hhi", "wam_eff_days", "n_hold"]]
                         .assign(bas_dd=X["bas_dd"].dt.date), hide_index=True, width="stretch")

    # =====================================================================
elif page == "성과분석":
    import perf_view
    perf_view.show(PROC,card,ctitle,kpis,style,chart)

elif page == "위기상황 테스트":
    view=st.radio("시나리오",["결합 충격","2022 신용경색"],horizontal=True,index=int(q=="5"),label_visibility="collapsed")
    if view=="결합 충격":
        phead("시장 · 신용 · 유동성 결합", "위기상황 테스트: 결합 시나리오",
              "양수 원화현금 전액 인정·음수 미차감. 금리 +100bp · 단기 신용스프레드 +150bp · 5영업일 15% 환매. 유동자산부터 지급하고, L3 이후 매각분에만 급매 할인 50bp를 적용했습니다.")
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
    else:
        phead("관측 · 2022.10 ~ 11", "2022년 단기 신용경색 재현",
              "한국은행 ECOS 금리로 계산한 스프레드와, 좌수 변화 × NAV로 추정한 단기채 ETF 순유출입입니다.")
        R = D["rates22"].copy()
        R["bas_dd"] = pd.to_datetime(R["bas_dd"])
        P = D["etf22"]
        P = P[P["sub_category"] == "단기채"].assign(amt=lambda x: x["flow_1004_1130"] / x["aum_0930"]).sort_values("amt", ascending=False)
        tot = P["flow_1004_1130"].sum() / P["aum_0930"].sum()
        kpis([
            ("CP91 − CD91 최대", f"{R['cp_cd_bp'].max():.0f}bp", f"첫 20개 관측 중앙값 {R['cp_cd_bp'].iloc[:20].median():.0f}bp 안팎", CRIT),
            ("회사채 AA− 국고 3년 대비 최대", f"{R['aa_ktb3_bp'].max():.0f}bp", f"8월 초 {R['aa_ktb3_bp'].iloc[0]:.0f}bp", WARN),
            ("단기채 ETF 합산 순유출입", pct(tot), f"{len(P)}종 · 10/04~11/30 · 9월 말 순자산 대비", None),
            ("좌수 20% 이상 감소", f"{(P['shr_chg_0930_1130'] <= -0.2).sum()}종", "9/30 → 11/30", None),
        ])
        c1, c2 = st.columns(2)
        with c1, card():
            ctitle("단기 신용스프레드 (bp)", "9월 말 → 11월 말 CP−CD 6 → 158bp · 상단 최대값은 전체 관측 기간 기준")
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
    phead("위험 모니터링","단기자금 ETF 정기 위험 보고자료","단기자금 ETF 47종의 주요 위험지표 변화와 추가 확인 사항을 운용사·상품별로 정리합니다. 채권형 점검 결과는 정기 점검 → 채권형 점검표에서 확인합니다.")
    reports.report(card,ctitle,kpis)
elif page == "정기 점검":
    view=st.radio("정기 점검 보기",["단기자금 점검표","채권형 점검표","위험 노출·한도"],horizontal=True,index=1 if mode=="bond" else int(q=="4" and mode!="monitor")*2,label_visibility="collapsed")
    if view=="채권형 점검표":
        phead("위험 모니터링","채권형 정기 점검표","기초지수 대비 듀레이션·성과·추적오차와 VaR 모형을 모의 한도로 점검합니다.")
        import bond_view
        bond_view.show(card,ctitle,kpis,go_to)
    elif view=="단기자금 점검표":
        phead("위험 모니터링","정기 점검표")
        monitor_ui.review(card,ctitle,kpis,go_to)
    else:
        phead("위험 노출 · 한도 관리", "위험 노출 진단과 모의 한도",
              f"{ASOF.replace('-', '.')} 구성, 순자산은 2026.11.30 기준. 한도 수치는 분석용 예시이며 규정 수치가 아닙니다.")
        E = reports.manager(D["expo"],"exposure_manager")
        cats = ["전체"] + E["sub_category"].dropna().value_counts().index.tolist()
        g = st.selectbox("유형", cats, index=cats.index("머니마켓") if "머니마켓" in cats else 0,key="expo_cat_"+st.session_state.exposure_manager)
        if g != "전체":
            E = E[E["sub_category"] == g]
        E = E.sort_values("net_asset", ascending=False)
        st.caption("모바일에서는 표를 좌우로 밀어 추가 항목을 확인하세요. 모의 경보는 실제 규정 위반을 뜻하지 않습니다.")
        with card():
            ctitle("위험 노출 진단", "신용물·발행사 집중·유동화 관련 비중(발행사명 기준 추정)·만기 확인 비중·스왑 거래상대방")
            st.dataframe(pd.DataFrame({
                "ETF": E["isu_nm"], "순자산": E["net_asset"].map(eok), "신용물": E["credit_w"].map(pct),
                "1위 발행사": E["issuer_top1"].map(pct), "상위 5개": E["issuer_top5"].map(pct), "HHI": (E["issuer_hhi"] * 1e4).round(0),
                "유동화 관련 추정": E["spc_w"].map(pct), "만기 확인 비중(전체 자산 기준)": E["mat_known_w"].map(pct),
                "스왑 최대 거래상대방": E["swap_top1"].map(pct),
            }), hide_index=True, width="stretch", height=320)
            st.caption("만기 확인 비중은 전체 자산 중 만기를 확인할 수 있는 자산의 비중입니다. 정기 점검표의 만기 식별률은 신용물과 특수채를 기준으로 계산합니다.")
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
            L = D["limits"][D["limits"].etf_cd.isin(E.etf_cd)].sort_values("aum_억", ascending=False)
            if g != "전체":
                L = L[L["sub_category"] == g]
            ctitle("상품별 판정 · 기본 지표", "정기 점검표는 일시 환매와 음수 원화현금 등 별도 지표까지 포함합니다.")
            cell = lambda v, s, f: "—" if pd.isna(v) else f"{f(v)} ({s})"  # noqa: E731
            if L.empty:
                st.info("이 유형은 실물 단기자금 ETF 35종의 모의 판정 범위에 포함되지 않습니다.")
            judgement = pd.DataFrame({
                "ETF": L["isu_nm"],
                "1위 발행사": [cell(v, s, pct) for v, s in zip(L["issuer_top1"], L["issuer_top1_상태"])],
                "상위 5개": [cell(v, s, pct) for v, s in zip(L["issuer_top5"], L["issuer_top5_상태"])],
                "유동화 관련": [cell(v, s, pct) for v, s in zip(L["spc_w"], L["spc_w_상태"])],
                "잔존일수": [cell(v, s, lambda x: f"{x:.0f}일") for v, s in zip(L["wam_eff_days"], L["wam_eff_days_상태"])],
                "충당비율": [cell(v, s, lambda x: f"{x:.2f}배") for v, s in zip(L["cover_15_lu0"], L["cover_15_lu0_상태"])],
                "초과": L["초과수"], "주의": L["주의수"], "데이터 경보": L["데이터경보"].fillna(""),
            })
            def signal(v):
                if isinstance(v, str):
                    for token, color, bg in [("(초과)", "#9c2029","#ffe9ea"),("(주의)", "#814b00","#fff2d7"),("(판단보류)", "#415777","#eaf0fc")]:
                        if token in v:
                            return f"color:{color};background-color:{bg}"
                return ""
            if not L.empty:
                st.dataframe(judgement.style.map(signal), hide_index=True, width="stretch")
            st.caption("충당비율이 기준 미만이어도 만기 미상 자산의 실제 만기에 따라 결론이 바뀌면 판단을 보류합니다.")

    # =====================================================================
with st.expander("계산 기준과 용어"):
    st.markdown("""
- **충당비율**은 기한 내 가용자산을 현금 지급 필요액으로 나눈 값입니다. 1배 미만은 모형상 추가 재원이 필요하다는 뜻입니다.
- **L1** 현금·예금·RP·국고·통안 / **L2** 7일 이내 만기 / **L3** 8~30일 / **L4** 30일 초과 / **LU** 만기 미상 신용물·특수채
- **현물 환매**는 바스켓 지급분만큼 모든 자산이 비례해 감소한다고 가정했습니다. 실제 지급 방식은 상품과 청구 조건에 따라 다릅니다.
- **관측 구간** 일별 시세 2020.01~2026.12.17, 구성 기준 2026.12.17. 순자산 비교는 2026.11.30 기준입니다.
- **1bp**는 0.01%p입니다. 시나리오 손실은 실제 발생한 손실이나 미래 손실 예상치가 아닙니다.
""")
st.markdown(f'<div class="foot">공시 자료(KRX 구성종목·일별 시세, 한국은행 ECOS)로 재구성한 외부 추정이며 운용사 내부 자료와 다를 수 있습니다. '
            f'코드와 산출 과정: <a href="{REPO}" target="_blank">{REPO.replace("https://", "")}</a></div>', unsafe_allow_html=True)
