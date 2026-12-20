"""Read-only overview of the ETF monitoring exports."""
from pathlib import Path
from html import escape as esc
from urllib.parse import urlencode
import pandas as pd
import streamlit as st
from report_views import MANAGERS
from daily_checks import fmt

BLUE, TEAL, AMBER, INDIGO = '#2364a6','#06796e','#a95716','#5d55a3'
NAMES = {'issuer_top1':'최대 발행사 비중','issuer_top5':'상위 5개 발행사 비중',
         'cover_front15':'다음 영업일 충당비율','cover_15_lu0':'7일 충당비율',
         'spc_w':'유동화 관련 추정 비중','wam_eff_days':'추정 잔존일수',
         'liab_w':'음수 순현금 비중(미지급금 초과)','swap_top1':'최대 스왑 상대방 비중',
         'cash_check':'구성금액 차이','mat_id_rate':'만기 식별률',
         'dur_gap':'지수 대비 듀레이션 차이','excess_250':'250일 초과수익률',
         'te_250':'추적오차','var_exc_250':'VaR 초과 횟수'}

@st.cache_data(show_spinner=False)
def read(path,stamp):
    return pd.read_csv(path,dtype={'isu_cd':str,'etf_cd':str}).rename(columns={'isu_cd':'etf_cd'})

def load(proc,day):
    def csv(name):
        f=proc/(name+'.csv')
        return read(f,f.stat().st_mtime_ns)
    tests=pd.concat([csv('monitor/check_snapshot'),csv('monitor/bond_check')],ignore_index=True)
    tests=tests[tests['asof']==day]
    base=tests.drop_duplicates('etf_cd').set_index('etf_cd')[['isu_nm','sub_category','aum']].copy()
    base['brand']=base.isu_nm.str.split().str[0]
    base['manager']=base.brand.map({**MANAGERS,'파워':'교보자산운용'}).fillna(base.brand)
    def merge(df,cols):
        return df.set_index('etf_cd')[cols]
    va=csv('var_summary')
    perf=csv('bench_summary')
    flow=csv('monitor/flow_alerts_daily')
    concentration=tests[tests.metric=='issuer_top5']
    frame=base.join([
        merge(va[va.last_date==day],['var99_last','cvar99_last','exc_250','test_days_250']),
        merge(perf[(perf.idx_type=='총수익')&perf.period.str.startswith('최근')&(perf.last_date==day)],
              ['excess','te','ir','sharpe','idx_nm','ret_tot','ret_idx']),
        merge(csv('stress_'+day),['cover_front15','cover_15_lu0','judge_15','avail_front','L1','L2','obs_worst5d','cover_obs_lu0','cash_w']),
        merge(flow[flow.bas_dd==day],['drop5','drop20']),
        merge(concentration,['value','prev_value']).rename(columns={'value':'top5','prev_value':'prev5'}),
        merge(csv('duration'),['dur_level','aum_last','r2_level']),
        merge(csv('exposure_'+day),['issuer_top1_nm','issuer_top1','credit_w','swap_top1']),
    ],validate='1:1')
    frame['delta']=frame.top5-frame.prev5
    frame['data_issue']=frame.index.isin(tests.loc[tests.change.eq('신규 이상'),'etf_cd'])
    for metric in ('cash_check','mat_id_rate'):
        frame[metric]=tests[(tests.metric==metric)&tests.change.eq('신규 이상')].set_index('etf_cd').value
    frame['dur_gap']=tests[tests.metric=='dur_gap'].set_index('etf_cd').value
    frame['swap_top1']=tests[tests.metric=='swap_top1'].set_index('etf_cd').value
    frame['gap']=(frame.cover_15_lu0>=1)&(frame.cover_front15<1)
    frame['known7']=frame.L1+frame.L2
    return frame,tests,csv

REDEEM=0.15
def worst_text(r):
    """역대 최악 5거래일 좌수 감소와 7일 확보분 비교."""
    if pd.isna(r.obs_worst5d):return '역대 최악 5일 유출 자료 없음'
    ok=r.known7>=r.obs_worst5d
    return f'이 상품 역대 최악 5일 유출 {r.obs_worst5d:.1%} → 7일 확보분으로 '+('충당' if ok else '부족')

def liq_text(r):
    return f'내일 쓸 수 있는 자산 순자산의 {r.avail_front:.1%} · 7일 안 {r.known7:.1%} (가정 환매 15%)'

