"""Screen and workbook use the same as-of observations and selection."""
import pandas as pd
import streamlit as st
from overview import load, money
from report_views import excel
from daily_checks import fmt

CASH='유동성은 순자산 15% 환매를 전액 현금으로 지급한다는 가정입니다(평소 나쁜 주 약 8%와 역대 최악 5일 중앙값 약 28% 사이). 순현금(현금 − 미지급금)이 음수면 0으로 보고, 만기 미상분·만기 전 매각·Repo는 제외합니다. 지급일(T+1)은 공통 가정입니다.'
SHOCK='금리 +100bp, 신용스프레드 +150bp, 5영업일 15% 환매, 급매 할인 50bp를 가정한 잔존 투자자 손실입니다.'

def prepare(proc,day):
    f,t,csv=load(proc,day)
    prev=t.prev_asof.max()
    def by_code(name):
        return csv(name).set_index('etf_cd')
    e=by_code('exposure_'+day)
    old=by_code('exposure_'+prev)
    f['top5']=e.issuer_top5.where(e.credit_w>0)
    f['prev5']=old.issuer_top5.where(old.credit_w>0)
    f['peer']=f.groupby('sub_category').top5.transform('median')
    f['d5']=f.top5-f.prev5
    f['dv']=f.dur_level*f.aum_last*0.0001
    f=f.join(by_code('stress_'+day)[['loss_rate100','loss_spr150','combined_15','sale_cost_15','cover_15_cashrec0']])
    att=by_code('attrib_periods')
    att=att[att.period.str.startswith('최근')].copy()
    att.loc[att.gov_only,'spread']=float('nan')
    f=f.join(att[['carry','rate','spread','resid']],validate='1:1')
    return f,t,csv,prev

def summary(f):
    rows=[]
    for section,label,col,spec in [
        ('시장위험','1일 99% VaR','var99_last','.3%'),('시장위험','CVaR','cvar99_last','.3%'),
        ('시장위험','실증 듀레이션','dur_level','년'),('시장위험','DV01','dv','원'),
        ('신용위험','상위 5개 발행사 비중','top5','.2%'),('신용위험','상위 5개 비중 직전 대비','d5','%p'),('신용위험','최대 스왑 상대방 비중','swap_top1','.2%'),
        ('유동성위험','내일(T+1) 쓸 수 있는 자산 · 순자산 대비','avail_front','.1%'),('유동성위험','7일 안 확보 자산 · 순자산 대비','known7','.1%'),('유동성위험','역대 최악 5거래일 유출','obs_worst5d','.1%'),
        ('유동성위험','5거래일 상장좌수 감소율','drop5','.2%'),
        ('성과분석','최근 1년 지수 대비 초과수익률','excess','%p'),('성과분석','추적오차 · 연율','te','.2%'),
        ('위기상황 테스트','복합 충격 추정 손실','combined_15','.2%')]:
        x=f[col].dropna()
        if x.empty:continue
        v=x.median()
        result=money(v) if spec=='원' else fmt(v,sign=True) if spec=='%p' else fmt(v,spec) if spec in ('년','배') else format(v,spec)
        rows.append([section,label,result,len(x)])
    out=pd.DataFrame(rows,columns=['구분','지표','중앙값' if len(f)>1 else '결과','산출 상품 수'])
    return out if len(f)>1 else out.drop(columns='산출 상품 수')

def opinions(f):
    rows=[]
    for code,r in f.iterrows():
        def add(kind,text):rows.append([r.isu_nm,kind,text])
        if r.data_issue:add('자료 확인','신규 자료 이상이 있어 원자료와 대조 후 판단해야 합니다.')
        if pd.notna(r.cover_front15):
            action='지급일별 현금 내역과 조달 계획을 확인하세요.' if r.cover_front15<1 else '실제 가용 현금과 환매 조건을 확인하세요.'
            worst=(f' 역대 최악 5일 유출 {r.obs_worst5d:.1%}는 7일 확보분으로 '+('충당됩니다.' if r.known7>=r.obs_worst5d else '부족합니다.')) if pd.notna(r.obs_worst5d) else ''
            add('유동성위험',f'내일 쓸 수 있는 자산 순자산의 {r.avail_front:.1%}, 7일 안 {r.known7:.1%}(가정 환매 15%).'+worst+' '+action)
        if pd.notna(r.top5):
            before=f'직전 대비 {fmt(r.top5-r.prev5,sign=True)} · ' if pd.notna(r.prev5) else ''
            add('신용위험',f'상위 5개 발행사 {fmt(r.top5)} · {before}동종 중앙값 {fmt(r.peer)}. 최대 발행사 {r.issuer_top1_nm}의 편입 내역을 확인하세요.')
        if pd.notna(r.swap_top1):add('신용위험',f'최대 스왑 상대방 비중 {fmt(r.swap_top1)}. 담보와 상계 약정을 확인하세요.')
        elif r.sub_category in ('CD금리','KOFR'):add('자료 확인','거래상대방을 식별할 수 없어 계약 내역 확인이 필요합니다.')
        if pd.notna(r.dur_gap):
            add('시장위험',f'지수 대비 실증 듀레이션 차이 {r.dur_gap:+.2f}년(250개 관측). 만기별 금리 노출을 비교하세요.')
        if r.test_days_250==250 and r.exc_250>=5:
            add('시장위험',f'최근 검증 250일 중 VaR 초과 {r.exc_250:.0f}회. 초과일의 금리 변동과 분배락 처리를 확인하세요.')
        if r.excess<0:add('성과분석',f'최근 1년 지수 대비 {fmt(r.excess,sign=True)}. 보수와 금리 민감도 차이를 확인하세요.')
    return pd.DataFrame(rows,columns=['상품','구분','점검 의견'])

