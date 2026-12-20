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
    kpis([('비교 상품', f'{len(p)}종', f'총수익지수 추종 {len(tr)}종', '#266ba9'),
          ('초과수익률 중앙값', f'{tr.excess.median():+.2%}', '총수익지수 추종 상품 · 보수 포함', '#306788'),
          ('추적오차 중앙값', f'{tr.te.median():.2%}', '연율 · 주간 수익률 차이', '#c27712'),
          ('지수보다 0.3%p 넘게 부진', f'{int((tr.excess < -0.003).sum())}종', '총수익지수 추종 상품', '#be4141')])
    with card():
        ctitle('상품군별 기초지수 대비 성과',
               '총수익률은 분배금을 되돌려 넣은 추정치입니다. 총수익지수 추종 상품만 집계하며, 가격지수 추종 상품은 이자·분배금 차이로 초과수익률이 커 보이므로 뺐습니다.')
        rows = []
        for g in ['머니마켓형', '금리연동형', '단기채형', '채권형']:
            a = tr[tr.group == g]
            if not len(a):
                continue
            rows.append([g, len(a), pct(a.ret_tot.median()), pct(a.ret_idx.median()), pct(a.excess.median(), True, '%p'),
                         pct(a.te.median()), pct(a.mdd.median()), pct(a.vol.median()), int((a.excess < -0.003).sum())])
        st.dataframe(pd.DataFrame(rows, columns=['상품군', '상품 수', '총수익률', '기초지수', '초과수익률', '추적오차', '최대낙폭', '변동성', '0.3%p 넘게 부진']),
                     hide_index=True, width='stretch')
        st.caption('모두 중앙값입니다. 초과수익률은 보수 차감 후 값이라 0보다 약간 낮은 것이 보통입니다. 머니마켓형이 지수보다 높은 이유는 지수 산출 방식을 확인해야 합니다. 추적오차는 주간 수익률 차이의 표준편차를 연율화한 값입니다.')
    with card():
        ctitle('상품별 성과 표', '열 이름을 눌러 정렬할 수 있습니다. 샤프지수는 같은 기간 CD91 평균을 무위험 수익률로 썼습니다.')
        show_all = st.toggle('가격지수·유형 미표시 지수 추종 상품도 보기', value=False)
        t = (p if show_all else tr).sort_values('aum_last', ascending=False)
        out = pd.DataFrame({'상품': t.isu_nm, '상품군': t.group, '기초지수': t.idx_nm, '지수 유형': t.idx_type,
                            '총수익률(%)': t.ret_tot * 100, '기초지수 수익률(%)': t.ret_idx * 100, '초과수익률(%p)': t.excess * 100,
                            '추적오차(%)': t.te * 100, '정보비율': t.ir, '샤프지수': t.sharpe, '최대낙폭(%)': t.mdd * 100, '분배락일': t.dist_days})
        st.dataframe(out, hide_index=True, width='stretch', height=360,
                     column_config={c: st.column_config.NumberColumn(format='%.2f') for c in out.columns[4:11]})
    with card():
        ctitle('상품별 누적 수익률', '분배금을 되돌려 넣은 총수익(추정)과 기초지수, 분배락을 반영하지 않은 NAV를 비교합니다.')
        opts = tr.sort_values('aum_last', ascending=False).set_index('isu_cd').isu_nm.to_dict()
        if not opts:
            return
        code = st.selectbox('ETF', list(opts), format_func=opts.get, key='bench_etf',
                            index=list(opts).index('273130') if '273130' in opts else 0)
        row = tr[tr.isu_cd == code].iloc[0]
        a, b = ('2022-09-01', '2022-11-30') if period.startswith('2022') else ('2025-12-18', '2026-12-17')
        d = csv('bench_daily.csv')
        x = d[(d.isu_cd == code) & d.bas_dd.between(a, b)].sort_values('bas_dd')
        fig = go.Figure()
        for col, label, color, dash in [('r_tot', '총수익(추정)', '#21589c', 'solid'), ('r_idx', '기초지수', '#c27712', 'dot'),
                                        ('r_nav', 'NAV(분배락 미반영)', '#939ba6', 'solid')]:
            fig.add_scatter(x=x.bas_dd, y=(1 + x[col]).cumprod() - 1, name=label, mode='lines',
                            line=dict(color=color, width=2, dash=dash), hovertemplate='%{y:.2%}<extra>' + label + '</extra>')
        dd = x[x.dist.astype(bool)]
        if len(dd):
            fig.add_scatter(x=dd.bas_dd, y=((1 + x.r_nav).cumprod() - 1)[dd.index], mode='markers', name='분배락일',
                            marker=dict(color='#be4141', size=8), hovertemplate='%{x}<extra>분배락일</extra>')
        style(fig, 340, y_fmt='.1%')
        fig.update_layout(hovermode='x unified', legend=dict(y=-.17), margin=dict(b=75))
        chart(fig)
        st.write(f"**{row.idx_nm}** 대비 초과수익률 {row.excess:+.2%} · 추적오차 {row.te:.2%} · 최대낙폭 {row.mdd:.2%}(지수 {row.mdd_idx:.2%}) · 분배락일 {int(row.dist_days)}일")
    st.info(f'KRX가 공시하는 기초지수 종가와 NAV를 비교했습니다. 분배금 원자료가 없어, 총수익지수 추종 상품은 NAV가 지수보다 0.1% 넘게, 그리고 평소 추적 차이(직전 120일)의 6배 넘게 떨어진 날을 분배락일로 보고 그날 수익률을 지수 수익률로 바꿨습니다. '
            f'이 기간 VaR 분석의 금리 모형이 추정한 분배락 {int(tr.dist_model_days.sum())}건(상품×일) 중 {int(tr.dist_both.sum())}건이 기초지수 비교에서도 탐지됐고{f"(나머지 {int(tr.dist_model_days.sum()-tr.dist_both.sum())}건은 기초지수도 함께 떨어진 날이어서, 금리 모형이 실제 손실을 분배락으로 잘못 뺀 것으로 봅니다)" if tr.dist_model_days.sum()>tr.dist_both.sum() else ""}, 기초지수 비교에서만 {int(tr.dist_days.sum()-tr.dist_both.sum())}건이 추가로 탐지됐습니다. 두 방법 모두 추정이며 실제 분배금 공시와 대조한 것은 아닙니다.')


