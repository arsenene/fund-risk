"""Report views derived exclusively from the local monitoring exports."""
from io import BytesIO
import pandas as pd
import streamlit as st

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
                width={'상품':39,'지표':36,'항목':28,'내용':85,'점검 의견':84,'확인 사유':54,'발행사':32,'종목':46,'종목코드':21}.get(label,22)
                ws.column_dimensions[get_column_letter(j)].width=width
            for i,line in enumerate(ws.iter_rows(),1):
                ws.row_dimensions[i].height=27 if i==1 else (54 if name in ['요약','점검 의견'] else 34)
                for c in line:
                    if c.data_type=='f':c.data_type='s'
                    c.font=Font(name='맑은 고딕',size=10,bold=i==1,color='FFFFFF' if i==1 else ('B43434' if c.value in ('초과','신규 초과') else '153553'))
                    c.fill=PatternFill('solid',fgColor='153553' if i==1 else ('EDF4FA' if i%2==0 else 'FFFFFF'))
                    c.alignment=Alignment(vertical='center',wrap_text=True)
                    if i>1 and c.data_type=='n':
                        label=df.columns[c.column-1]
                        if label.endswith('(%)'):c.number_format='0.000%'
                        elif label.endswith('(%p)'):c.number_format='0.00'
                        elif label.endswith('(원)'):c.number_format='#,##0'
                        elif isinstance(c.value,float):c.number_format='0.00'
                    if i>1 and df.columns[c.column-1] in ('직전 비중','현재 비중','비중 변동'):c.number_format='0.00%'
    return buf.getvalue()

