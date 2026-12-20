import pandas as pd
import plotly.graph_objects as go
import streamlit as st

def pct(v, sign=False, unit='%'):
    if pd.isna(v):
        return '—'
    v = 0.0 if abs(v) < 5e-5 else v
    return f'{v * 100:+.2f}{unit}' if sign else f'{v * 100:.2f}{unit}'


GROUP = {'CD금리': '금리연동형', 'KOFR': '금리연동형', '단기채': '단기채형', '머니마켓': '머니마켓형'}
PERIODS = ['최근 1년(2025.12.18~2026.12.17)', '2022 신용경색(2022.09~11)']


@st.cache_data(show_spinner=False)
def read(path, stamp):
    return pd.read_csv(path, dtype={'isu_cd': str})


def show(proc, card, ctitle, kpis, style, chart):
    def csv(name):
        p = proc / name
        return read(p, p.stat().st_mtime_ns)

    view = st.radio('성과분석 보기', ['기초지수 대비 성과', '성과요인 분해'], horizontal=True,
                    index=int(st.query_params.get('mode') == 'attrib'), label_visibility='collapsed')
    if view == '기초지수 대비 성과':
        bench(csv, card, ctitle, kpis, style, chart)
    else:
        attrib(csv, card, ctitle, kpis, style, chart)


def bench(csv, card, ctitle, kpis, style, chart):
    s = csv('bench_summary.csv').copy()
    s['group'] = s.sub_category.map(GROUP).fillna('채권형')
    period = st.radio('기간', PERIODS, horizontal=True, key='bench_period')
    p = s[s.period == period]
    tr = p[p.idx_type == '총수익']
    opts = tr.sort_values('aum_last', ascending=False).set_index('isu_cd').isu_nm.to_dict()
    if not opts:
        return
    target = st.query_params.get('etf', '')
    if target and target not in opts:
        st.caption('선택한 상품은 이 기간 총수익지수 비교 대상에 없어 다른 상품을 표시합니다.')
    first = target if target in opts else '273130'
    code = st.selectbox('ETF', list(opts), format_func=opts.get, key='bench_etf' + (target if target in opts else ''),
                        index=list(opts).index(first) if first in opts else 0)
    row = tr[tr.isu_cd == code].iloc[0]
    st.session_state['perf_selected']=code
    kpis([('ETF 총수익률',pct(row.ret_tot),'분배금 재투자 추정','#266ba9'),
          ('기초지수',pct(row.ret_idx),'총수익지수','#306788'),
          ('초과수익률',pct(row.excess,True,'%p'),'보수 차감 후','#266ba9'),
          ('추적오차',pct(row.te),'주간 수익률 차이 · 연율','#306788')])
    with card():
        ctitle('누적 수익률',row.idx_nm)
        show_nav=st.checkbox('분배금 조정 전 NAV와 분배락 추정일 표시')
        a, b = ('2022-09-01', '2022-11-30') if period.startswith('2022') else ('2025-12-18', '2026-12-17')
        d = csv('bench_daily.csv')
        x = d[(d.isu_cd == code) & d.bas_dd.between(a, b)].sort_values('bas_dd')
        fig = go.Figure()
        for col, label, color, dash in [('r_tot', '총수익(추정)', '#21589c', 'solid'), ('r_idx', '기초지수', '#c27712', 'dot'),
                                        ('r_nav', 'NAV(분배락 미반영)', '#939ba6', 'solid')]:
            if col=='r_nav' and not show_nav:continue
            fig.add_scatter(x=x.bas_dd, y=(1 + x[col]).cumprod() - 1, name=label, mode='lines',
                            line=dict(color=color, width=2, dash=dash), hovertemplate='%{y:.2%}<extra>' + label + '</extra>')
        dd = x[x.dist.astype(bool)]
        if show_nav and len(dd):
            fig.add_scatter(x=dd.bas_dd, y=((1 + x.r_nav).cumprod() - 1)[dd.index], mode='markers', name='분배락일',
                            marker=dict(color='#be4141', size=8), hovertemplate='%{x}<extra>분배락일</extra>')
        style(fig, 340, y_fmt='.1%')
        fig.update_layout(hovermode='x unified', legend=dict(y=-.17), margin=dict(b=75))
        chart(fig)
        st.caption(f'최대낙폭 {row.mdd:.2%} · 기초지수 {row.mdd_idx:.2%}')
    with st.expander('상품군별 중앙값과 분배락 검증'):
        ctitle('상품군별 기초지수 대비 성과',
               '총수익률은 분배금을 되돌려 넣은 추정치입니다. 총수익지수 추종 상품만 집계하며, 가격지수 추종 상품은 이자·분배금 차이로 초과수익률이 커 보이므로 뺐습니다.')
        rows = []
        for g in ['머니마켓형', '금리연동형', '단기채형', '채권형']:
            a = tr[tr.group == g]
            if not len(a):
                continue
            rows.append([g, len(a), pct(a.ret_tot.median()), pct(a.ret_idx.median()), pct(a.excess.median(), True, '%p'),
                         pct(a.te.median()), pct(a.mdd.median()), pct(a.vol.median())])
        st.dataframe(pd.DataFrame(rows, columns=['상품군', '상품 수', '총수익률', '기초지수', '초과수익률', '추적오차', '최대낙폭', '변동성']),
                     hide_index=True, width='stretch')
        st.caption('모두 중앙값이며, 초과수익률은 보수 차감 후 값입니다.')
        st.caption(f'분배락 추정 교차 확인: 금리 모형 추정 {int(tr.dist_model_days.sum())}건 중 {int(tr.dist_both.sum())}건이 기초지수 비교에서도 탐지, 기초지수 비교에서만 {int(tr.dist_days.sum()-tr.dist_both.sum())}건 추가'
                   f'{f" · 나머지 {int(tr.dist_model_days.sum()-tr.dist_both.sum())}건은 지수도 함께 떨어진 날이라 모형 오판으로 봅니다" if tr.dist_model_days.sum()>tr.dist_both.sum() else ""}')
    with st.expander('전체 상품 성과 비교'):
        ctitle('상품별 성과 표', '열 이름을 눌러 정렬할 수 있습니다. 샤프지수는 같은 기간 CD91 평균을 무위험 수익률로 썼습니다.')
        show_all = st.toggle('가격지수·유형 미표시 지수 추종 상품도 보기', value=False)
        t = (p if show_all else tr).sort_values('aum_last', ascending=False)
        out = pd.DataFrame({'상품': t.isu_nm, '상품군': t.group, '기초지수': t.idx_nm, '지수 유형': t.idx_type,
                            '총수익률(%)': t.ret_tot * 100, '기초지수 수익률(%)': t.ret_idx * 100, '초과수익률(%p)': t.excess * 100,
                            '추적오차(%)': t.te * 100, '정보비율': t.ir, '샤프지수': t.sharpe, '최대낙폭(%)': t.mdd * 100, '분배락일': t.dist_days})
        st.dataframe(out, hide_index=True, width='stretch', height=360,
                     column_config={c: st.column_config.NumberColumn(format='%.2f') for c in out.columns[4:11]})


