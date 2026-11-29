# risk_calculator.py  [B] 계산 도구 2개(analyze_risk, check_small_tenant)와 위험 판정 규칙. 판정은 LLM이 아니라 파이썬 if문이 한다.
import re                    # 날짜 글자에서 숫자만 뽑을 때 쓴다 (to_day)
from typing import Optional  # "값이 없을 수도 있다"는 표시. None이면 아직 사용자에게 못 받은 값
from rag_llm.search_documents import search_docs  # [A] 문서 검색 함수. 세 번째 도구로 같이 내보낸다

TIER_SEOUL = "서울"  # 최우선변제 기준표의 지역 구분 4개
TIER_CROWDED = "과밀억제권역(수원 등)·세종·용인·화성·김포"
TIER_METRO = "광역시·안산·광주·파주·이천·평택"
TIER_ETC = "그 밖의 지역"

SMALL_TENANT_TABLE = {          # 최우선변제 기준표 (시행령 2023.2.21. 개정). [보증금 상한, 먼저 받는 금액] 단위: 만 원
    TIER_SEOUL: [16500, 5500],  # Day 1에 law.go.kr 시행령 본문과 한 번 대조할 것
    TIER_CROWDED: [14500, 4800],
    TIER_METRO: [8500, 2800],
    TIER_ETC: [7500, 2500],
}

CROWDED_CITIES = ["수원", "성남", "안양", "부천", "광명", "과천", "의왕", "군포", "의정부", "구리", "하남", "고양", "인천", "세종", "용인", "화성", "김포"]  # 지역 글자에 이 이름이 들어 있는지로 찾는다

METRO_CITIES = ["부산", "대구", "대전", "울산", "광주", "안산", "파주", "이천", "평택"]  # (시흥·남양주는 일부만 해당이라 뺌 → Day 1에 확인)

SEOUL_GU = ["종로구", "중구", "용산구", "성동구", "광진구", "동대문구", "중랑구", "성북구", "강북구", "도봉구", "노원구", "은평구", "서대문구", "마포구", "양천구", "강서구", "구로구", "금천구", "영등포구", "동작구", "관악구", "서초구", "강남구", "송파구", "강동구"]

NEW_STANDARD_DAY = 20230221  # 이 날짜 이전에 근저당이 설정됐으면 더 낮은 옛 기준이 적용된다


def to_number(value):                   # 값을 받아 정수로 바꿔 돌려줌. 못 바꾸면 None (LLM이 "15,000" 같은 글자로 줄 때 대비)
    text = str(value).replace(",", "")  # 쉼표를 없앤다
    try:
        return int(float(text))         # "15000" → 15000
    except (ValueError, OverflowError):
        return None                     # 숫자가 아니면 못 받은 값으로 취급


def to_day(text):                            # "2023-05-10" 같은 날짜 글자를 받아 20230510 숫자로 바꿔 돌려줌. 못 바꾸면 None
    parts = re.findall(r"\d+", str(text))    # 글자 속 숫자 덩어리만 뽑는다 → ["2023", "05", "10"]
    if len(parts) < 3:
        return None                          # 연·월·일이 다 없으면 못 받은 값
    year = int(parts[0])
    month = int(parts[1])
    day = int(parts[2])
    if year < 1990 or month < 1 or month > 12 or day < 1 or day > 31:
        return None                          # 말이 안 되는 날짜도 못 받은 값
    return year * 10000 + month * 100 + day  # 숫자로 만들면 크기 비교로 앞뒤를 알 수 있다


def find_tier(region):           # 지역 이름(글자)을 받아 최우선변제 기준표의 지역 구분을 돌려줌
    if "서울" in region:
        return TIER_SEOUL        # "서울 관악구"
    for city in CROWDED_CITIES:
        if city in region:
            return TIER_CROWDED  # "수원시 팔달구"
    for city in METRO_CITIES:
        if city in region:
            return TIER_METRO    # "부산 중구" (서울 구 이름보다 먼저 확인해야 안 헷갈린다)
    for gu in SEOUL_GU:
        if gu in region:
            return TIER_SEOUL    # "관악구"처럼 구 이름만 온 경우
    return TIER_ETC


def find_missing_risk(deposit, market_price, official_price, senior_debt):  # 네 값을 받아 빠진 값(없거나 0 이하)의 이름 목록을 돌려줌
    missing = []
    if deposit is None or deposit <= 0:
        missing.append("보증금")
    if market_price is None or market_price <= 0:
        missing.append("매매 시세")                                         # 0이면 나누기 오류가 나니 막는다
    if official_price is None or official_price <= 0:
        missing.append("공시가격")
    if senior_debt is None or senior_debt < 0:
        missing.append("선순위 채권(근저당 채권최고액)")                    # 근저당이 없으면 0은 괜찮다
    return missing


def judge_level(hug_ok, debt_ratio, jeonse_ratio):  # 위험 판정 규칙(기획서 5장 표). HUG 가입 가능 여부와 두 비율을 받아 위험/주의/안전을 돌려줌
    if not hug_ok or debt_ratio > 80:
        return "위험"                               # HUG 가입 불가 또는 부채비율 80% 초과
    if debt_ratio > 70 or jeonse_ratio > 70:
        return "주의"                               # 부채비율 70~80% 또는 전세가율 70% 초과
    return "안전"