def href(p,code='',mode=''):
    return '?'+esc(urlencode({k:v for k,v in [('p',str(p)),('mode',mode),('etf',code)] if v}))

def link(url,text):
    return f'<a href="{url}" target="_self">{esc(text)} ›</a>'

def tile(tone,title,num,label,note,url):
    tag='a' if url else 'div'
    dest=f' href="{url}" target="_self"' if url else ''
    return (f'<{tag} class="tile" style="--tone:{tone}"{dest}><div class="cap">{title}<span>{"↗" if url else ""}</span></div>'
            f'<div class="big">{num}</div><div class="label">{label}</div><small>{note}</small></{tag}>')

def fraction(n,total):
    return f'{n}<span> / {total}종</span>' if total else '—'

def panel(title,desc,body,note='',kind='',tone=''):
    eyebrow=f'<span class="eyebrow">● {kind}</span>' if kind else ''
    style=f' style="--tone:{tone}"' if tone else ''
    return f'<div class="panel{" typed" if kind else ""}"{style}>{eyebrow}<strong>{title}</strong><small>{desc}</small>{body}<div class="hint">{note}</div></div>'

def stat(label,value):
    return f'<div class="stat"><span>{label}</span><b>{value}</b></div>'

def rank(t,col,ascending,tone,unit='',show=None,scale=None,wide=False):
    rows=t.sort_values(col,ascending=ascending).head(5)
    if rows.empty:
        return '<div class="empty">이 조건에 해당하는 상품이 없습니다.</div>'
    scale=scale or rows[col].abs().max() or 1
    out=''
    for code,r in rows.iterrows():
        w=min(abs(r[col])/scale,1)*100
        num=show(r) if show else f'{r[col]:+.2%}{unit}'
        out+=f'<a class="line{" wide" if wide else ""}" href="{href(0,code)}" target="_self"><span>{esc(r.isu_nm)}</span><div class="track"><i style="width:{w:.2f}%;background:{tone}"></i></div><b>{num}</b></a>'
    return '<div class="rows">'+out+'</div>'

def data_note(f):
    issues=[]
    for code in f.index[f.data_issue]:
        r=f.loc[code]
        why=('구성종목 합계가 설정금액과 다름' if pd.notna(r.cash_check) else '만기를 알 수 없는 신용물이 많음' if pd.notna(r.mat_id_rate) else '자료 이상')
        issues.append(f'<a href="{href(0,code)}" target="_self">{esc(r.isu_nm)}</a>({why})')
    if not issues:return ''
    return '<div class="hint issues">공시 자료 이상 '+str(len(issues))+'종: '+', '.join(issues)+'. 상품의 위험 신호가 아니라 공시 자료 불일치이며, 이 상품들의 수치는 참고용입니다.</div>'