def attrib(csv, card, ctitle, kpis, style, chart):
    pe = csv('attrib_periods.csv').copy()
    pe['group'] = pe.sub_category.map(GROUP).fillna('채권형')
    period = st.radio('기간', PERIODS, horizontal=True, key='attr_period')
    p = pe[pe.period == period].copy()
    p['pre'] = p.ret_sum - p.dist
    t=p.sort_values('aum_last',ascending=False)
    opts=t.set_index('isu_cd').isu_nm.to_dict()
    if not opts:
        st.info('선택 기간의 분석 결과가 없습니다.')
        return
    target=st.session_state.get('perf_selected') or st.query_params.get('etf','273130')
    if target not in opts:st.caption('선택 상품의 요인 분해 자료가 없어 다른 상품을 표시합니다.')
    code=st.selectbox('ETF',list(opts),format_func=opts.get,key='attr_etf',index=list(opts).index(target) if target in opts else 0)
    row=t[t.isu_cd==code].iloc[0]
    def pp(x):return pct(x,True,'%p')
    kpis([('캐리 추정',pp(row.carry),'회귀 절편','#306788'),('금리',pp(row.rate),'금리 변동 기여','#266ba9'),
          ('신용스프레드','—' if row.gov_only else pp(row.spread),'국공채형 제외','#306788'),('잔차',pp(row.resid),'모형 미설명분','#526078')])
    st.caption(f'분배 전 수익률 {pct(row.pre)} · 일별 기여도의 단순 합계로 복리 총수익률과 다릅니다.')
    with card():
        ctitle('월별 요인 기여', '막대는 요인별 기여, 선은 분배 전 월 수익률입니다.')
        m = csv('attrib_monthly.csv')
        m = m[m.isu_cd == code].sort_values('month')
        if period.startswith('2022'):
            m=m[m.month.between('2022-09','2022-11')]
        else:
            m=m[m.month.between('2026-01','2026-12')]
            st.caption('월별 그래프는 2026년 1월~12월 17일입니다. 기간 합계에 포함된 2025년 12월 일부는 제외했습니다.')
        fig = go.Figure()
        for col, label, color in [('carry', '캐리', '#68a99d'), ('rate', '금리', '#21589c'), ('spread', '스프레드', '#c27712'), ('resid', '잔차', '#b8c0cc')]:
            fig.add_bar(x=m.month, y=m[col], name=label, marker_color=color, hovertemplate='%{y:.2%}<extra>' + label + '</extra>')
        fig.add_scatter(x=m.month, y=m.ret - m.dist_ret, name='분배 전 수익률', mode='lines+markers',
                        line=dict(color='#1b2b3c', width=2), hovertemplate='%{y:.2%}<extra>분배 전 수익률</extra>')
        style(fig, 340, y_fmt='.1%')
        fig.update_layout(barmode='relative', hovermode='x unified', legend=dict(y=-.17), margin=dict(b=75))
        chart(fig)
    st.caption('NAV 수익률을 금리·스프레드 변화에 회귀해 나눈 추정치입니다(보유종목 단위 귀속 아님).')
    with st.expander('전체 상품 요인 분해'):
        ctitle('상품별 요인 분해',
               '분배 전 수익률 = 캐리(회귀 절편) + 금리 + 스프레드 + 잔차. 국공채형은 스프레드 요인을 두지 않습니다(—). 잔차 비중은 모형이 설명하지 못한 정도입니다.')
        t = p.sort_values('aum_last', ascending=False)
        out = pd.DataFrame({'상품': t.isu_nm, '상품군': t.group, '분배 전 수익률(%)': t.pre * 100, '캐리(%)': t.carry * 100,
                            '금리(%)': t.rate * 100, '스프레드(%)': (t.spread * 100).where(~t.gov_only.astype(bool)),
                            '잔차(%)': t.resid * 100, '잔차 비중(%)': t.resid_abs_share * 100})
        st.dataframe(out, hide_index=True, width='stretch', height=360,
                     column_config={c: st.column_config.NumberColumn(format='%.2f') for c in out.columns[2:]})
