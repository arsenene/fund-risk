"""ETF 구성종목(PDF) 이름에서 자산유형·발행사·만기를 뽑는 규칙.

KRX PDF에는 만기·신용등급 열이 없다. 대신 단기물은 이름에 발행일과 일수가 들어 있다.
  CP(발행사 20261123-30-3)          -> 발행일 2026-11-23, 30일물
  골든이어즈한남제이차 20261124-58-1(단) -> 전자단기사채, 58일물
  국고채권02125-2706(17-3)           -> 2027년 6월 만기
은행채·산금채는 이름의 만기연수(이1.5A, 0100-1030)와 표준코드의 발행월로 만기를 추정한다(maturity_ext).
그래도 알 수 없는 종목(일반 회사채·CD 등)은 만기를 비워 두고, 분석 단계에서 가정값을 쓴다.
"""
import re
from datetime import date, timedelta

ETF_BRANDS = r"KODEX|TIGER|RISE|KBSTAR|ACE|SOL|PLUS|HANARO|KOSEF|ARIRANG|WON|1Q|KIWOOM|TIMEFOLIO|BNK|FOCUS|파워|마이티|히어로즈|UNICORN|MIDAS|에셋플러스|TRUSTON|VITA|DAISHIN343|KCGI|ITF"
SPC = re.compile(r"(제?[일이삼사오육칠팔구십백\d]+차|유동화|에스피씨|SPC)$")
FIN = re.compile(r"은행|캐피탈|카드|증권|금융|저축|보험|생명|화재|투자|리스|신탁|농협|수협|신협|새마을")
PUBLIC = re.compile(r"공사|공단|기금|한국전력|도로|철도|가스|수자원|토지|주택금융|예금보험|중소기업진흥|산업은행|수출입|기업은행|정책금융|산금|중금|공급망안정화")


def asset_type(nm: str, mkt, grp, cd: str = "") -> str:
    t = _asset_type(nm, mkt, grp)
    if t != "기타" or not cd:
        return t
    # 이름에 표시가 없을 때 표준코드 접두어로 보정: KRZE=CD, KRZF=CP, KRZS=전단채, KR3·KR6=채권
    cd = cd.upper()
    if cd.startswith("KRZE"):
        return "CD"
    if cd.startswith("KRZF"):
        return "CP"
    if cd.startswith("KRZS"):
        return "전단채"
    if cd[:3] in ("KR3", "KR6", "KR1", "KR2", "KR4"):
        return _asset_type(nm, "BND", grp)
    return t


def _asset_type(nm: str, mkt, grp) -> str:
    nm = (nm or "").strip()
    if nm in ("원화현금", "설정현금액", "현금") or nm.endswith("현금"):
        return "현금"
    if "예금" in nm or "콜론" in nm or re.search(r"\bRP\b|REPO|환매조건", nm):
        return "예금·RP"
    if nm.startswith("스왑") or re.search(r"\bTRS\b", nm):
        return "스왑"  # TRS 종목명에는 거래상대방이 없다(TIGER 합성 ETF)
    if mkt == "DRV":
        return "선물"
    if mkt in ("STK", "KSQ"):
        return "ETF" if re.match(ETF_BRANDS, nm) else "주식·리츠"
    if "(CD)" in nm or nm.startswith("CD("):
        return "CD"
    if "(CP)" in nm or nm.startswith("CP("):
        return "CP"
    if "(단)" in nm or nm.startswith(("전자단기사채", "전단채(")) or re.search(r"\s20\d{6}-\s*$", nm):
        # 끝이 잘린 전단채 이름: '발행사 20261208-'
        return "전단채"
    if mkt == "KTS" or re.match(r"국고채|통화안정|재정증권|국민주택", nm):
        return "국고·통안"
    if mkt == "BND":
        iss = issuer(nm)
        if PUBLIC.search(iss):
            return "특수채"
        if FIN.search(iss):
            return "금융채"
        return "회사채"
    return "기타"


