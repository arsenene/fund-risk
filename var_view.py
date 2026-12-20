from pathlib import Path
import pandas as pd
import streamlit as st
import plotly.graph_objects as go

@st.cache_data(show_spinner=False)
def read(path,stamp):
    return pd.read_csv(path,dtype={'isu_cd':str})

def show(proc,card,ctitle,kpis,style,chart):
    def csv(name):
        p=proc/name
        return read(p,p.stat().st_mtime_ns)
    v=csv('var_summary.csv').copy()
    daily=csv('var_daily.csv')
    v['group']=v.sub_category.fillna('채권형').replace({'CD금리':'금리연동형','KOFR':'금리연동형','단기채':'단기채형','머니마켓':'머니마켓형'})
    active=v[v.last_date>='2026-12-15']
    vb=v[v.group=='채권형']
    rate=vb.exc_all.sum()/vb.test_days.sum()
    short=active.zone_250.eq('관측 부족')
    yellow=active.zone_250.eq('황색')
    red=active.zone_250.eq('적색')
    l,r=st.columns([1,2])
    target=st.query_params.get('etf','')
    target=target if target in set(v.isu_cd) else ''
    group=l.selectbox('상품군',['전체']+list(dict.fromkeys(v.group)))
    choices=v if group=='전체' else v[v.group==group]
    opts=choices.set_index('isu_cd').isu_nm.to_dict()
    first=target if target in opts else '439870'   # 채권형 대표 상품으로 시작
    code=r.selectbox('ETF',list(opts),format_func=opts.get,index=list(opts).index(first) if first in opts else 0,key='var_'+group+target)
    row=choices[choices.isu_cd==code].iloc[0]
    from overview import money
    d=csv('duration.csv')
    t=d[d.isu_cd==code]
    dur=t.dur_level.iloc[0] if len(t) else None
    dv=money(dur*t.aum_last.iloc[0]*1e-4) if pd.notna(dur) else '—'
    aum=t.aum_last.iloc[0] if len(t) else None
    var_amt=f'약 {money(row.var99_last*aum)} · ' if aum and pd.notna(aum) and row.var99_last>0 else ''
    kpis([('1일 99% VaR',f'{row.var99_last:.3%}',var_amt+row.last_date,'#266ba9'),
          ('CVaR',f'{row.cvar99_last:.3%}','250일 중 최악 3일 평균 · 하루에 크게 흔들림','#306788'),
          ('실증 듀레이션',f'{dur:.2f}년' if pd.notna(dur) else '—','NAV 회귀 추정','#266ba9'),
          ('DV01',dv,'금리 1bp 상승 시 추정 손실','#306788')])
    r2=t.r2_level.iloc[0] if len(t) else float('nan')
    if row.var99_last<0.0005 or (pd.notna(r2) and r2<0.3):
        st.markdown(f'<div style="color:#914714;background:#fff3df;padding:12px 16px;border-radius:8px;font-size:14px;margin:6px 0 10px">이 상품은 가격 변동이 작아 VaR·듀레이션으로는 위험이 잘 드러나지 않습니다'
                    f'(VaR {row.var99_last:.3%}'+(f', 금리 설명력 R² {r2:.2f}' if pd.notna(r2) else '')+'). '
                    f'단기자금형은 <a href="?p=1&etf={code}" target="_self">유동성위험</a>과 <a href="?p=7&etf={code}" target="_self">신용위험</a> 화면이 더 적합합니다.</div>',unsafe_allow_html=True)
    st.caption('직전 250개 유효 수익률 기준입니다. VaR의 하한은 0이며 손실 가능성은 남아 있습니다. CVaR는 최악 3일 평균으로 표본이 작습니다.')
    if pd.notna(dur):
        st.caption(f'금리 민감도 추정 기간 2025.01~2026.12.17 · 설명력 R² {t.r2_level.iloc[0]:.2f} · 설명력이 낮으면 듀레이션과 DV01은 참고값입니다.')
    with card():
        ctitle('상품별 백테스트','점은 하루 수익률, 파란 선은 그날의 VaR 손실선입니다. 선 아래로 떨어진 빨간 점이 VaR 초과일입니다. 분배락 추정일은 제외합니다.')
        n,days=int(row.exc_250),int(row.test_days_250)
        expect=days*0.01
        if days<250:msg='검증 관측이 250일 미만이라 판정하지 않습니다.'
        elif n>=10:msg='모형이 손실 위험을 크게 작게 보고 있을 가능성이 높습니다(적색, 10회 이상).'
        elif n>=5:msg='모형이 손실 위험을 작게 보고 있을 가능성이 있습니다(황색, 5~9회).'
        else:msg='기대 범위 안입니다(녹색, 4회 이하).'
        st.write(f'최근 {days}일 중 손실이 VaR를 넘은 날 **{n}일** (정상이면 약 {expect:.1f}일) → {msg}')
        st.caption('녹색·황색·적색은 바젤 백테스트 신호등 기준을 빌린 모의 판정입니다.')
        x=daily[daily.isu_cd==code].sort_values('bas_dd')
        period=st.radio('차트 구간',['최근 250개 관측','2022년 9~11월(레고랜드 신용경색)','2022년 이후'],horizontal=True)
        if period.startswith('최근'):x=x.tail(250)
        elif '9~11월' in period:x=x[x.bas_dd.between('2022-09-01','2022-11-30')]
        if x.empty:st.info('선택 구간에 제공된 일별 검증 자료가 없습니다.')
        else:
            fig=go.Figure()
            for mask,label,col,size in [(~x.exc&~x.dist,'일간 수익률','#68a99d',4),(x.dist,'분배락일(제외)','#939ba6',7),(x.exc,'VaR 초과일','#cc3939',8)]:
                y=x[mask]
                fig.add_scatter(x=y.bas_dd,y=y.ret,mode='markers',name=label,marker=dict(color=col,size=size),hovertemplate='%{y:.3%}<extra>'+label+'</extra>')
            fig.add_scatter(x=x.bas_dd,y=-x.var99.where(~x.dist),name='VaR 손실선',mode='lines',line=dict(color='#21589c',width=2),hovertemplate='%{y:.3%}<extra>VaR 손실선</extra>')
            fig.add_scatter(x=x.bas_dd,y=-x.cvar99.where(~x.dist),name='CVaR 손실선',mode='lines',line=dict(color='#7a4fa3',width=2,dash='dot'),hovertemplate='%{y:.3%}<extra>CVaR 손실선</extra>')
            style(fig,360,y_fmt='.2%')
            fig.update_layout(hovermode='x unified',legend=dict(y=-.17),margin=dict(b=75))
            chart(fig)
            st.caption(f'{x.bas_dd.min()} ~ {x.bas_dd.max()} · 검증 {int((~x.dist).sum())}일 · VaR 초과 {int(x.exc.sum())}일 · 분배락 제외 {int(x.dist.sum())}일')
    with st.expander('상품군 비교 및 분배락 검증'):
        st.caption(f'선택 상품의 분배락 추정일 포함 VaR {row.var99_last_noexcl:.3%} · 최근 관측 상품 중 황색 {yellow.sum()}종(5~9회), 적색 {red.sum()}종(10회 이상), 250일 미만 {short.sum()}종은 판정 제외')
        rows=[]
        for label in ['머니마켓형','금리연동형','단기채형','채권형']:
            a=active[active.group==label]
            b=v[v.group==label]
            t=a[a.zone_250.ne('관측 부족')]
            rows.append([label,len(a),f'{a.var99_last.median():.3%}',f'{a.var99_last.max():.3%}',f'{a.cvar99_last.median():.3%}',f'{int(a.var99_last.eq(0).sum())}/{len(a)}',f'{b.exc_all.sum()/b.test_days.sum():.2%}',f'{b.exc_all_noexcl.sum()/b.test_days_noexcl.sum():.2%}',f'{int(t.exc_250.ge(5).sum())}/{len(t)}'])
        st.dataframe(pd.DataFrame(rows,columns=['상품군','최근 관측','VaR 중앙값','최대','CVaR 중앙값','VaR 0','전 기간 초과율','분배락 포함 시','최근 250일 5회 이상']),hide_index=True,width='stretch')
        st.caption(f'전 기간 초과율은 관측 종료 상품까지 포함한 상품군별 합산이며(전체 {len(v)}종), 99% VaR의 기대 초과율은 1%입니다.')
        e=daily[daily.exc].merge(v[['isu_cd','group']],on='isu_cd')
        e=e.assign(loss=-e.ret).groupby('group').agg(n=('loss','size'),loss=('loss','mean'),cvar=('cvar99','mean'))
        if '채권형' in e.index:
            b=e.loc['채권형']
            days=daily[daily.exc & daily.isu_cd.isin(v[v.group=='채권형'].isu_cd)].bas_dd.nunique()
            st.caption(f'CVaR 비교(2022년 이후): 채권형 VaR 초과 {int(b.n)}건(상품×일, 거래일 {days}일)의 실제 평균 손실은 {b.loss:.2%}, 해당 관측의 CVaR 평균은 {b.cvar:.2%}입니다. CVaR는 250개 중 최악 3개 관측의 평균이라 개별 극단값에 민감합니다.')
    dv01(proc,card,ctitle,v)


