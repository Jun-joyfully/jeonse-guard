# risk_calculator.py  [하민우] 계산 도구 2개(analyze_risk, check_small_tenant)와 위험 판정 규칙. 판정은 LLM이 아니라 파이썬 if문이 한다.
# 역할: 위험도·최우선변제 계산 도구. 판정은 LLM이 아니라 if문이 한다
# 흐름: analyze_risk() → to_number → find_missing_risk → judge_level → make_reasons / check_small_tenant() → to_day → find_tier → find_missing_tenant
# [정여준 수정] 표시가 붙은 곳은 정여준이 AI(Claude Code) 도움으로 고친 부분입니다. 표시 아래 이어진 줄이 해당하며, 지운 줄은 git show 커밋번호로 봅니다.
import re
from typing import Optional
from rag_llm.search_documents import search_docs

TIER_SEOUL = "서울"
TIER_CROWDED = "과밀억제권역(수원 등)·세종·용인·화성·김포"
TIER_METRO = "광역시·안산·광주·파주·이천·평택"
TIER_ETC = "그 밖의 지역"

SMALL_TENANT_TABLE = {
    # [정여준 수정 · 1줄] 12/5 6a7d8b9 패널 유지, 오류 시 초기화, 빠진 최우선변제 안내, 정리
    TIER_SEOUL: [16500, 5500],
    TIER_CROWDED: [14500, 4800],
    TIER_METRO: [8500, 2800],
    TIER_ETC: [7500, 2500],
}

CROWDED_CITIES = ["수원", "성남", "안양", "부천", "광명", "과천", "의왕", "군포", "시흥", "의정부", "구리", "하남", "고양", "인천", "세종", "용인", "화성", "김포"]

# [정여준 수정 · 1줄] 12/5 6a7d8b9 패널 유지, 오류 시 초기화, 빠진 최우선변제 안내, 정리
METRO_CITIES = ["부산", "대구", "대전", "울산", "광주", "안산", "파주", "이천", "평택"]

SEOUL_GU = ["종로구", "중구", "용산구", "성동구", "광진구", "동대문구", "중랑구", "성북구", "강북구", "도봉구", "노원구", "은평구", "서대문구", "마포구", "양천구", "강서구", "구로구", "금천구", "영등포구", "동작구", "관악구", "서초구", "강남구", "송파구", "강동구"]
GUN_ETC = ["강화", "옹진", "기장", "달성", "군위", "울주"]
AMBIGUOUS_GU = ["중구", "동구", "서구", "남구", "북구", "강서구"]

DONG_NOTES = {
    "인천": "인천은 서구 일부 동·인천경제자유구역(송도 등)·남동국가산업단지가 과밀억제권역에서 제외되므로 동에 따라 다를 수 있어 확인 필요합니다.",
    "남양주": "남양주시는 호평·평내·금곡·일패·이패·삼패·가운·수석·지금·도농동만 과밀억제권역이므로 동에 따라 다를 수 있어 확인 필요합니다.",
    "시흥": "시흥시는 반월특수지역이 과밀억제권역에서 제외되므로 동에 따라 다를 수 있어 확인 필요합니다.",
}

NEW_STANDARD_DAY = 20230221
WON_THRESHOLD = 1000000


def to_number(value):
    # 역할: LLM이 넘긴 금액("15,000", 원 단위 등)을 만 원 단위 정수로 맞춘다
    # 받는 것: 숫자 또는 숫자 모양 글자
    # 돌려주는 것: 만 원 단위 정수 또는 None
    if value is None or isinstance(value, bool):
        return None
    text = str(value).replace(",", "").strip()
    try:
        num = int(float(text))
    except (ValueError, OverflowError):
        return None
    if num >= WON_THRESHOLD:
        num = num // 10000
    return num


def to_day(text):
    # 역할: 근저당 설정일 글자를 YYYYMMDD 숫자로 바꿔 기준일과 비교할 수 있게 한다
    # 받는 것: 날짜 글자(예: "2023-05-10" 또는 "20230510")
    # 돌려주는 것: YYYYMMDD 정수 또는 None
    if text is None:
        return None
    parts = re.findall(r"\d+", str(text))
    if len(parts) == 1 and len(parts[0]) == 8:
        raw = parts[0]
        parts = [raw[:4], raw[4:6], raw[6:8]]
    if len(parts) < 3:
        return None
    year = int(parts[0])
    month = int(parts[1])
    day = int(parts[2])
    if year < 1900 or month < 1 or month > 12 or day < 1 or day > 31:
        return None
    return year * 10000 + month * 100 + day


