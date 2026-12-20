"""Report views derived exclusively from the local monitoring exports."""
from io import BytesIO
import pandas as pd
import streamlit as st
from risk_review import annotations, read_file, data, fmt, table, BAD, RED, GOLD, TEAL, SLATE

MANAGERS = {'KODEX':'삼성자산운용','TIGER':'미래에셋자산운용','RISE':'KB자산운용',
    'ACE':'한국투자신탁운용','WON':'우리자산운용','1Q':'하나자산운용','PLUS':'한화자산운용',
    'SOL':'신한자산운용','KIWOOM':'키움투자자산운용','MIDAS':'마이다스에셋자산운용',
    'HANARO':'NH-Amundi자산운용','HK':'흥국자산운용','IBK':'IBK자산운용','ARIRANG':'한화자산운용'}

def manager(frame,key,initial='전체'):
    brands=frame.isu_nm.str.split().str[0]
    labels=brands.map(MANAGERS).fillna(brands)
    values=['전체']+sorted(labels.unique())
    chosen=st.selectbox('운용사',values,index=values.index(initial) if initial in values else 0,key=key)
    return frame.copy() if chosen=='전체' else frame.loc[labels==chosen].copy()

def get_report(s,drivers,h):
    s=annotations(s)
    s['label']=s.label.replace({'순부채 비중(음수 원화현금)':'음수 원화현금 비중'})
    s['diff']=s.value-s.prev_value
    s['reason']=s.reason.fillna('')
    s.loc[s['검증'],'reason']='신규 데이터 이상 동반 · 원자료 확인 필요'
    cash=h[h.compst_cd.eq('KRD010010001')].merge(s[['etf_cd','isu_nm']].drop_duplicates(),on='etf_cd')
    extra=pd.DataFrame(dict(isu_nm=cash.isu_nm,metric='cash_w',label='원화현금 비중',value=cash.w_now,
        prev_value=cash.w_prev,diff=cash.delta,status='참고',prev_status='참고',change='—',unit='ratio',reason=''))
    x=pd.concat([s,extra],ignore_index=True)
    seq=['cover_15_lu0','cover_front15','cash_w','issuer_top5','spc_w','wam_eff_days','mat_id_rate']
    x['order']=x.metric.map({v:i for i,v in enumerate(seq)}).fillna(10)
    x=x.sort_values(['isu_nm','order'])
    display=pd.DataFrame({'상품':x.isu_nm,'지표':x.label,'직전':[fmt(v,u) for v,u in zip(x.prev_value,x.unit)],
        '현재':[fmt(v,u) for v,u in zip(x.value,x.unit)],'증감':[fmt(v,u,True) for v,u in zip(x['diff'],x.unit)],
        '직전 판정':x.prev_status,'현재 판정':x.status,'상태 변화':x.change,'확인 사유':x.reason})
    notes=[]
    for name,g in s.groupby('isu_nm'):
        def add(label,text): notes.append([name,label,text])
        by=g.set_index('metric')
        new=g[g.change.eq('신규 초과')]
        if g['검증'].any():add('자료 우선 확인','해당 상품에서 신규 데이터 이상도 감지되었습니다. 원자료 대조 후 모의 초과 여부를 재확인합니다.')
        if len(new):add('신규 모의 초과',' · '.join(new.label)+' — 기초 자료와 변동 사유 확인')
        if 'cover_15_lu0' in by.index and 'issuer_top5' in by.index:
            a,b=by.loc['cover_15_lu0'],by.loc['issuer_top5']
            if a['diff']<0 and b['diff']>0:
                add('동반 변화',f'7일 충당비율 {fmt(a.prev_value,"x")} → {fmt(a.value,"x")}, 상위 5개 발행사 비중 {fmt(b.prev_value)} → {fmt(b.value)}. 지급 예정액과 추가 환매 후 집중도를 확인합니다.')
        if 'cover_front15' in by.index and by.at['cover_front15','value']<1:
            add('지급 일정','15% 일시 청구 가정에서 T+1 충당비율이 1배 미만입니다. 지급 방식과 실제 가용 현금, 비상조달 여력을 확인합니다.')
        if 'cash_check' in by.index and by.at['cash_check','status']=='데이터부족':
            add('기초 자료','구성금액과 설정현금액 차이를 확인한 뒤 지표를 다시 산출합니다.')
        if 'mat_id_rate' in by.index and by.at['mat_id_rate','status']=='데이터부족':
            add('만기 확인','신용물·특수채의 종목별 만기 원장과 실제 지급 일정을 대조합니다.')
        if 'swap_top1' in by.index and by.at['swap_top1','status']=='데이터부족':
            add('거래상대방','스왑 계약별 거래상대방과 담보 내역을 확인합니다.')
        if g.change.eq('초과 악화').any():add('초과 악화',' · '.join(g.loc[g.change=='초과 악화','label'])+' — 변동 원인과 해소 계획 확인')
        if g.status.eq('판단보류').any():add('판단 보류','만기 미상분의 실제 현금흐름을 확인한 뒤 충당 여부를 다시 판단합니다.')
        if g.status.eq('초과').any() and not len(new) and not g.change.eq('초과 악화').any():
            add('초과 지속',' · '.join(g.loc[g.status=='초과','label'])+' — 기존 조치 이행 상황 확인')
        if not notes or notes[-1][0]!=name:add('정기 확인','지표별 변동과 자료 범위를 확인합니다.')
    mapping=s.set_index('etf_cd').isu_nm.to_dict()
    issuers=drivers.copy()
    issuers['상품']=issuers.etf_cd.map(mapping)
    issuers=issuers.sort_values('delta',key=lambda y:y.abs(),ascending=False)
    cp=h[h.type.eq('CP') & h.status.eq('신규 편입')].groupby(['etf_cd','issuer']).agg(n=('compst_cd','nunique'),w=('w_now','sum')).reset_index()
    for row in cp.sort_values('w',ascending=False).groupby('etf_cd').head(1).itertuples():
        notes.append([mapping[row.etf_cd],'신규 편입 CP',f'{row.issuer} {row.n}종목, 순자산 대비 {row.w:.1%}. 만기 분포와 발행사 한도 여력을 확인합니다.'])
    return display,pd.DataFrame(notes,columns=['상품','구분','점검 의견']),issuers