def dv01(proc,card,ctitle,v):
    d=pd.read_csv(proc/'duration.csv',dtype={'isu_cd':str})
    d=d[d.isu_cd.isin(v[v.last_date>='2026-12-15'].isu_cd)].copy()
    d['group']=d.sub_category.fillna('채권형').replace({'CD금리':'금리연동형','KOFR':'금리연동형','단기채':'단기채형','머니마켓':'머니마켓형'})
    d['dv01']=d.dur_level*d.aum_last*1e-4/1e8   # 억원
    with st.expander('DV01 상위 10개 상품 및 산식'):
        ctitle('금리 민감도: 실증 듀레이션과 DV01','듀레이션은 NAV 일수익률을 국고 3·5·10년 평균 금리 변화에 회귀해 구한 값(2025.01~2026.12.17)입니다. DV01은 금리가 1bp 오를 때 순자산 기준 예상 손실(듀레이션 × 순자산 × 0.01%)입니다.')
        t=d.sort_values('dv01',ascending=False).head(10)
        st.dataframe(pd.DataFrame({'상품':t.isu_nm,'듀레이션':t.dur_level.round(2),'설명력(R²)':t.r2_level.round(2),'순자산(억원)':(t.aum_last/1e8).round(0),'DV01(억원)':t.dv01.round(2)}),hide_index=True,width='stretch')
        st.caption('DV01 상위 10개 상품입니다. 단기자금형 듀레이션은 설명력이 낮아 참고값입니다.')