def find_tier(region):
    # 역할: 지역 이름으로 최우선변제 기준표의 지역 구분(서울, 과밀억제권역 등)을 찾는다
    # 받는 것: 지역 이름 글자
    # 돌려주는 것: 최우선변제 기준표의 지역 구분 이름
    if "서울" in region:
        return TIER_SEOUL
    for gun in GUN_ETC:
        if gun in region:
            return TIER_ETC
    for city in CROWDED_CITIES:
        if city in region:
            return TIER_CROWDED
    for city in METRO_CITIES:
        if city in region:
            return TIER_METRO
    for gu in SEOUL_GU:
        if gu in region:
            return TIER_SEOUL
    return TIER_ETC


def region_notes(region):
    # 역할: 동에 따라 기준이 달라지는 지역이면 '확인 필요' 안내를 만든다 (이슈 #4)
    # 받는 것: 지역 이름 글자
    # 돌려주는 것: 지역에 대한 확인 안내 문장 리스트 (없으면 빈 리스트)
    notes = []
    for name in DONG_NOTES:
        if name in region:
            notes.append(DONG_NOTES[name])
    for gun in GUN_ETC:
        if gun in region:
            notes.append("광역시 안의 군 지역(강화·옹진·기장·달성·군위·울주)은 광역시·과밀억제권역 기준에서 제외되어 '그 밖의 지역' 기준으로 계산했습니다.")
    return notes


def normalize_house_type(house_type):
    # 역할: 집 종류를 HUG 계산 기준 두 가지(아파트·오피스텔 / 빌라·단독·다가구)로 정리한다
    # 받는 것: 집 종류 글자
    # 돌려주는 것: "아파트·오피스텔", "빌라·단독·다가구", 또는 None
    if not house_type:
        return None
    text = str(house_type)
    if "아파트" in text or "오피스텔" in text:
        return "아파트·오피스텔"
    if "빌라" in text or "다세대" in text or "연립" in text or "단독" in text or "다가구" in text:
        return "빌라·단독·다가구"
    return None


def find_missing_risk(house_kind, deposit, market_price, official_price, senior_debt):
    # 역할: 위험도 계산에 필요한 값 중 빠진 것을 찾는다. 빠지면 추정하지 않고 되묻는다
    # 받는 것: 집 종류, 보증금, 시세, 공시가격, 선순위 채권
    # 돌려주는 것: 빠진 항목 이름 리스트
    missing = []
    if house_kind is None:
        missing.append("집 종류(아파트·오피스텔 / 빌라·단독·다가구)")
    if deposit is None or deposit <= 0:
        missing.append("보증금")
    if market_price is None or market_price <= 0:
        missing.append("매매 시세")
    if house_kind == "빌라·단독·다가구" and (official_price is None or official_price <= 0):
        missing.append("공시가격")
    if senior_debt is None or senior_debt < 0:
        missing.append("선순위 채권(근저당 채권최고액)")
    return missing


def judge_level(hug_ok, debt_ratio, jeonse_ratio):
    # 역할: HUG 가입 여부·부채비율·전세가율로 위험/주의/안전을 if문으로 판정한다
    # 받는 것: HUG 가입 가능 여부, 부채비율, 전세가율
    # 돌려주는 것: "위험", "주의", "안전" 중 하나
    if not hug_ok or debt_ratio > 80:
        return "위험"
    if debt_ratio > 70 or jeonse_ratio > 70:
        return "주의"
    return "안전"