def overview(f,prev):
    valid=f[f.test_days_250>=250]
    conc=f.dropna(subset=['delta'])
    liq=f[f.cover_15_lu0>=1]
    perf=f.dropna(subset=['excess'])
    inc=conc[conc.delta>0]
    rise_note=f'최대 상승 {inc.delta.max():+.2%}p' if len(inc) else '직전보다 상승한 상품 없음'
    cards=[
        tile(BLUE,'시장위험',fraction((valid.exc_250>=5).sum(),len(valid)),'VaR 초과 5회 이상','최근 250개 관측 · 모형 점검 신호',href(2,mode='var')),
        tile(TEAL,'신용위험',fraction(len(inc),len(conc)),'상위 5개 발행사 비중 상승',rise_note,href(7)),
        tile(AMBER,'유동성위험',fraction(len(liq[liq.gap]),len(liq)),'내일 확보분이 15% 미만','7일 안에는 15% 확보되는 상품 중',href(1)),
        tile(INDIGO,'성과분석',f'{perf.excess.median():+.2%}p' if len(perf) else '—','지수 대비 초과수익률 중앙값',f'최근 1년 · 보수 차감 후 · {len(perf)}종' if len(perf) else '총수익지수 비교 자료 없음',href(6) if len(perf) else '')]
    if not len(conc):
        swaps=f.swap_top1.dropna()
        if len(swaps):
            cards[1]=tile(TEAL,'신용위험',pct(swaps.max()),'최대 스왑 거래상대방 비중','계약 비중 · 순노출과 다름',href(7,mode='swap'))
        else:
            known=f.credit_w.dropna()
            cards[1]=tile(TEAL,'신용위험',fraction((known>0).sum(),len(known)),'신용물 보유 상품','회사채·금융채·단기 신용물',href(7) if (known>0).any() else '')
    if not len(liq):
        x=f.cover_front15.dropna()
        y=f.drop5.dropna()
        if len(x):
            cards[2]=tile(AMBER,'유동성위험',fraction((x<1).sum(),len(x)),'내일 확보분이 15% 미만','순자산 15% 현금 환매 가정',href(1))
        elif len(y):
            cards[2]=tile(AMBER,'유동성위험',pct(-y.median()),'5거래일 좌수 증감률 중앙값',f'관측 가능 {len(y)}종',href(1,mode='flow'))
        else:
            cards[2]=tile(AMBER,'유동성위험','—','충당비율 산출 대상 외','단기자금 실물형 기준','')
    out='<div class="tiles">'+''.join(cards)+'</div>'
    out+='<div class="section">위험 유형별 상위 5종<small>카드 숫자의 근거입니다 · 상품명을 누르면 상세 화면으로 이동합니다</small></div><div class="pair">'
    # 시장위험
    out+=panel('VaR 초과 횟수가 많은 상품','최근 250개 관측 · 1일 99% VaR를 넘은 손실 횟수',
               rank(valid[valid.exc_250>0],'exc_250',False,BLUE,show=lambda r:f'{r.exc_250:.0f}회'),
               '기대 횟수는 2.5회 · 5회 이상이면 모형 점검 신호이며 상품의 부실을 뜻하지 않습니다.','시장위험',BLUE)
    # 신용위험
    if len(conc):
        out+=panel('발행사 집중도가 높아진 상품',f'상위 5개 발행사 비중 변화 · {prev} 대비',
                   rank(conc[conc.delta>0],'delta',False,TEAL,'p'),'단기자금 ETF 중 비교 가능 상품 · 상승 폭 상위 5종','신용위험',TEAL)
    elif f.swap_top1.notna().any():
        out+=panel('스왑 거래상대방 비중이 큰 상품','최대 거래상대방 계약 비중',
                   rank(f.dropna(subset=['swap_top1']),'swap_top1',False,TEAL,show=lambda r:f'{r.swap_top1:.2%}'),'계약 비중이며 담보·상계 후 순노출과 다릅니다.','신용위험',TEAL)
    else:
        out+=panel('신용물 비중이 큰 상품','순자산 대비 회사채·금융채·단기 신용물',
                   rank(f[f.credit_w>0],'credit_w',False,TEAL,show=lambda r:f'{r.credit_w:.1%}'),'','신용위험',TEAL)
    # 유동성위험
    pool=liq if len(liq) else f.dropna(subset=['cover_front15'])
    if len(pool):
        short=pool[pool.known7<pool.obs_worst5d]
        short=short.assign(g=short.obs_worst5d-short.known7).sort_values('g',ascending=False)
        top=short.iloc[0] if len(short) else None
        worst=(f'이 {len(pool)}종 중 7일 확보분이 그 상품의 역대 최악 5일 유출보다 작은 상품 {len(short)}종 · 차이 최대 {esc(top.isu_nm)}(7일 {top.known7:.1%}, 역대 최악 {top.obs_worst5d:.1%}).') if len(short) else '7일 확보분이 모두 각 상품의 역대 최악 5일 유출 이상입니다.'
        out+=panel('내일 쓸 수 있는 자산이 적은 상품','순자산 대비 · 가정 환매 15%',
                   rank(pool,'avail_front',True,AMBER,show=lambda r:f'내일 {r.avail_front:.1%} · 7일 {r.known7:.1%}',scale=REDEEM,wide=True),
                   ('7일 안에는 15% 이상 확보되는 상품 중 내일 확보분이 적은 순서입니다. ' if len(liq) else '')+worst,'유동성위험',AMBER)
    else:
        y=f.dropna(subset=['drop5'])
        out+=panel('상장좌수가 많이 줄어든 상품','최근 5거래일 상장좌수 감소율',
                   rank(y[y.drop5>0],'drop5',False,AMBER,show=lambda r:f'{r.drop5:.2%} 감소'),'환매 충당비율은 단기자금 실물형만 산출합니다.','유동성위험',AMBER)
    # 성과분석
    out+=panel('기초지수보다 수익률이 낮은 상품','최근 1년 · ETF 수익률 − 각 상품의 기초지수 수익률',
               rank(perf[perf.excess<0],'excess',True,INDIGO,'p'),'총수익지수 비교 가능 상품 · 하회 폭 상위 5종 · 보수 차감 후','성과분석',INDIGO)
    out+='</div>'
    if f.cover_front15.notna().any():
        out+='<div class="hint">유동성은 순자산 15% 환매를 전액 현금으로 지급한다는 가정입니다. 15%는 평소 나쁜 주(5거래일 좌수 감소 하위 5%, 상품별 중앙값 약 8%)보다 크고 역대 최악 5일(중앙값 약 28%, 33종 중 29종이 15% 초과)보다 작은 중간 수준의 충격입니다. 순현금(현금 − 미지급금)이 음수면 0으로 보고, 만기 전 매각·Repo 조달은 넣지 않았습니다.</div>'
    out+=data_note(f)
    return out

