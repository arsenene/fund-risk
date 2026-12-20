"""Credit concentration from published basket weights, without inferred ratings."""
import pandas as pd
import streamlit as st
from daily_checks import data, fmt
from overview import load, money

def pick(label, names, target, key):
    codes=list(names)
    return st.selectbox(label,codes,index=codes.index(target) if target in names else 0,
                        format_func=names.get,key=key)

def show_table(frame):
    st.dataframe(frame,hide_index=True,width='stretch',height=min(360,40+35*len(frame)))

def holdings(h,code,issuer):
    z=h[(h.etf_cd==code)&(h.issuer==issuer)&(h.w_now>0)&h.type.isin(['CD','CP','전단채','회사채','금융채'])]
    if z.empty:
        st.caption('이 상품은 발행사 합계만 제공합니다. 개별 종목 상세는 단기자금 ETF에 한정됩니다.')
        return
    z=z.sort_values('w_now',ascending=False)
    show_table(pd.DataFrame({'편입종목':z.compst_nm,'종류':z.type,'순자산 비중':z.w_now.map(fmt),
        '잔존일':z.days.map(lambda v:'미확인' if pd.isna(v) else f'{v:.0f}일'),'표준코드':z.compst_cd}))

def show(proc,day,kpis):
    funds,tests,csv=load(proc,day)
    prev=tests.prev_asof.max()
    h,=data(['check_holdings'])
    target=st.query_params.get('etf','')
    swap=tests[tests.metric=='swap_top1'].set_index('etf_cd')
    labels=['ETF별 집중도','발행사별 조회','스왑 거래상대방']
    view=st.radio('조회 기준',labels,index=2 if target in swap.index or st.query_params.get('mode')=='swap' else 0,
                  horizontal=True,label_visibility='collapsed')
    st.caption(f'{prev} → {day} · 공시 구성종목 기준입니다. 신용등급과 부도 가능성은 평가하지 않습니다.')
    if view==labels[2]:
        a=swap.sort_values('value',ascending=False)
        code=pick('합성 ETF',a.isu_nm.to_dict(),target,'credit_swap')
        r=a.loc[code]
        z=h[(h.etf_cd==code)&(h.type=='스왑')&(h.w_now>0)].copy()
        z['name']=z.compst_nm.str.extract(r'스왑\(([^)]+)\)',expand=False)
        if pd.isna(r.value) or z.empty or z.name.isna().any():
            st.info('계약 상대방을 식별할 수 없어 집중도를 표시하지 않습니다.')
        else:
            by=z.groupby('name').w_now.sum().sort_values(ascending=False)
            st.write(f'최대 거래상대방 **{by.index[0]} · {fmt(by.iloc[0])}**')
            show_table(pd.DataFrame({'거래상대방':by.index,'순자산 대비 계약 비중':by.map(fmt)}))
        st.caption('계약 비중은 담보와 상계 약정을 반영한 순노출액과 다릅니다.')
        with st.expander('합성 ETF 비교'):
            show_table(pd.DataFrame({'ETF':a.isu_nm,'최대 상대방 비중':a.value.map(fmt),'직전':a.prev_value.map(fmt)}))
        return
    def weights(date):
        x=csv('exposure_issuers_'+date)
        return x[x.etf_cd.isin(funds.index)&(x.w>0)].groupby(['etf_cd','issuer']).w.sum()
    a=csv('exposure_'+day).set_index('etf_cd')
    prior=csv('exposure_'+prev).set_index('etf_cd')
    x=weights(day).rename('now').to_frame().join(weights(prev).rename('before')).reset_index()
    x.loc[x.etf_cd.isin(prior.index)&x.before.isna(),'before']=0
    x['diff']=x['now']-x.before
    x['amount']=x['now']*x.etf_cd.map(a.net_asset)
    x['name']=x.etf_cd.map(funds.isu_nm)
    st.caption('신용물의 순자산 대비 비중입니다. 공시 명칭별로 집계해 같은 회사가 나뉠 수 있으며 유동화증권의 신용보강기관은 반영하지 않았습니다.')
    if view==labels[1]:
        names=sorted(x.issuer.unique())
        issuer=st.selectbox('발행사명 검색',names,index=names.index('한국투자증권') if '한국투자증권' in names else 0)
        z=x[x.issuer==issuer].sort_values('amount',ascending=False)
        st.write(f'편입 ETF **{len(z)}종** · 추정 편입금액 합계 **{money(z.amount.sum())}**')
        st.caption('공시 비중 × 해당 ETF 순자산의 합계입니다. 여러 운용사의 상품이 포함됩니다.')
        show_table(pd.DataFrame({'ETF':z.name,'추정 편입금액':z.amount.map(money),'현재':z['now'].map(fmt),
                        '직전':z.before.map(fmt),'증감':z['diff'].map(lambda v:fmt(v,sign=True))}))
        code=pick('편입종목을 확인할 ETF',z.set_index('etf_cd')['name'].to_dict(),target,'credit_reverse_'+issuer)
    else:
        pool=funds.loc[funds.index.isin(x.etf_cd)].sort_values('aum',ascending=False)
        if target and target not in pool.index:st.info('선택한 ETF의 발행사 내역이 없어 다른 상품을 표시합니다.')
        code=pick('ETF',pool.isu_nm.to_dict(),target,'credit_fund')
        z=x[x.etf_cd==code].sort_values('now',ascending=False)
        group=pool.at[code,'sub_category']
        peers=pool.index[pool.sub_category==group]
        median=a.loc[peers,'issuer_top5'].median()
        before=prior.issuer_top5.get(code)
        delta=a.at[code,'issuer_top5']-before if pd.notna(before) else None
        kpis([('최대 발행사',fmt(z.iloc[0]['now']),'신용물 기준','#266ba9'),
              ('상위 5개 합계',fmt(a.at[code,'issuer_top5']),'순자산 대비','#087469'),
              ('직전 대비',fmt(delta,sign=True),'상위 5개 합계','#365477'),
              ('동종 중앙값',fmt(median),f'{group} · 집계 가능 {len(peers)}종','#365477')])
        if funds.at[code,'data_issue']:st.warning('원자료 확인이 필요한 상품입니다. 비중 해석에 유의하세요.')
        show_table(pd.DataFrame({'발행사':z.issuer,'현재':z['now'].map(fmt),'직전':z.before.map(fmt),
                        '증감':z['diff'].map(lambda v:fmt(v,sign=True)),'추정 편입금액':z.amount.map(money)}))
        issuer=st.selectbox('편입종목을 확인할 발행사',z.issuer.tolist(),key='credit_detail_'+code)
    holdings(h,code,issuer)