def attrib(csv, card, ctitle, kpis, style, chart):
    pe = csv('attrib_periods.csv').copy()
    pe['group'] = pe.sub_category.map(GROUP).fillna('채권형')
    period = st.radio('기간', ['2022 신용경색(2022.09~11)', '최근 1년(2025.12.18~2026.12.17)'], horizontal=True, key='attr_period')
    p = pe[pe.period == period].copy()
    p['pre'] = p.ret_sum - p.dist
    credit = p[(p.group == '채권형') & ~p.gov_only]
    gov = p[(p.group == '채권형') & p.gov_only]
    kpis([('분해 상품', f'{len(p)}종', '직전 250일 민감도 · 200일 이상', '#266ba9'),
          ('크레딧 채권형 스프레드 효과', f'{credit.spread.median():+.2%}', f'{len(credit)}종 중앙값', '#be4141'),
          ('크레딧 채권형 금리 효과', f'{credit.rate.median():+.2%}', f'{len(credit)}종 중앙값', '#c27712'),
          ('국공채형 분배 전 수익률', f'{gov.pre.median():+.2%}', f'{len(gov)}종 중앙값', '#306788')])
    with card():
        ctitle('상품별 요인 분해',
               '분배 전 수익률 = 캐리(회귀 절편) + 금리 + 스프레드 + 잔차. 국공채형은 스프레드 요인을 두지 않습니다(—). 잔차 비중은 모형이 설명하지 못한 정도입니다.')
        t = p.sort_values('aum_last', ascending=False)
        out = pd.DataFrame({'상품': t.isu_nm, '상품군': t.group, '분배 전 수익률(%)': t.pre * 100, '캐리(%)': t.carry * 100,
                            '금리(%)': t.rate * 100, '스프레드(%)': (t.spread * 100).where(~t.gov_only.astype(bool)),
                            '잔차(%)': t.resid * 100, '잔차 비중(%)': t.resid_abs_share * 100})
        st.dataframe(out, hide_index=True, width='stretch', height=360,
                     column_config={c: st.column_config.NumberColumn(format='%.2f') for c in out.columns[2:]})
        st.caption('스프레드가 None인 상품은 국공채형이라 스프레드 요인을 두지 않은 상품입니다.')
    with card():
        ctitle('월별 요인 기여', '막대는 요인별 기여, 선은 분배 전 월 수익률입니다.')
        opts = t.set_index('isu_cd').isu_nm.to_dict()
        code = st.selectbox('ETF', list(opts), format_func=opts.get, key='attr_etf',
                            index=list(opts).index('273130') if '273130' in opts else 0)
        m = csv('attrib_monthly.csv')
        m = m[m.isu_cd == code].sort_values('month')
        m = m[m.month >= ('2022-01' if period.startswith('2022') else '2025-06')]
        if period.startswith('2022'):
            m = m[m.month <= '2023-03']
        fig = go.Figure()
        for col, label, color in [('carry', '캐리', '#68a99d'), ('rate', '금리', '#21589c'), ('spread', '스프레드', '#c27712'), ('resid', '잔차', '#b8c0cc')]:
            fig.add_bar(x=m.month, y=m[col], name=label, marker_color=color, hovertemplate='%{y:.2%}<extra>' + label + '</extra>')
        fig.add_scatter(x=m.month, y=m.ret - m.dist_ret, name='분배 전 수익률', mode='lines+markers',
                        line=dict(color='#1b2b3c', width=2), hovertemplate='%{y:.2%}<extra>분배 전 수익률</extra>')
        style(fig, 340, y_fmt='.1%')
        fig.update_layout(barmode='relative', hovermode='x unified', legend=dict(y=-.17), margin=dict(b=75))
        chart(fig)
    st.info('NAV 수익률을 금리·스프레드 변화에 회귀해 나눈 추정치입니다(보유종목 단위 귀속 아님). 캐리는 회귀 절편 기반 추정치라 실제 이자수익과 같지 않고, 잔차를 종목선택 효과로 해석하지 않습니다. 분배락일은 따로 뺐습니다.')