def curve(series,tone):
    s=series.dropna()
    if len(s)<2:
        return '<div class="empty">표시 가능한 추이가 없습니다.</div>'
    x=(pd.to_datetime(s.index)-pd.Timestamp(s.index[0])).days
    xs=x/max(x[-1],1)*498+1
    ys=94-(s-s.min())/(s.max()-s.min() or 1)*84
    pts=' '.join(f'{a:.1f},{b:.1f}' for a,b in zip(xs,ys))
    return (f'<svg class="chart" viewBox="0 0 500 105" preserveAspectRatio="none" role="img" aria-label="기간별 추이">'
            f'<path d="M0 10H500 M0 52H500 M0 94H500" stroke="#e7edf5"/>'
            f'<polygon points="1,100 {pts} 499,100" fill="{tone}" opacity=".09"/>'
            f'<polyline points="{pts}" fill="none" stroke="{tone}" stroke-width="2.2" vector-effect="non-scaling-stroke"/></svg>'
            f'<div class="inline dim"><span>{s.index[0]} · {s.iloc[0]:.2%}</span><span>{s.index[-1]} · {s.iloc[-1]:.2%}</span></div>')

def pct(n):
    return '—' if pd.isna(n) else f'{n:.2%}'

def money(won):
    if pd.isna(won):
        return '—'
    if abs(won)>=1e8:
        return f'{won/1e8:,.2f}억 원'
    return f'{won/1e4:,.1f}만 원' if abs(won)>=1e4 else f'{won:,.0f}원'