def make_reasons(total, senior_debt, hug_limit, senior_limit, hug_90_ok, hug_60_ok, debt_ratio, jeonse_ratio):
    # 역할: 판정 이유(어떤 HUG 조건·비율 기준에 걸렸는지)를 문장으로 만든다
    # 받는 것: 합계, 선순위, HUG 90% 한도, 60% 한도, 두 조건 통과 여부, 두 비율
    # 돌려주는 것: 판정 이유 문장 리스트
    reasons = []
    if not hug_90_ok:
        reasons.append("보증금+선순위 채권 " + format(total, ",") + "만 원이 HUG 한도(주택가격의 90%) " + format(round(hug_limit), ",") + "만 원을 넘어 보증보험 가입이 어렵습니다.")
    if not hug_60_ok:
        reasons.append("선순위 채권 " + format(senior_debt, ",") + "만 원이 HUG 선순위 한도(" + format(round(senior_limit), ",") + "만 원, 보증한도의 60%)를 넘어 HUG 보증보험 가입이 어렵습니다.")
    if debt_ratio > 80:
        reasons.append("부채비율이 80%를 넘어 깡통전세 위험이 큽니다. (공식 법령 규칙이 아니라 전세 위험도 판단에 흔히 쓰는 경고 기준입니다.)")
    elif debt_ratio > 70:
        reasons.append("부채비율이 70%를 넘었습니다. (공식 법령 규칙이 아니라 흔히 쓰는 경고 기준입니다.)")
    if jeonse_ratio > 70:
        reasons.append("전세가율이 70%를 넘었습니다.")
    if len(reasons) == 0:
        reasons.append("계산상 위험 신호는 없지만, 잔금일에 등기부를 다시 확인해야 합니다.")
    return reasons


def find_missing_tenant(region, deposit, day, no_mortgage):
    # 역할: 최우선변제 확인에 필요한 값 중 빠진 것을 찾는다. 빠지면 되묻는다
    # 받는 것: 지역, 만 원 단위 보증금, 근저당 날짜 숫자, 근저당 없음 여부
    # 돌려주는 것: 빠진 항목 이름 리스트
    missing = []
    if not region:
        missing.append("지역(시·구)")
    elif str(region).strip() in AMBIGUOUS_GU:
        missing.append("시·도 이름(예: 서울 " + str(region).strip() + ", 부산 " + str(region).strip() + ")")
    # [정여준 수정 · 2줄] 12/4 4ef1f39 '없어' 답과 구 이름만 온 경우 처리
    elif str(region).strip().endswith("구") and " " not in str(region).strip() and find_tier(str(region)) == TIER_ETC:
        missing.append("시 이름(예: 수원 " + str(region).strip() + ")")
    if deposit is None or deposit <= 0:
        missing.append("보증금")
    if day is None and not no_mortgage:
        missing.append("근저당 설정일(없으면 '없음')")
    return missing


def analyze_risk(house_type: Optional[str] = None, deposit: Optional[int] = None, market_price: Optional[int] = None,
                 official_price: Optional[int] = None, senior_debt: Optional[int] = None) -> dict:
    # 역할: 전세가율·부채비율·HUG 가입 한도를 계산해 위험도를 판정한다 (도구 2)
    # 받는 것: 집 종류, 보증금, 시세, 공시가격, 선순위 채권 (모두 만 원 단위, 모르면 비워 둠)
    # 돌려주는 것: 판정·전세가율·부채비율·HUG 한도·이유가 담긴 딕셔너리 (값이 빠지면 {"missing": 빠진 항목})
    """전세 보증금의 위험도를 계산해 '안전/주의/위험'으로 판정한다. "이 집 안전해?", "깡통전세 아닐까?", "보증보험 될까?" 같은 질문에 쓴다.
    금액은 모두 만 원 단위 정수로 넣는다 (1억 5천만 원 = 15000). 사용자가 말하지 않은 값은 지어내지 말고 비워 둔다.

    Args:
        house_type: 집 종류 ("아파트·오피스텔" 또는 "빌라·단독·다가구")
        deposit: 전세 보증금
        market_price: 주변 매매 시세
        official_price: 공시가격 (아파트·오피스텔이면 비워 두어도 됨)
        senior_debt: 선순위 채권 (등기부 근저당 채권최고액 등). 없으면 0
    """
    house_kind = normalize_house_type(house_type)
    deposit = to_number(deposit)
    market_price = to_number(market_price)
    official_price = to_number(official_price)
    senior_debt = to_number(senior_debt)
    missing = find_missing_risk(house_kind, deposit, market_price, official_price, senior_debt)
    if len(missing) > 0:
        return {"missing": missing}

    hug_house_price = market_price
    if house_kind == "빌라·단독·다가구":
        hug_house_price = official_price * 140 / 100
    hug_limit = hug_house_price * 90 / 100
    senior_limit = hug_limit * 60 / 100
    total = deposit + senior_debt
    hug_90_ok = total <= hug_limit
    hug_60_ok = senior_debt <= senior_limit
    hug_ok = hug_90_ok and hug_60_ok
    debt_ratio = total * 100 / market_price
    jeonse_ratio = deposit * 100 / market_price
    level = judge_level(hug_ok, debt_ratio, jeonse_ratio)
    reasons = make_reasons(total, senior_debt, hug_limit, senior_limit, hug_90_ok, hug_60_ok, debt_ratio, jeonse_ratio)
    # [정여준 수정 · 2줄] 12/5 f1a093d HUG 보증금 상한 안내
    if deposit > 50000:
        reasons.append("보증금이 5억 원을 넘습니다. HUG 보증보험은 보증금이 수도권 7억 원, 그 외 지역 5억 원 이하여야 하고 이 조건은 계산에 넣지 않았으니 HUG(1566-9009)에 확인하세요.")
    return {"house_type": house_kind, "level": level, "jeonse_ratio": round(jeonse_ratio, 1), "debt_ratio": round(debt_ratio, 1),
            "hug_limit": round(hug_limit), "senior_limit": round(senior_limit), "hug_ok": hug_ok,
            "senior_debt": senior_debt, "reasons": reasons}


