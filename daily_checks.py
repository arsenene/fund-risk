"""Local monitoring views. Only consume CSV exports; never combine a partial export with examples."""
from pathlib import Path
import pandas as pd
import streamlit as st
import plotly.graph_objects as go

ROOT = Path(__file__).resolve().parent
REAL = ROOT / 'data' / 'processed' / 'monitor'
BAD = ['데이터부족','데이터 부족','판단보류','판단 보류']
RED, GOLD, TEAL, SLATE = '#b93736','#a86207','#087469','#365477'

@st.cache_data(show_spinner=False)
def read_file(path,stamp):
    return pd.read_csv(path, dtype={k:str for k in ('etf_cd','scope','compst_cd')},encoding='utf-8-sig')

def data(names):
    path=REAL
    files=[path/(name+'.csv') for name in names]
    if not all(p.exists() for p in files):
        st.info('점검용 CSV가 모두 준비되면 결과가 표시됩니다.')
        return None
    return [read_file(p,p.stat().st_mtime_ns).copy() for p in files]

def fmt(v,unit='pct',sign=False):
    if pd.isna(v): return '—'
    if v==0:v=0.0
    prefix='+' if sign and v>0 else ''
    if unit in ('일','days','day','년','year','years','배','x','multiple'):
        suffix='일' if unit in ('일','days','day') else '년' if unit in ('년','year','years') else '배'
        return f'{prefix}{v:.2f}{suffix}'
    return f'{prefix}{100*v:.2f}%'+('p' if sign else '')

def table(d,colors=()):
    def paint(v):
        color={'초과':RED,'주의':GOLD,'경보':RED,'신규 초과':RED,'초과 악화':RED,'신규 주의':GOLD,'해소':TEAL,'주의 해소':TEAL,'초과 개선':TEAL}.get(v,SLATE if v in BAD else None)
        return f'color:{color};font-weight:bold;background-color:{color}11' if color else ''
    st.dataframe(d.style.map(paint,subset=list(colors)) if colors else d, hide_index=True,width='stretch',height=min(386,38+35*len(d)))

def annotations(s):
    x=s.copy()
    x['검증']=x.data_check.fillna('').ne('')
    return x