def excel(sheets):
    from openpyxl.styles import PatternFill,Font,Alignment
    from openpyxl.utils import get_column_letter
    buf=BytesIO()
    with pd.ExcelWriter(buf,engine='openpyxl') as writer:
        for name,df in sheets.items():
            df.to_excel(writer,index=False,sheet_name=name)
            ws=writer.sheets[name]
            ws.freeze_panes='B2'
            ws.auto_filter.ref=ws.dimensions
            ws.sheet_view.showGridLines=False
            for j,label in enumerate(df.columns,1):
                width={'상품':39,'지표':36,'항목':28,'내용':85,'점검 의견':84,'확인 사유':54,'발행사':32,'종목':46,'종목코드':21}.get(label,18)
                ws.column_dimensions[get_column_letter(j)].width=width
            for i,line in enumerate(ws.iter_rows(),1):
                ws.row_dimensions[i].height=27 if i==1 else (54 if name in ['요약','점검 의견'] else 34)
                for c in line:
                    if c.data_type=='f':c.data_type='s'
                    c.font=Font(name='맑은 고딕',size=10,bold=i==1,color='FFFFFF' if i==1 else ('B43434' if c.value in ('초과','신규 초과') else '153553'))
                    c.fill=PatternFill('solid',fgColor='153553' if i==1 else ('EDF4FA' if i%2==0 else 'FFFFFF'))
                    c.alignment=Alignment(vertical='center',wrap_text=True)
                    if i>1 and df.columns[c.column-1] in ('직전 비중','현재 비중','비중 변동'):c.number_format='0.00%'
    return buf.getvalue()