def sheets(f,t,csv,day,prev,include):
    title=f.isu_nm.iloc[0] if len(f)==1 else f'{len(f)}종 · 상품별 동일 가중 중앙값'
    meta=[('보고 대상',title),('기준일',prev+' → '+day),('자료','KRX·ECOS 공시자료 기반 외부 추정. 공란은 미산출 또는 해당 없음.'),
          ('시장위험','VaR 하한 0 · CVaR 최악 3일 평균. DV01은 NAV 회귀 듀레이션 기준, 지수 대비 차이는 250개 관측 기준.'),
          ('신용위험','공시 발행사명 기준. 보강기관 미반영. 스왑 비중은 담보 차감 전 계약 비중. 동종 중앙값은 전체 동일 유형 내 산출 가능 상품 기준.'),
          ('유동성위험',CASH),('성과분석','최근 1년 총수익지수 비교. 요인 기여는 회귀 기반 일별 추정치 합계로 복리 초과수익률과 다릅니다.'),
          ('위기상황 테스트',SHOCK)]
    if include:meta.append(('모의 기준','자체 예시 기준이며 실제 규정 위반을 의미하지 않습니다. 비율의 단위는 1=100%입니다.'))
    info=pd.DataFrame(meta,columns=['항목','내용'])
    values=summary(f)
    info=pd.concat([info,pd.DataFrame({'항목':values.지표,'내용':values.iloc[:,2]+(' · '+values.iloc[:,3].astype(str)+'종' if len(f)>1 else '')})],ignore_index=True)
    def section(cols):
        a=f[list(cols)].rename(columns=cols).dropna(how='all').copy()
        for col in a:
            if col.endswith('(%p)'):a[col]*=100
        a.insert(0,'상품',f.isu_nm.reindex(a.index))
        return a.rename_axis('ETF 코드').reset_index()
    out={'요약':info,'점검 의견':opinions(f),
         '시장위험':section({'var99_last':'1일 VaR(%)','cvar99_last':'CVaR(%)','exc_250':'초과 횟수','test_days_250':'검증일 수','dur_level':'듀레이션(년)','dv':'DV01(원)','dur_gap':'지수 대비 차이(년)'}),
         '신용위험':section({'credit_w':'신용물 비중(%)','issuer_top1_nm':'최대 발행사','issuer_top1':'최대 비중(%)','prev5':'직전 상위 5개(%)','top5':'현재 상위 5개(%)','d5':'직전 대비(%p)','peer':'동종 중앙값(%)','swap_top1':'스왑 최대 비중(%)'}),
         '유동성위험':section({'avail_front':'내일 확보(%)','known7':'7일 확보(%)','obs_worst5d':'역대 최악 5일 유출(%)','cover_front15':'T+1(배)','cover_15_lu0':'7일(배)','cover_15_cashrec0':'현금 미인정 7일(배)','drop5':'5일 좌수 감소율(%)','drop20':'20일 좌수 감소율(%)'}),
         '성과분석':section({'idx_nm':'기초지수','ret_tot':'총수익률(%)','ret_idx':'지수 수익률(%)','excess':'초과수익률(%p)','te':'추적오차(%)','carry':'캐리 추정(%p)','rate':'금리(%p)','spread':'스프레드(%p)','resid':'잔차(%p)'}),
         '위기상황 테스트':section({'loss_rate100':'금리 손실(%)','loss_spr150':'스프레드 손실(%)','sale_cost_15':'매각 비용(%)','combined_15':'결합 손실(%)'})}
    def weights(date):
        x=csv('exposure_issuers_'+date)
        return x[x.etf_cd.isin(f.index)].groupby(['etf_cd','issuer']).w.sum()
    z=pd.concat([weights(prev),weights(day)],axis=1,keys=['직전 비중','현재 비중']).reset_index()
    z['현재 비중']=z['현재 비중'].fillna(0)
    known=z.etf_cd.isin(csv('exposure_'+prev).etf_cd)
    z.loc[known,'직전 비중']=z.loc[known,'직전 비중'].fillna(0)
    z['비중 변동']=z['현재 비중']-z['직전 비중']
    z['추정 편입액(원)']=z['현재 비중']*z.etf_cd.map(csv('exposure_'+day).set_index('etf_cd').net_asset).astype(float)
    z.insert(0,'상품',z.etf_cd.map(f.isu_nm))
    out['발행사']=z.rename(columns={'issuer':'발행사','etf_cd':'ETF 코드'}).sort_values('추정 편입액(원)',ascending=False)
    h=csv('monitor/check_holdings')
    out['단기자금 구성종목']=h[h.etf_cd.isin(f.index)][['etf_cd','issuer','compst_nm','compst_cd','w_prev','w_now','delta']].set_axis(['ETF 코드','발행사·계약명','종목','종목코드','직전 비중','현재 비중','비중 변동'],axis=1)
    if include:
        out['모의 한도']=t[t.etf_cd.isin(f.index)][['isu_nm','label','unit','prev_value','value','warn','limit','status','change','reason']].set_axis(['상품','지표','단위','직전','현재','주의','한도','판정','변화','확인 사유'],axis=1)
    return {k:v for k,v in out.items() if not v.empty}