def review(card,ctitle,kpis,go_to):
    parts=data(['check_snapshot','limits_config','check_drivers','check_holdings'])
    if parts is None:return
    s,cfg,drivers,holdings=parts
    s=annotations(s)
    all_checks=s.copy()
    asof=s['asof'].max()
    s=s[s['asof']==asof].copy()
    if s.empty:return
    prior=s['prev_asof'].dropna().astype(str).max() if 'prev_asof' in s else None
    st.caption(f'{prior or "직전 기준일"} → {asof}  ·  상품과 지표의 조합을 한 건으로 집계합니다.')
    names=dict(zip(cfg.metric,cfg.label))
    units=dict(zip(cfg.metric,cfg.unit))
    cfg['label']=cfg.label.replace({'순부채 비중(음수 원화현금)':'음수 순현금 비중(미지급금 초과)'})
    s['label']=s.label.replace({"순부채 비중(음수 원화현금)":"음수 순현금 비중(미지급금 초과)"})
    s['change']=s.change.fillna('비교 불가')
    s.loc[s.metric.eq('liab_w'),'value']=s.loc[s.metric.eq('liab_w'),'value'].abs()
    s.loc[s.status.eq('해당없음'),'change']='해당없음'
    order=['신규 초과','초과 악화','신규 주의','신규 이상','초과 개선','해소','주의 해소','유지']
    s['priority']=s.change.map({v:i for i,v in enumerate(order)}).fillna(9)
    s=s.sort_values(['priority','isu_nm']).reset_index(drop=True)
    from report_views import manager
    target=st.query_params.get('etf','')
    with st.expander('조건 선택 · 운용사·상품 유형·상품·점검 지표',expanded=bool(target)):
        s=manager(s,"monitor_manager")
        left,right=st.columns(2)
        cat=left.selectbox('상품 유형',['전체']+sorted(s.sub_category.dropna().unique()),key='monitor_category_'+st.session_state.monitor_manager)
        if cat!='전체':s=s[s.sub_category==cat]
        products=['전체']+list(s.isu_nm.unique())
        prior_name=s.loc[s.etf_cd==target,'isu_nm']
        selected=st.selectbox('상품 선택',products,index=products.index(prior_name.iloc[0]) if len(prior_name) else 0,key='check_product_'+st.session_state.monitor_manager+cat+target)
        if selected!='전체':s=s[s.isu_nm==selected]
        metrics=['전체']+sorted(s.label.unique())
        focused=s[(s.etf_cd==target)&(s.metric==st.query_params.get('metric',''))]
        metric=right.selectbox('점검 지표',metrics,index=metrics.index(focused.label.iloc[0]) if len(focused) else 0,key='monitor_metric_'+st.session_state.monitor_manager+cat+selected)
        if metric!='전체':s=s[s.label==metric]
    applied=[v for v in [st.session_state.monitor_manager,cat,selected,metric] if v!='전체']
    if applied:st.caption('적용 조건: '+' · '.join(applied))
    kpis([(title,f'{s.change.eq(key).sum()}건',hint,color) for title,key,hint,color in [
        ('신규 초과','신규 초과','모의 한도 기준',RED),('초과 악화','초과 악화','기존 초과 중 악화',GOLD),
        ('신규 데이터 이상','신규 이상','원자료 확인 필요',SLATE),('초과 해소','해소','주의로 완화 포함',TEAL)]])
    flagged=s[s['검증'] & s.change.eq('신규 초과')]
    if len(flagged):
        st.warning(f"신규 초과 중 {len(flagged)}건은 신규 데이터 이상이 동반됐습니다. 원자료 확인 후 해석하세요.")
    st.caption('기존 초과 항목의 변동 폭이 비중 0.5%p, 잔존일수 5일, 충당비율 0.05배 미만이면 유지로 표시합니다.')
    with card():
        ctitle('점검 대상 선별')
        masks={'신규·악화':s.change.isin(['신규 초과','신규 이상','초과 악화','신규 주의']),
               '기존 초과':s.status.eq('초과') & s.prev_status.eq('초과'),
               '개선·해소':s.change.isin(['초과 개선','해소','주의 해소']),'전체':s.status.notna()}
        data_only=st.checkbox('자료 확인만 보기',help='자료 이상·부족 또는 판단 보류 항목을 변경 상태와 관계없이 표시합니다.')
        mode=st.radio('표시 범위',list(masks),horizontal=True,index=0 if masks['신규·악화'].any() else 3,disabled=data_only,key='monitor_view_'+st.session_state.monitor_manager+cat+selected+metric)
        x=s[s.status.isin(BAD) if data_only else masks[mode]]
        if x.empty:
            st.info('선택한 조건에 해당하는 항목이 없습니다.')
        else:
            display=pd.DataFrame({'상품':x.isu_nm,'변화':x.change.replace({'신규 이상':'신규 데이터 이상'}).where(~x['검증'],x.change+' · 자료 확인'),'현재 판정':x.status,'점검 지표':x.label})
            for key,label in [('prev_value','직전'),('value','현재'),('warn','경보선'),('limit','모의 한도')]:
                display[label]=[fmt(v,units.get(m)) for v,m in zip(x[key],x.metric)]
            table(display,['현재 판정','변화'])
            i=st.selectbox('상세 점검',list(x.index),format_func=lambda j:f'{x.at[j,"isu_nm"]} · {x.at[j,"label"]} · {x.at[j,"change"]}',key='monitor_detail_'+st.session_state.monitor_manager+cat+selected+metric+mode)
            row=x.loc[i]
            st.button('이 상품의 정기 보고자료 만들기 →',on_click=go_to,args=(6,row.etf_cd),key='open_report_'+row.etf_cd,type='primary')
            u=units.get(row.metric)
            st.write(f"**{row.isu_nm}**　{fmt(row.prev_value,u)} → {fmt(row.value,u)}　·　{row.get('prev_status','—')} → {row.status}")
            if pd.notna(row.get('reason')):st.info(row.reason)
            if row['검증'] and row.metric!='cash_check':
                for issue in all_checks[(all_checks.etf_cd==row.etf_cd)&all_checks.change.eq('신규 이상')&~all_checks.metric.eq('cash_check')].itertuples():
                    st.warning(f'자료 확인 필요 · {issue.reason}')
            issues=all_checks[(all_checks.etf_cd==row.etf_cd)&(all_checks.metric=='cash_check')&(all_checks.status=='데이터부족')]
            if len(issues) and row.metric!='cash_check':
                st.warning(f"구성금액과 설정현금액의 차이 {fmt(issues.iloc[0].value)} · 해당 상품은 원자료 대조가 필요합니다.")
            g=drivers[drivers.etf_cd==row.etf_cd].copy()
            z=holdings[holdings.etf_cd==row.etf_cd].copy()
            if row.metric in ('issuer_top1','issuer_top5','spc_w'):
                if row.metric=='spc_w':g=g[g.spc.eq(True)]
                if len(g):
                    ctitle('발행사별 편입 비중','현재 순위와 비중 변화를 함께 표시합니다. 상위 발행사 구성은 두 시점에 달라질 수 있습니다.')
                    g=g.sort_values('rank')
                    table(pd.DataFrame({'발행사':g.issuer,'현재':g.w_now.map(fmt),'증감':g.delta.map(lambda v:fmt(v,sign=True)),'직전':g.w_prev.map(fmt)}))
                    issuer=st.selectbox('편입종목을 확인할 발행사',['전체']+list(g.issuer.dropna().unique()))
                    z=z[z.issuer.isin(g.issuer)] if issuer=='전체' else z[z.issuer==issuer]
            elif row.metric=='swap_top1':z=z[z.type=='스왑']
            elif row.metric=='liab_w':z=z[z.type=='현금']
            if not z.empty:
                with st.expander('구성종목 변화'):
                    st.caption('비중 변동 폭 순서입니다. 편입·편출 기록만으로 매매 여부를 판단할 수 없습니다.')
                    z=z.sort_values('delta',key=lambda a:a.abs(),ascending=False)
                    table(pd.DataFrame({'종목':z.compst_nm,'변동':z.status,'증감':z.delta.map(lambda v:fmt(v,sign=True)),'현재':z.w_now.map(fmt),'직전':z.w_prev.map(fmt),'발행사':z.issuer,'구간':z.bucket,'잔존일':z.days,'코드':z.compst_cd}))
                    st.caption('LIAB는 음수 순현금(미지급금이 현금보다 많은 부분)입니다. 실제 부채의 구성이나 지급 일정은 확인되지 않았습니다.')
            else:st.caption('해당 지표에 연결된 종목 자료가 없습니다.')
    with st.expander('지표별 모의 기준 보기'):
        table(pd.DataFrame({'지표':cfg.label,'적용 대상':cfg.applies_to,'방향':cfg.direction.replace({'high_bad':'높을수록 위험','low_bad':'낮을수록 위험'}),'경보선':[fmt(v,u) for v,u in zip(cfg.warn,cfg.unit)],'한도':[fmt(v,u) for v,u in zip(cfg.limit,cfg.unit)]}))