def report(card,ctitle,kpis):
    s,drivers,h=data(['check_snapshot','check_drivers','check_holdings'])
    requested=st.query_params.get('etf','')
    default=s[s.etf_cd.eq(requested)]
    init=MANAGERS.get(default.isu_nm.iloc[0].split()[0],'전체') if len(default) else '전체'
    l,m,r=st.columns([1,1,1.5])
    with l:s=manager(s,'report_manager',init)
    typ=m.selectbox('상품 유형',['전체']+sorted(s.sub_category.dropna().unique()),key='report_category_'+st.session_state.report_manager)
    if typ!='전체':s=s[s.sub_category==typ]
    names=s.drop_duplicates('etf_cd').set_index('etf_cd').isu_nm.to_dict()
    keys=['전체']+list(names)
    code=r.selectbox('보고 대상',keys,format_func=lambda v:names.get(v,'전체 상품'),index=keys.index(requested) if requested in keys else 0,key='report_product_'+st.session_state.report_manager+'_'+typ+'_'+requested)
    if code not in keys:code='전체'
    if code!='전체':s=s[s.etf_cd==code]
    today,prev=s['asof'].max(),s.prev_asof.max()
    title=names.get(code,st.session_state.report_manager+' · '+typ+' · '+str(s.etf_cd.nunique())+'종')
    drivers=drivers[drivers.etf_cd.isin(s.etf_cd)]
    h=h[h.etf_cd.isin(s.etf_cd)].copy()
    show,notes,issuers=get_report(s,drivers,h)
    st.caption(f'{prev} → {today}  ·  {title}  ·  모의 기준을 적용한 외부 추정입니다. 건수는 상품별 지표 단위입니다.')
    stats=[('신규 초과',s.change.eq('신규 초과').sum(),'직전 대비',RED),('현재 초과',s.status.eq('초과').sum(),'지속 포함',GOLD),('초과 해소',s.change.eq('해소').sum(),'주의로 완화 포함',TEAL),('자료 확인',s.status.isin(BAD).sum(),'데이터 부족·판단 보류',SLATE)]
    kpis([(a,f'{v}건',hint,color) for a,v,hint,color in stats])
    caveat='15% 전액 현금 환매, 양수 원화현금 전액 인정·음수 미차감, 만기 미상분 제외, Repo 조달 제외. 실제 지급 방식과 다를 수 있습니다.'
    summary=pd.DataFrame([('보고 대상',title),('비교 기준일',prev+' → '+today),('점검 범위',f'{s.etf_cd.nunique()}종 · 모의 기준, 실제 규정 준수 판정 아님')]+[(a,f'{v}건 ({hint})') for a,v,hint,_ in stats]+[('유동성 가정',caveat),('미세 변동','이미 초과인 지표가 0.5%p·5일·0.05배 미만으로 움직이면 악화·개선이 아닌 유지로 분류합니다.'),('자료','KRX 구성종목 기반 추정. 비중 변화는 매매 원인을 확정하지 않습니다.')],columns=['항목','내용'])
    h['상품']=h.etf_cd.map(names)
    def weights(z,cols):
        return z[cols+['w_prev','w_now','delta']].rename(columns={'issuer':'발행사','compst_cd':'종목코드','compst_nm':'종목','status':'변동','w_prev':'직전 비중','w_now':'현재 비중','delta':'비중 변동'})
    iss=weights(issuers,['상품','issuer'])
    bonds=weights(h,['상품','issuer','compst_cd','compst_nm','status'])
    with card():
        ctitle('점검 의견','선택한 범위에서 확인이 필요한 사항을 정리했습니다.')
        if code!='전체':
            for _,kind,text in notes.itertuples(index=False,name=None):st.markdown(f'**{kind}**　{text}')
        else:table(notes)
        st.caption(caveat)
        if st.button('Excel 보고자료 만들기',type='primary'):
            with st.spinner('선택한 상품의 점검 자료를 정리하고 있습니다.'):
                book=excel({'요약':summary,'점검 의견':notes,'위험지표':show,'발행사':iss,'구성종목':bonds})
            st.download_button('Excel 다운로드',book,file_name=f'ETF_정기점검_{today}_{title}.xlsx',mime='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',on_click='ignore')
    with card():
        ctitle('위험지표 변화','원화현금은 참고 지표입니다. 해소 후에도 주의 상태가 남을 수 있습니다.')
        table(show.drop(columns='상품') if code!='전체' else show,['현재 판정','상태 변화'])
    if len(iss):
        with card():
            ctitle('발행사별 비중 변화','변동 폭이 큰 순서입니다. 세부 구성종목은 Excel에 포함합니다.')
            v=iss.copy()
            for col in ['직전 비중','현재 비중','비중 변동']:v[col]=v[col].map(lambda a:fmt(a,sign=col=='비중 변동'))
            table(v.drop(columns='상품') if code!='전체' else v)