def make_reasons(total, hug_limit, hug_ok, debt_ratio, jeonse_ratio):  # 계산값을 받아 "왜 그렇게 판정했는지" 이유 글 목록을 돌려줌
    reasons = []
    if not hug_ok:
        reasons.append("보증금+선순위 채권 " + format(total, ",") + "만 원이 HUG 한도 " + format(round(hug_limit), ",") + "만 원을 넘어 보증보험 가입이 어렵습니다.")
    if debt_ratio > 80:
        reasons.append("부채비율이 80%를 넘어 깡통전세 위험이 큽니다.")
    elif debt_ratio > 70:
        reasons.append("부채비율이 70%를 넘었습니다.")
    if jeonse_ratio > 70:
        reasons.append("전세가율이 70%를 넘었습니다.")
    if len(reasons) == 0:
        reasons.append("계산상 위험 신호는 없지만, 잔금일에 등기부를 다시 확인해야 합니다.")
    return reasons


def analyze_risk(deposit: Optional[int] = None, market_price: Optional[int] = None,
                 official_price: Optional[int] = None, senior_debt: Optional[int] = None) -> dict:
    """전세 보증금의 위험도를 계산해 '안전/주의/위험'으로 판정한다. "이 집 안전해?", "깡통전세 아닐까?", "보증보험 될까?" 같은 질문에 쓴다.
    금액은 모두 만 원 단위 정수로 넣는다 (1억 5천만 원 = 15000). 사용자가 말하지 않은 값은 지어내지 말고 비워 둔다.

    Args:
        deposit: 전세 보증금
        market_price: 주변 매매 시세
        official_price: 공시가격
        senior_debt: 선순위 채권 (등기부 근저당 채권최고액 등). 없으면 0
    """
    deposit = to_number(deposit)     # 먼저 전부 숫자로 바꾼다
    market_price = to_number(market_price)
    official_price = to_number(official_price)
    senior_debt = to_number(senior_debt)
    missing = find_missing_risk(deposit, market_price, official_price, senior_debt)
    if len(missing) > 0:
        return {"missing": missing}  # 값이 빠지면 계산하지 않고 이것만 돌려준다 → 되묻기

    hug_limit = official_price * 126 / 100       # 126% 룰: HUG 가입 한도 = 공시가격 × 1.26
    total = deposit + senior_debt                # 보증금 + 선순위 채권
    hug_ok = total <= hug_limit                  # 한도 이하여야 HUG 가입 가능
    debt_ratio = total * 100 / market_price      # 부채비율(깡통 지표). 곱하기를 먼저 해서 소수 오차를 줄인다
    jeonse_ratio = deposit * 100 / market_price  # 전세가율
    level = judge_level(hug_ok, debt_ratio, jeonse_ratio)
    reasons = make_reasons(total, hug_limit, hug_ok, debt_ratio, jeonse_ratio)
    return {"level": level, "jeonse_ratio": round(jeonse_ratio, 1), "debt_ratio": round(debt_ratio, 1),
            "hug_limit": round(hug_limit), "hug_ok": hug_ok, "reasons": reasons}


def check_small_tenant(region: Optional[str] = None, deposit: Optional[int] = None, mortgage_date: Optional[str] = None) -> dict:
    """소액임차인 최우선변제를 받을 수 있는지 확인한다. "최우선변제 돼?", "경매 나가도 보증금 일부는 먼저 받아?" 같은 질문에 쓴다.
    금액은 만 원 단위 정수로 넣는다. 사용자가 말하지 않은 값(특히 근저당 설정일)은 지어내지 말고 비워 둔다.

    Args:
        region: 집이 있는 지역 (시·구 이름만. 예: 수원시 팔달구, 서울 관악구)
        deposit: 전세 보증금
        mortgage_date: 근저당 설정일 (예: 2023-05-10). 등기부 을구에 적혀 있다
    """
    deposit = to_number(deposit)
    day = to_day(mortgage_date)
    missing = []
    if not region:
        missing.append("지역(시·구)")
    if deposit is None or deposit <= 0:
        missing.append("보증금")
    if day is None:
        missing.append("근저당 설정일")
    if len(missing) > 0:
        return {"missing": missing}  # 값이 빠지면 계산하지 않고 되묻기로 보낸다

    tier = find_tier(str(region))        # 지역 구분 찾기
    limit = SMALL_TENANT_TABLE[tier][0]  # 소액임차인 보증금 상한
    money = SMALL_TENANT_TABLE[tier][1]  # 먼저 받는 금액
    applies = deposit <= limit           # 보증금이 상한 이하여야 소액임차인
    protected = 0
    if applies:
        protected = min(deposit, money)  # 보증금이 더 작으면 보증금까지만

    notes = ["실제 받는 금액은 경매 결과에 따라 달라질 수 있고, 기준표는 시행령 개정으로 바뀔 수 있습니다."]
    if day < NEW_STANDARD_DAY:  # 옛 기준은 계산하지 않고 "확인 필요"라고만 안내한다
        notes.append("근저당이 2023-02-21 이전에 설정돼 더 낮은 옛 기준이 적용됩니다. 위 금액보다 낮을 수 있으니 확인이 필요합니다.")
    return {"tier": tier, "limit": limit, "applies": applies, "protected": protected, "notes": notes}


TOOLS = [search_docs, analyze_risk, check_small_tenant]  # LLM에게 알려 줄 도구 3개 (함수 이름·설명문이 LLM에게 전달된다)
TOOL_BY_NAME = {}                                        # 도구 이름 → 함수. LLM이 이름을 말하면 이 표로 실제 함수를 찾는다
for tool in TOOLS:
    TOOL_BY_NAME[tool.__name__] = tool