def detail(code,f,tests,csv,day):
    r=f.loc[code]
    bond=r.sub_category=='채권형'
    check=href(4,code,'bond' if bond else 'monitor')
    market=href(2,code,'var') if pd.notna(r.var99_last) else ''
    perf=href(6,code) if pd.notna(r.excess) else ''
    cash=pd.notna(r.cover_front15)
    concentration=pd.notna(r.top5)
    cards=[tile(BLUE,'시장위험',pct(r.var99_last),'1일 99% VaR','CVaR '+pct(r.cvar99_last) if market else '최근 관측 부족',market)]
    dv01=r.dur_level*r.aum_last*1e-4
    if concentration:
        note=f'직전 대비 {r.delta:+.2%}p' if pd.notna(r.delta) else '직전 비교 불가'
        cards.append(tile(TEAL,'신용위험',pct(r.top5),'상위 5개 발행사 비중',note,href(7,code)))
    elif pd.notna(r.swap_top1):
        cards.append(tile(TEAL,'신용위험',pct(r.swap_top1),'최대 스왑 상대방 비중','계약 비중 · 순노출과 다름',href(7,code)))
    elif r.sub_category in ('CD금리','KOFR'):
        cards.append(tile(TEAL,'신용위험','—','스왑 상대방 미확인','공시 계약명 기준',href(7,code)))
    else:
        cards.append(tile(TEAL,'신용위험',pct(r.credit_w),'신용물 비중','순자산 대비 추정치',href(7,code) if r.credit_w>0 else ''))
    if cash:
        cards.append(tile(AMBER,'유동성위험',f'{r.avail_front:.1%}','내일 쓸 수 있는 자산 · 순자산 대비',f'7일 안 {r.known7:.1%} · 가정 환매 15%',href(1,code)))
    elif pd.notna(r.drop5):
        cards.append(tile(AMBER,'유동성위험',pct(-r.drop5),'5거래일 상장좌수 증감률','20거래일 '+pct(-r.drop20),href(1,code,'flow')))
    else:
        cards.append(tile(AMBER,'유동성위험','—','충당비율 산출 대상 외','단기자금 실물형 기준',''))
    cards.append(tile(INDIGO,'성과분석',f'{r.excess:+.2%}p' if perf else '—','기초지수 대비 수익률','최근 1년 · 총수익지수' if perf else '총수익지수 비교 자료 없음',perf))
    out='<div class="tiles">'+''.join(cards)+'</div>'
    if market and pct(r.var99_last)=='0.00%':
        out+='<div class="hint">VaR 0.00%는 과거 관측치와 표시 정밀도에 따른 값입니다. 향후 손실이 발생할 수 있습니다.</div>'
    if cash:
        out+='<div class="hint">'+worst_text(r)+'. 순자산 15% 환매를 전액 현금으로 지급한다는 가정입니다. 15%는 평소 나쁜 주(5거래일 좌수 감소 하위 5%, 상품별 중앙값 약 8%)보다 크고 역대 최악 5일(중앙값 약 28%, 33종 중 29종이 15% 초과)보다 작은 중간 수준의 충격입니다. 순현금(현금 − 미지급금)이 음수면 0으로 보고, 만기 전 매각·Repo 조달은 넣지 않았습니다.</div>'
    out+='<div class="pair">'
    if market:
        v=csv('var_daily')
        s=v[(v.etf_cd==code)&(v.bas_dd<=day)].set_index('bas_dd').sort_index().var99.dropna().tail(250)
        out+=panel('예상 손실 기준은 어떻게 변했나?', '1일 99% 역사적 VaR · 분배락 추정일 제외',curve(s,BLUE),
                   f'최근 {int(r.test_days_250)}개 검증 관측 중 실제 손실이 VaR를 {int(r.exc_250)}회 초과했습니다.')
    else:
        out+=panel('시장위험','VaR 추정에 필요한 최근 관측이 부족합니다.','','')
    if perf:
        d=csv('bench_daily')
        s=d[(d.etf_cd==code)&d.bas_dd.between('2025-12-18',day)].set_index('bas_dd').sort_index()
        gap=(1+s.r_tot).cumprod()-(1+s.r_idx).cumprod()
        out+=panel('기초지수와 수익률 차이가 벌어졌나?', '누적 수익률 차이 · '+esc(r.idx_nm),curve(gap,INDIGO).replace('%','%p'),
                   f'최근 1년 ETF {pct(r.ret_tot)} · 지수 {pct(r.ret_idx)} · 연율 추적오차 {pct(r.te)}')
    else:
        out+=panel('기초지수 대비 성과','최근 1년 총수익지수 기준 비교에서 제외된 상품입니다.','','')
    out+='</div><div class="pair">'
    if cash or not bond:
        items=stat('상장좌수 증감률 · 5거래일',pct(-r.drop5))+stat('상장좌수 증감률 · 20거래일',pct(-r.drop20))
        if pd.isna(r.drop5):
            items=stat('스왑 상대방 최대 비중',pct(r.swap_top1))+stat('순자산',f'{r.aum/1e8:,.0f}억 원')
        if concentration:
            items+=stat('최대 발행사',esc(str(r.issuer_top1_nm))+' · '+pct(r.issuer_top1))
            group=f[f.sub_category.eq(r.sub_category)].top5.dropna()
            if len(group)>=5:
                items+=stat(f'{esc(r.sub_category)} {len(group)}종 상위 5개 비중 중앙값',pct(group.median()))
        out+=panel('자금 흐름과 노출','기준일 현재',items,'상장좌수 감소는 순환매의 단서이며 실제 현금 지급액과 다릅니다. 유형 비교는 선택 상품을 포함한 전체 유형 기준입니다.')
    else:
        items=stat('순자산',money(r.aum))
        items+=stat('금리 1bp 상승 시 추정 손실',money(dv01))
        items+=stat('최근 1년 샤프지수',f'{r.sharpe:.2f}' if pd.notna(r.sharpe) else '—')+stat('정보비율',f'{r.ir:.2f}' if pd.notna(r.ir) else '—')
        out+=panel('펀드 규모와 성과','최근 1년 · 총수익지수 비교 가능 상품 기준',items,'DV01은 NAV 회귀, 지수 대비 듀레이션 차이는 최근 250개 총수익률 관측 기준입니다.')
    items=''
    for a in tests.itertuples():
        if a.metric in ('var_exc_250','excess_250') or pd.isna(a.value) or pd.isna(a.prev_value): continue
        if a.metric in ('cover_front15','cover_15_lu0'):   # 카드와 같은 단위(순자산 대비 %)
            label='내일 쓸 수 있는 자산' if a.metric=='cover_front15' else '7일 안 확보 자산'
            items+=stat(label,f'{a.prev_value*REDEEM:.1%} → {a.value*REDEEM:.1%}')
            continue
        items+=stat(NAMES.get(a.metric,a.label),fmt(a.prev_value,a.unit)+' → '+fmt(a.value,a.unit))
    if bond:
        items+='<small>점검표의 듀레이션 차이와 추적오차는 각 기준일 직전 250개 관측으로 비교합니다.</small>'
    out+=panel('직전 점검과 비교',tests.prev_asof.iloc[0]+' → '+day,items or '비교 가능한 지표 없음',link(check,'모의 한도 점검표에서 확인'))
    return out+'</div>'