def issuer(nm: str) -> str:
    nm = (nm or "").strip()
    m = re.match(r"(?:CP|CD|전자단기사채|전단채)\((.*?)\)?$", nm)
    if m:
        nm = m.group(1).split()[0] if nm.startswith("CD(") else m.group(1)  # CD는 '은행명 지점명'
    nm = re.sub(r"\((CP|CD|단)\)", "", nm).strip()
    nm = re.sub(r"\s+\d{8}-.*$", "", nm)          # 발행일-일수 꼬리
    nm = re.split(r"(?<=[가-힣A-Za-z\)])\s*\d", nm)[0]  # 첫 숫자 앞까지
    nm = re.sub(r"^(주식회사|\(주\)|㈜)\s*", "", nm)
    nm = re.sub(r"\s*(유한회사|유한회|유한|주식회사|주식회|주식|\(주\)|㈜)$", "", nm)
    return nm.strip() or "(미상)"


def is_spc(nm: str) -> bool:
    return bool(SPC.search(issuer(nm)))


def maturity(nm: str, asof: date):
    nm = nm or ""
    m = re.search(r"(20\d{6})-(\d{1,4})-", nm)
    if m:
        s = m.group(1)
        try:
            return date(int(s[:4]), int(s[4:6]), int(s[6:])) + timedelta(days=int(m.group(2)))
        except ValueError:
            return None
    m = re.match(r"(?:국고채권|통화안정증권)\d{5}-(\d{2})(\d{2})", nm)
    if m:
        y, mo = 2000 + int(m.group(1)), int(m.group(2))
        if 1 <= mo <= 12:
            return date(y, mo, 10)
    return None


def _add_months(d: date, n: int) -> date:
    y, m = divmod(d.month - 1 + n, 12)
    for day in (d.day, 30, 29, 28):
        try:
            return date(d.year + y, m + 1, day)
        except ValueError:
            continue


def isin_issue_month(cd: str):
    """채권 표준코드 10·11번째 자리 = 발행 연(A=2020…)·월(1~9, A~C). 예: KR6005281G14 -> 2026-01."""
    if not cd or len(cd) != 12 or not cd.startswith("KR"):
        return None
    yc, mc = cd[9], cd[10]
    if not ("A" <= yc <= "Z"):
        return None
    mo = int(mc) if mc.isdigit() else {"A": 10, "B": 11, "C": 12}.get(mc)
    if not mo:
        return None
    return date(2020 + ord(yc) - ord("A"), mo, 15)


def maturity_ext(nm: str, cd: str, asof: date):
    """만기 추정. 반환 (만기일, 방법). 방법: name(이름에 만기) / tenor(발행월 + 이름의 만기연수) / None."""
    d = maturity(nm, asof)
    if d:
        return d, "name"
    nm = nm or ""
    # 산금채·중금채: '산업금융채권26변이0100-1030-1M' = 26년 10/30 발행, 1년 00개월물
    m = re.search(r"(\d{2})[가-힣()]*?(\d{2})(\d{2})-(\d{2})(\d{2})(?:-|$)", nm)
    if m and ("금융채권" in nm or "산금" in nm or "중금" in nm):
        yy, ty, tm, mo, dd = (int(x) for x in m.groups())
        try:
            return _add_months(date(2000 + yy, mo, dd), ty * 12 + tm), "tenor"
        except ValueError:
            pass
    # 은행채: '이1.5A', '이-1.5-A', '이표1.25', '할인일1', '이1갑' -> 만기 연수, 발행월은 표준코드
    m = re.search(r"(?:이표|이|할인일|할인|할)-?(\d+(?:\.\d+)?)(?=[-A-Z갑을병정무]|$)", nm)
    iss = isin_issue_month(cd)
    if m and iss:
        yrs = float(m.group(1))
        if 0 < yrs <= 10:
            return _add_months(iss, round(yrs * 12)), "tenor"
    return None, None