def show(proc,day,card,ctitle):
    f,t,csv,prev=prepare(proc,day)
    l,m,r=st.columns([1,1,2])
    manager=l.selectbox('운용사',['전체']+sorted(f.manager.unique()),key='rr_manager')
    if manager!='전체':f=f[f.manager==manager]
    group=m.selectbox('상품 유형',['전체']+sorted(f.sub_category.unique()),key='rr_cat_'+manager)
    if group!='전체':f=f[f.sub_category==group]
    names={'':f'전체 {len(f)}종',**f.sort_values('isu_nm').isu_nm.to_dict()}
    target=st.query_params.get('etf','')
    code=r.selectbox('보고 대상',list(names),format_func=names.get,index=list(names).index(target) if target in names else 0,key='rr_'+manager+group+target)
    if code:f=f.loc[[code]]
    st.caption(f'{prev} → {day} · '+('지표별로 산출 가능한 상품의 중앙값입니다.' if len(f)>1 else '산출 가능한 지표만 표시합니다.'))
    table=summary(f)
    st.dataframe(table,hide_index=True,width='stretch',height=35*(len(table)+1)+3)
    notes_=[]
    if len(f)==1 and f.var99_last.iloc[0]==0:notes_.append('VaR 0은 최근 관측 구간의 하위 1% 일간 수익률도 손실이 아니어서 하한 0을 적용한 값입니다. 금리 위험이 없다는 뜻은 아닙니다.')
    if (f.top5>1).any():notes_.append('상위 5개 발행사 비중은 순자산 대비입니다. 순현금이 음수(미지급금이 현금보다 많음)인 상품은 100%를 넘을 수 있습니다.')
    if f.cover_front15.notna().any():notes_.append(CASH)
    for n in notes_:st.caption(n)
    notes=opinions(f)
    with card():
        ctitle('점검 의견')
        if len(f)==1:
            for _,kind,msg in notes.itertuples(index=False,name=None):st.write(f'**{kind}**　{msg}')
            if notes.empty:st.caption('현재 자료에서 추가 확인 의견을 생성할 항목이 없습니다.')
        else:
            c=f.dropna(subset=['cover_front15'])
            if len(c):
                low=c[c.cover_front15<1]; gap=low[low.cover_15_lu0>=1]
                over=c[c.known7<c.obs_worst5d]; nobs=c.obs_worst5d.notna().sum()
                st.write(f'**유동성위험**　내일 확보분이 15%에 못 미치는 상품 {len(low)}/{len(c)}종 · 그중 7일 안에는 15% 이상 확보 {len(gap)}종 · 역대 최악 5일 유출이 산출된 {nobs}종 중 7일 확보분이 그보다 작은 상품 {len(over)}종. 지급일별 현금 내역을 확인하세요.')
            for label,col,pick in [('상위 5개 발행사 집중도 최고','top5','max'),('집중도 상승 폭 최대','d5','max'),('지수 대비 초과수익률 최저','excess','min')]:
                x=f[col]
                if col in ('top5','d5'):x=x[f.sub_category!='채권형']   # 종합 현황과 같이 단기자금 상품만 비교
                if col=='d5':x=x[~f.data_issue.astype(bool)]
                x=x.dropna()
                if x.empty:continue
                i=x.idxmax() if pick=='max' else x.idxmin()
                st.write(f'**{label}**　{f.at[i,"isu_nm"]} · {fmt(x[i],sign=col!="top5")}')
            st.caption('비교 범위 내 극값입니다. 집중도는 종합 현황과 같이 단기자금 상품만 비교합니다. 상품별 확인 사항은 Excel의 점검 의견 시트에서 볼 수 있습니다.')
    include=st.checkbox('Excel에 모의 한도 점검표 포함',value=False)
    if st.button('Excel 보고자료 만들기',type='primary'):
        with st.spinner('선택한 상품의 보고자료를 만들고 있습니다.'):
            book=excel(sheets(f,t,csv,day,prev,include))
        st.download_button('Excel 다운로드',book,file_name=f'ETF_위험점검_{day}_{code or group}.xlsx',mime='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',on_click='ignore')