def is_no_mortgage(mortgage_date):
    # 역할: 근저당 설정일 답이 '근저당 없음'인지 가린다. '알 수 없음'은 없음으로 보지 않는다 (#26)
    # 받는 것: 근저당 설정일 입력값
    # 돌려주는 것: 근저당이 실제로 없는 집이면 True
    if mortgage_date is None:
        return False
    text = str(mortgage_date).strip()
    for unknown in ["모르", "모름", "알 수", "확인"]:
        if unknown in text:
            return False
    return "없" in text or text == "0"


def check_small_tenant(region: Optional[str] = None, deposit: Optional[int] = None, mortgage_date: Optional[str] = None) -> dict:
    # 역할: 지역·보증금·근저당 설정일로 소액임차인 최우선변제 대상인지와 보호 금액을 확인한다 (도구 3)
    # 받는 것: 지역, 보증금, 근저당 설정일
    # 돌려주는 것: 최우선변제 확인 결과 또는 빠진 값 목록
    """사용자가 최우선변제·소액임차인·경매 배당을 직접 물을 때만 쓴다. 소액임차인 최우선변제를 받을 수 있는지 확인한다. "최우선변제 돼?", "경매 나가도 보증금 일부는 먼저 받아?" 같은 질문에 쓴다.
    금액은 만 원 단위 정수로 넣는다. 사용자가 말하지 않은 값(특히 근저당 설정일)은 지어내지 말고 비워 둔다. 근저당이 없으면 "없음"으로 넣는다.

    Args:
        region: 집이 있는 지역 (시·구 이름만. 예: 수원시 팔달구, 서울 관악구)
        deposit: 전세 보증금
        mortgage_date: 근저당 설정일 (예: 2023-05-10) 또는 근저당이 없으면 "없음"
    """
    deposit = to_number(deposit)
    no_mortgage = is_no_mortgage(mortgage_date)
    day = to_day(mortgage_date)
    missing = find_missing_tenant(region, deposit, day, no_mortgage)
    if len(missing) > 0:
        return {"missing": missing}

    tier = find_tier(str(region))
    area_notes = region_notes(str(region))
    if not no_mortgage and day < NEW_STANDARD_DAY:
        old_notes = ["근저당 설정일이 2023-02-21 이전이라 옛 시행령 기준이 적용됩니다. 현재 기준보다 보호 금액이 낮을 수 있으므로 직접 확인이 필요합니다."] + area_notes
        return {"tier": tier, "limit": 0, "applies": False, "protected": 0, "old_standard": True, "notes": old_notes}

    limit = SMALL_TENANT_TABLE[tier][0]
    money = SMALL_TENANT_TABLE[tier][1]
    applies = deposit <= limit
    protected = 0
    if applies:
        protected = min(deposit, money)

    notes = ["실제 받는 금액은 경매 결과에 따라 달라질 수 있고, 기준표는 시행령 개정으로 바뀔 수 있습니다."] + area_notes
    if no_mortgage:
        notes.append("선순위 근저당이 없다면 경매에서 근저당과 배당 순서를 다툴 일이 없습니다.")
    return {"tier": tier, "limit": limit, "applies": applies, "protected": protected, "old_standard": False, "notes": notes}


TOOLS = [search_docs, analyze_risk, check_small_tenant]
TOOL_BY_NAME = {}
for tool in TOOLS:
    TOOL_BY_NAME[tool.__name__] = tool