def show(proc,day):
    st.markdown('<style>'+Path(__file__).with_suffix('.css').read_text(encoding='utf8')+'</style>',unsafe_allow_html=True)
    f,t,csv=load(proc,day)
    prev=t.prev_asof.max().replace('-','.')
    st.markdown('<div class="rv head"><div><div class="title">ETF 위험 현황</div><div class="dim">국내 단기자금·채권형 ETF의 위험을 측정하고 주요 변동과 점검 대상을 확인합니다.</div></div></div>',unsafe_allow_html=True)
    a,b,c=st.columns([1,1,2])
    mgr=a.selectbox('운용사',['전체']+sorted(f.manager.unique()),key='ov_manager')
    pool=f if mgr=='전체' else f[f.manager==mgr]
    cat=b.selectbox('상품 유형',['전체']+sorted(pool.sub_category.unique()),key='ov_type_'+mgr)
    if cat!='전체':pool=pool[pool.sub_category==cat]
    opts={'':f'전체 {len(pool)}종',**{i:r.isu_nm+' · '+i for i,r in pool.sort_values('isu_nm').iterrows()}}
    target=st.query_params.get('etf','')
    code=c.selectbox('ETF 검색',list(opts),format_func=opts.get,index=list(opts).index(target) if target in opts else 0,key='ov_etf_'+mgr+cat+target)
    chosen=pool.loc[[code]] if code else pool
    tests=t[t.etf_cd.isin(chosen.index)]
    html='<div class="rv">'
    if code:
        html+='<div class="inline" style="margin:0 0 12px"><b>'+esc(f.at[code,'isu_nm'])+'</b>'+link(href(4,code,'report'),'정기 보고')+'　'+link('?p=0','전체 현황')+'</div>'
    if tests.change.eq('신규 이상').any():
        affected=tests[tests.change.eq('신규 이상')]
        if code:
            html+='<div class="notice">원자료 확인 필요 · '+esc(' / '.join(affected.reason.dropna()))+'</div>'
    html+=detail(code,f,tests,csv,day) if code else overview(chosen,prev)
    html+='</div>'
    st.markdown(html,unsafe_allow_html=True)
    if not code:
        with st.expander('상품별 지표와 상세 화면'):
            st.caption('열 제목을 눌러 정렬하고 상단 ETF 검색에서 개별 상품을 선택하세요. 회색 None은 자료 부족 또는 적용 대상 제외입니다(예: 유동성 지표는 단기자금 실물형만 산출).')
            grid=pd.DataFrame(index=chosen.index)
            grid['상품']=chosen.isu_nm
            grid['VaR 초과 횟수(250개)']=chosen.exc_250.where(chosen.test_days_250>=250)
            grid['집중도 변화(%p)']=chosen.delta*100
            grid['내일 확보(%)']=chosen.avail_front*100
            grid['7일 확보(%)']=chosen.known7*100
            grid['역대 최악 5일 유출(%)']=chosen.obs_worst5d*100
            grid['1년 초과수익률(%p)']=chosen.excess*100
            st.dataframe(grid.round(2),hide_index=True,width='stretch',column_config={'상품':st.column_config.TextColumn(width='medium'),'VaR 초과 횟수(250개)':st.column_config.NumberColumn(format='%d'),'집중도 변화(%p)':st.column_config.NumberColumn(format='%.2f'),'내일 확보(%)':st.column_config.NumberColumn(format='%.2f'),'7일 확보(%)':st.column_config.NumberColumn(format='%.2f'),'역대 최악 5일 유출(%)':st.column_config.NumberColumn(format='%.2f'),'1년 초과수익률(%p)':st.column_config.NumberColumn(format='%.2f')})