def alerts(card,ctitle,kpis,style,chart):
    parts=data(['flow_alerts_daily','alert_backtest'])
    if parts is None:return
    d,b=parts
    d.bas_dd=pd.to_datetime(d.bas_dd)
    st.caption(f"실물 단기자금 {d.etf_cd.nunique()}종 · {d.bas_dd.min():%Y.%m.%d} ~ {d.bas_dd.max():%Y.%m.%d} · 상품별 관측 시작일은 다릅니다.")
    st.info("5거래일 감소율은 5%부터 주의, 10%부터 경보입니다. 20거래일은 각각 10%, 15%입니다.")
    from report_views import manager
    d=manager(d,"flows_manager")
    names=d.drop_duplicates('etf_cd').set_index('etf_cd').isu_nm.to_dict()
    codes=sorted(names,key=lambda k:(k!='488770',names[k]))
    if not codes:return
    left,right=st.columns(2)
    target=st.query_params.get('etf','')
    code=left.selectbox('경보 확인 상품',codes,index=codes.index(target) if target in codes else 0,format_func=names.get,key='flow_code_'+st.session_state.flows_manager)
    period=right.selectbox('조회 구간',['2025년 12월','최근 60거래일','전체 기간'],key='flow_period',index=1 if target else 0)
    allrows=d[d.etf_cd==code].sort_values('bas_dd')
    x=allrows[allrows.bas_dd.dt.strftime('%Y-%m')=='2025-12'] if period=='2025년 12월' else allrows.tail(60) if period=='최근 60거래일' else allrows
    st.caption('좌수 감소율 = 1 − 당일 상장좌수 ÷ 이전 기준일 상장좌수 (양수는 감소)')
    if x.empty:st.info('해당 기간의 관측치가 없습니다. 다른 구간을 선택하세요.')
    else:
        stats=[]
        for k,col in [(5,'#2267ad'),(20,'#bd580e')]:
            y=x[f'drop{k}']
            hits=x.loc[x[f'alert{k}'].eq('경보'),'bas_dd']
            stats.append((f'{k}일 최대 감소율',fmt(y.max()),'관측치 부족' if not y.notna().any() else x.loc[y.idxmax(),'bas_dd'].strftime('%Y.%m.%d'),col))
            stats.append((f'{k}일 경보일',f'{len(hits)}일' if y.notna().any() else '—',('구간 첫 경보 '+hits.iloc[0].strftime('%m.%d')) if len(hits) else '경보 관측 없음',col))
        kpis(stats)
        with card():
            ctitle('단기 급감과 누적 감소','점은 각 기간의 경보 발생일입니다. 선에 마우스를 올리거나 터치하면 일별 값을 확인할 수 있습니다.')
            fig=go.Figure()
            for k,color in [(5,'#2267ad'),(20,'#bd580e')]:
                fig.add_scatter(x=x.bas_dd,y=x[f'drop{k}'],name=f'{k}거래일',line=dict(color=color,width=2.4),mode='lines+markers',marker=dict(size=[8 if a=='경보' else 0 for a in x[f'alert{k}'].fillna('')]),hovertemplate='%{y:.2%}<extra></extra>')
            style(fig,310,y_fmt='.0%')
            fig.update_layout(hovermode='x unified',xaxis_tickformat='%m/%d' if period!='전체 기간' else '%y.%m')
            chart(fig)
            with st.expander('일별 좌수와 판정 보기'):
                t=x.iloc[::-1]
                table(pd.DataFrame({'거래일':t.bas_dd.dt.strftime('%Y-%m-%d'),'상장좌수':t.list_shrs.map(lambda v:f'{v:,.0f}'),'5일 감소율':t.drop5.map(fmt),'5일 판정':t.alert5,'20일 감소율':t.drop20.map(fmt),'20일 판정':t.alert20}),['5일 판정','20일 판정'])
    with st.expander('경보 기준별 발생 빈도'):
        st.caption('전체 관측 기간 기준입니다. 연속된 경보일은 한 구간으로 묶었습니다.')
        ref=b[(b.window==5)&b.threshold.eq(.15)].set_index('scope')
        if code in ref.index and '머니마켓 전체' in ref.index:
            a,tot=ref.loc[code],ref.loc['머니마켓 전체']
            st.write(f"**5일 15% 기준을 별도로 적용하면** {names[code]}는 {int(a.episodes)}회, 머니마켓 {int(tot.products)}종 전체는 {int(tot.products_alerted)}종에서 총 {int(tot.episodes)}회 발생했습니다.")
            st.caption("위 차트의 5일 기본 경보선은 10%입니다. 전체 횟수는 상품별 발생 구간을 합산한 값입니다.")
        scope=code
        if '머니마켓 전체' in b.scope.values:
            if st.radio('비교 대상',['선택 상품','머니마켓 전체'],horizontal=True)=='머니마켓 전체':scope='머니마켓 전체'
        t=b[b.scope.eq(scope)].sort_values(['window','threshold'])
        if t.empty:st.info('기준별 검증은 머니마켓형만 제공합니다. 위에서 머니마켓 전체를 선택하세요.')
        else:
            summary=pd.DataFrame({'기간':t.window.astype(str)+'일','기준':t.threshold.map(lambda v:f'{v:.1%}'),'경보일':t.alert_days,'발생 구간':t.episodes,'유효 관측일':t.obs_days,'빈도':(t.alert_days/t.obs_days.replace(0,float('nan'))).map(fmt)})
            if scope=='머니마켓 전체':summary['발생 상품 수']=t.products_alerted.astype(int)
            elif 'first_alert_202512' in t:summary['2025.12 첫 경보']=t.first_alert_202512.fillna('—')
            table(summary)
            st.caption('경보 발생 빈도만으로 예측력이나 적정 기준을 판단할 수 없습니다.')
