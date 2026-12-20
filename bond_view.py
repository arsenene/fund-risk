"""채권형 ETF 정기 점검 화면: data/processed/monitor/bond_check.csv만 읽는다."""
import pandas as pd
import streamlit as st

from daily_checks import BAD, fmt, read_file, table, REAL

QUESTION = {
    'dur_gap': '운용역이 기초지수보다 금리 위험을 더(덜) 지고 있는가?',
    'excess_250': '기초지수보다 성과가 뒤처지고 있는가?',
    'te_250': '기초지수와 다르게 움직이는 정도가 큰가?',
    'var_exc_250': '손실이 VaR 예상보다 자주 발생하는가? (모형 점검)',
}
ACTION = {
    'dur_gap': '보유종목 만기 구성과 기초지수 대비 듀레이션 운용 범위 확인',
    'excess_250': '부진 원인(듀레이션·종목·보수) 확인, 운용역에 사유 요청',
    'te_250': '기초지수와 다른 종목·만기 비중 확인',
    'var_exc_250': 'VaR 산출 기간·방법 재검토, 위기상황 테스트 병행',
}


def show(card, ctitle, kpis, go_to=None):
    p = REAL / 'bond_check.csv'
    if not p.exists():
        st.info('채권형 점검 CSV가 준비되면 결과가 표시됩니다.')
        return
    s = read_file(p, p.stat().st_mtime_ns).copy()
    st.caption(f"{s.prev_asof.iat[0]} → {s['asof'].iat[0]}  ·  채권형 ETF {s.etf_cd.nunique()}종, 지표마다 직전 250개 관측으로 계산합니다. 모의 한도는 실제 운용 규정과 다릅니다.")
    fund = s[s.metric != 'var_exc_250']
    over = fund[fund.status.eq('초과')]
    kpis([('점검 대상', f'{s.etf_cd.nunique()}종', '상장 중 채권형 ETF', '#266ba9'),
          ('모의 한도 초과', f'{len(over)}건', f'{over.etf_cd.nunique()}개 상품 · 듀레이션·성과·추적오차', '#be4141'),
          ('주의', f'{fund.status.eq("주의").sum()}건', '경보선 이상 한도 이하', '#c27712'),
          ('VaR 모형 점검', f'{s[(s.metric == "var_exc_250") & s.status.isin(["주의", "초과"])].etf_cd.nunique()}종', '최근 250일 초과 5회 이상', '#365477')])
    with card():
        ctitle('점검 항목과 모의 한도', '각 지표가 어떤 질문에 답하는지와 초과 시 확인할 내용입니다.')
        cfg = s.drop_duplicates('metric')
        table(pd.DataFrame({'점검 지표': cfg.label, '확인하려는 것': cfg.metric.map(QUESTION),
                            '경보선': [fmt(v, u) if u != 'count' else f'{int(v)}회' for v, u in zip(cfg.warn, cfg.unit)],
                            '모의 한도': [fmt(v, u) if u != 'count' else f'{int(v)}회' for v, u in zip(cfg.limit, cfg.unit)],
                            '초과 시 조치': cfg.metric.map(ACTION)}))
    with card():
        ctitle('상품별 점검 결과', '듀레이션 차이·초과수익률·추적오차는 총수익지수 추종 상품만 성과 지표를 판정합니다. 듀레이션 차이는 절댓값으로 판정합니다.')
        flagged = s[s.status.isin(['초과', '주의'])]
        order = {'초과': 0, '주의': 1}
        rank = flagged.assign(o=flagged.status.map(order)).groupby('isu_nm').o.min()
        names = list(rank.sort_values().index) + sorted(set(s.isu_nm) - set(rank.index))
        default = 'KODEX 국고채30년액티브' if 'KODEX 국고채30년액티브' in names else names[0]
        mode = st.radio('표시 범위', ['초과·주의', '직전 대비 변화', '전체'], horizontal=True, key='bond_mode')
        x = {'초과·주의': flagged, '직전 대비 변화': s[~s.change.isin(['유지', '비교불가'])]}.get(mode, s)
        if mode == '직전 대비 변화' and x.empty:
            st.caption('직전 기준일 대비 판정이 바뀐 지표가 없습니다.')
        x = x.assign(o=x.status.map(order).fillna(9)).sort_values(['o', 'metric', 'isu_nm'])
        disp = pd.DataFrame({'상품': x.isu_nm, '점검 지표': x.label, '현재 판정': x.status, '변화': x.change,
                             '직전': [fmt(v, u) if u != 'count' else ('—' if pd.isna(v) else f'{int(v)}회') for v, u in zip(x.prev_value, x.unit)],
                             '현재': [fmt(v, u) if u != 'count' else ('—' if pd.isna(v) else f'{int(v)}회') for v, u in zip(x.value, x.unit)]})
        table(disp, ['현재 판정', '변화'])
        name = st.selectbox('상품 상세', names, index=names.index(default), key='bond_detail')
        r = s[s.isu_nm == name]
        hit = r[r.status.isin(['초과', '주의']) & r.metric.ne('var_exc_250')]
        dur = r[r.metric == 'dur_gap']
        if len(dur) and isinstance(dur.reason.iat[0], str):
            st.write(f'**{name}** · 실증 듀레이션 {dur.reason.iat[0]}')
        if len(hit):
            st.warning('점검 의견: ' + ' / '.join(f'{h.label} {h.status}({fmt(h.value, h.unit)})' for h in hit.itertuples())
                       + '. 확인 요청: ' + '; '.join(dict.fromkeys(ACTION[m] for m in hit.metric)) + '.')
            if set(hit.metric) >= {'dur_gap', 'excess_250'}:
                st.info('기초지수보다 금리 민감도가 큰 상태에서 금리가 오른 기간에 성과가 뒤처졌습니다. 위험을 더 진 결과가 성과로 나타난 사례로, 듀레이션 운용 범위가 의도된 것인지 확인할 대상입니다.')
        else:
            st.success('상품 지표는 모두 모의 한도 이내입니다.')
        na = r[r.status.isin(BAD + ['해당없음'])]
        if len(na):
            st.caption(' · '.join(f'{v.label}: {v.reason}' for v in na.itertuples() if isinstance(v.reason, str)))
    st.info('듀레이션은 ETF 총수익률과 기초지수 수익률을 같은 기간 국고 3·5·10년 평균 금리 변화에 각각 회귀해 구한 실증값이라, 보유종목으로 계산한 듀레이션과 다를 수 있습니다. VaR 초과 횟수는 상품의 문제가 아니라 VaR 모형이 위험을 낮게 잡는지 점검하는 신호입니다.')
