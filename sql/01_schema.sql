-- fund_risk: 국내 단기자금·채권 ETF 리스크 분석용 DB

CREATE TABLE IF NOT EXISTS dim_etf (
    isu_cd      text PRIMARY KEY,
    isu_nm      text NOT NULL,
    category    text,           -- 단기자금 / 채권
    sub_category text,          -- CD금리·KOFR·머니마켓·단기채 (단기자금만)
    brand       text,
    underlying_idx text,
    total_fee_bp numeric,
    first_seen  date,
    last_seen   date
);

-- ETF 일별 (KRX OPEN API ETF 일별매매정보)
CREATE TABLE IF NOT EXISTS etf_daily (
    bas_dd     date,
    isu_cd     text,
    close      numeric,
    nav        numeric,
    trd_vol    numeric,
    trd_val    numeric,
    mktcap     numeric,
    net_asset  numeric,
    list_shrs  numeric,
    PRIMARY KEY (bas_dd, isu_cd)
);

-- 투자자별 순매수 (etf-research에서 복사)
CREATE TABLE IF NOT EXISTS etf_investor (
    bas_dd   date,
    isu_cd   text,
    investor text,
    net_val  numeric,
    PRIMARY KEY (bas_dd, isu_cd, investor)
);

-- 금리 (한국은행 ECOS, 일별)
CREATE TABLE IF NOT EXISTS rate (
    bas_dd date,
    series text,
    value  numeric,
    PRIMARY KEY (series, bas_dd)
);

-- ETF 구성종목 (KRX PDF)
CREATE TABLE IF NOT EXISTS pdf_holding (
    bas_dd     date,
    etf_cd     text,
    seq        int,
    compst_cd  text,     -- 구성종목 코드(대부분 ISIN)
    compst_nm  text,
    mkt_id     text,
    secugrp_id text,
    cu_shrs    numeric,  -- CU당 수량
    valu_amt   numeric,  -- CU당 평가금액(원)
    compst_amt numeric,
    compst_rto numeric,
    PRIMARY KEY (bas_dd, etf_cd, seq)
);
CREATE INDEX IF NOT EXISTS pdf_holding_etf ON pdf_holding (etf_cd, bas_dd);
