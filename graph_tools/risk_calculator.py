# risk_calculator.py  [하민우] 계산 도구 2개(analyze_risk, check_small_tenant)와 위험 판정 규칙. 판정은 LLM이 아니라 파이썬 if문이 한다.
# 역할: 위험도·최우선변제 계산 도구. 판정은 LLM이 아니라 if문이 한다
# 흐름: analyze_risk() → to_number → find_missing_risk → judge_level → make_reasons / check_small_tenant() → to_day → find_tier → find_missing_tenant
# [정여준 수정] 표시가 붙은 곳은 정여준이 AI(Claude Code) 도움으로 고친 부분입니다. 표시 아래 이어진 줄이 해당하며, 지운 줄은 git show 커밋번호로 봅니다.
import re                    # 날짜 글자에서 숫자만 뽑을 때 쓴다 (to_day)
from typing import Optional  # "값이 없을 수도 있다"는 표시. None이면 아직 사용자에게 못 받은 값
from rag_llm.search_documents import search_docs  # [정여준] 문서 검색 함수. 세 번째 도구로 같이 내보낸다

TIER_SEOUL = "서울"  # 최우선변제 기준표의 지역 구분 4개
TIER_CROWDED = "과밀억제권역(수원 등)·세종·용인·화성·김포"
TIER_METRO = "광역시·안산·광주·파주·이천·평택"
TIER_ETC = "그 밖의 지역"

SMALL_TENANT_TABLE = {          # 최우선변제 기준표 (시행령 2023.2.21. 개정). [보증금 상한, 먼저 받는 금액] 단위: 만 원
    # [정여준 수정 · 1줄] 12/5 6a7d8b9 패널 유지, 오류 시 초기화, 빠진 최우선변제 안내, 정리
    TIER_SEOUL: [16500, 5500],  # 2026-12-01에 law.go.kr 시행령 제10·11조 원문과 대조함
    TIER_CROWDED: [14500, 4800],
    TIER_METRO: [8500, 2800],
    TIER_ETC: [7500, 2500],
}

CROWDED_CITIES = ["수원", "성남", "안양", "부천", "광명", "과천", "의왕", "군포", "시흥", "의정부", "구리", "하남", "고양", "인천", "세종", "용인", "화성", "김포"]  # 지역 글자에 이 이름이 들어 있는지로 찾는다

# [정여준 수정 · 1줄] 12/5 6a7d8b9 패널 유지, 오류 시 초기화, 빠진 최우선변제 안내, 정리
METRO_CITIES = ["부산", "대구", "대전", "울산", "광주", "안산", "파주", "이천", "평택"]  # 남양주는 일부 동만 과밀억제권역이라 목록에 넣지 않고 DONG_NOTES로 안내한다

SEOUL_GU = ["종로구", "중구", "용산구", "성동구", "광진구", "동대문구", "중랑구", "성북구", "강북구", "도봉구", "노원구", "은평구", "서대문구", "마포구", "양천구", "강서구", "구로구", "금천구", "영등포구", "동작구", "관악구", "서초구", "강남구", "송파구", "강동구"]
GUN_ETC = ["강화", "옹진", "기장", "달성", "군위", "울주"]  # 과밀억제권역·광역시에서 빠지는 군 지역 → '그 밖의 지역' 기준 (인천 강화·옹진, 부산 기장, 대구 달성·군위, 울산 울주)
AMBIGUOUS_GU = ["중구", "동구", "서구", "남구", "북구", "강서구"]  # 서울 외 다른 광역시에도 똑같이 있는 구 이름 (#5)

DONG_NOTES = {  # 동에 따라 과밀억제권역 여부가 달라지는 지역 → 확인 안내 (수도권정비계획법 시행령 별표 1, 이슈 #4)
    "인천": "인천은 서구 일부 동·인천경제자유구역(송도 등)·남동국가산업단지가 과밀억제권역에서 제외되므로 동에 따라 다를 수 있어 확인 필요합니다.",
    "남양주": "남양주시는 호평·평내·금곡·일패·이패·삼패·가운·수석·지금·도농동만 과밀억제권역이므로 동에 따라 다를 수 있어 확인 필요합니다.",
    "시흥": "시흥시는 반월특수지역이 과밀억제권역에서 제외되므로 동에 따라 다를 수 있어 확인 필요합니다.",
}

NEW_STANDARD_DAY = 20230221 # 이 날짜 이전에 근저당이 설정됐으면 더 낮은 옛 기준이 적용된다
WON_THRESHOLD = 1000000      # 100만 이상이면 만 원이 아니라 원 단위로 잘못 들어온 값으로 본다 (#11)


def to_number(value):
    # 역할: LLM이 넘긴 금액("15,000", 원 단위 등)을 만 원 단위 정수로 맞춘다
    # 받는 것: 숫자 또는 숫자 모양 글자
    # 돌려주는 것: 만 원 단위 정수 또는 None
    if value is None or isinstance(value, bool):  # 빈 값이나 참/거짓은 숫자가 아니므로
        return None                               # 못 받은 값으로 돌려준다
    text = str(value).replace(",", "").strip()    # 쉼표와 앞뒤 공백을 없앤다
    try:
        num = int(float(text))                    # "15000" → 15000
    except (ValueError, OverflowError):
        return None                               # 숫자가 아니면 못 받은 값으로 취급
    if num >= WON_THRESHOLD:                      # 원 단위로 잘못 들어왔으면 (#11)
        num = num // 10000                        # 만 원 단위로 바꿔서 단위 혼용 버그를 막는다
    return num


def to_day(text):
    # 역할: 근저당 설정일 글자를 YYYYMMDD 숫자로 바꿔 기준일과 비교할 수 있게 한다
    # 받는 것: 날짜 글자(예: "2023-05-10" 또는 "20230510")
    # 돌려주는 것: YYYYMMDD 정수 또는 None
    if text is None:                              # 빈 값이 오면
        return None                               # 못 받은 값으로 돌려준다
    parts = re.findall(r"\d+", str(text))         # 글자 속 숫자 덩어리만 뽑는다 → ["2023", "05", "10"]
    if len(parts) == 1 and len(parts[0]) == 8:    # "20230510"처럼 붙어 온 경우
        raw = parts[0]                            # 8자리 숫자 글자를 꺼낸다
        parts = [raw[:4], raw[4:6], raw[6:8]]     # 연·월·일로 나눈다
    if len(parts) < 3:                            # 연·월·일이 다 없으면
        return None                               # 못 받은 값으로 돌려준다
    year = int(parts[0])                          # 연도 숫자
    month = int(parts[1])                         # 월 숫자
    day = int(parts[2])                           # 일 숫자
    if year < 1900 or month < 1 or month > 12 or day < 1 or day > 31:  # 범위 밖 날짜면
        return None                               # 말이 안 되는 날짜도 못 받은 값으로 취급
    return year * 10000 + month * 100 + day       # 숫자로 만들면 크기 비교로 앞뒤를 알 수 있다


def find_tier(region):
    # 역할: 지역 이름으로 최우선변제 기준표의 지역 구분(서울, 과밀억제권역 등)을 찾는다
    # 받는 것: 지역 이름 글자
    # 돌려주는 것: 최우선변제 기준표의 지역 구분 이름
    if "서울" in region:         # 서울이 들어가면
        return TIER_SEOUL        # 서울 기준 적용 ("서울 관악구")
    for gun in GUN_ETC:          # 광역시 안의 군 지역은 광역시 기준에서 제외된다 (이슈 #4)
        if gun in region:
            return TIER_ETC      # 그 밖의 지역 기준 적용 (예: "부산 기장군")
    for city in CROWDED_CITIES:  # 과밀억제권역 도시 목록을 확인한다
        if city in region:
            return TIER_CROWDED  # 예: "수원시 팔달구"
    for city in METRO_CITIES:    # 광역시·특례 대상 도시를 확인한다
        if city in region:
            return TIER_METRO    # 예: "부산 중구" (서울 구 이름보다 먼저 확인해야 안 헷갈린다)
    for gu in SEOUL_GU:          # 서울 자치구 목록을 확인한다
        if gu in region:
            return TIER_SEOUL    # "관악구"처럼 구 이름만 온 경우
    return TIER_ETC              # 그 외 지역은 기타 기준 적용


def region_notes(region):
    # 역할: 동에 따라 기준이 달라지는 지역이면 '확인 필요' 안내를 만든다 (이슈 #4)
    # 받는 것: 지역 이름 글자
    # 돌려주는 것: 지역에 대한 확인 안내 문장 리스트 (없으면 빈 리스트)
    notes = []                                                   # 안내 문장을 모을 리스트
    for name in DONG_NOTES:                                      # 동에 따라 달라지는 지역을 하나씩 확인한다
        if name in region:                                       # 입력한 지역에 그 이름이 들어 있으면
            notes.append(DONG_NOTES[name])                       # 확인 필요 안내를 추가한다
    for gun in GUN_ETC:                                          # 광역시 안의 군 지역이면
        if gun in region:
            notes.append("광역시 안의 군 지역(강화·옹진·기장·달성·군위·울주)은 광역시·과밀억제권역 기준에서 제외되어 '그 밖의 지역' 기준으로 계산했습니다.")
    return notes


def normalize_house_type(house_type):
    # 역할: 집 종류를 HUG 계산 기준 두 가지(아파트·오피스텔 / 빌라·단독·다가구)로 정리한다
    # 받는 것: 집 종류 글자
    # 돌려주는 것: "아파트·오피스텔", "빌라·단독·다가구", 또는 None
    if not house_type:                                              # 빈 값이 들어오면
        return None                                                 # 못 받은 값으로 돌려준다
    text = str(house_type)                                          # 글자로 맞춘다
    if "아파트" in text or "오피스텔" in text:                      # 아파트 또는 오피스텔이면
        return "아파트·오피스텔"                                    # 시세 기준 집 종류 반환
    if "빌라" in text or "다세대" in text or "연립" in text or "단독" in text or "다가구" in text:
        return "빌라·단독·다가구"                                   # 공시가 140% 기준 집 종류 반환
    return None                                                     # 구분할 수 없으면 되묻기 대상으로 본다


def find_missing_risk(house_kind, deposit, market_price, official_price, senior_debt):
    # 역할: 위험도 계산에 필요한 값 중 빠진 것을 찾는다. 빠지면 추정하지 않고 되묻는다
    # 받는 것: 집 종류, 보증금, 시세, 공시가격, 선순위 채권
    # 돌려주는 것: 빠진 항목 이름 리스트
    missing = []                                                   # 빠진 항목 이름을 담을 리스트
    if house_kind is None:                                         # 집 종류가 없거나 불명확하면 (#13)
        missing.append("집 종류(아파트·오피스텔 / 빌라·단독·다가구)")
    if deposit is None or deposit <= 0:                            # 보증금이 없거나 0 이하이면
        missing.append("보증금")                                   # 빠진 목록에 추가
    if market_price is None or market_price <= 0:                  # 시세가 없거나 0 이하이면
        missing.append("매매 시세")                                # 0이면 나누기 오류가 나니 막는다
    if house_kind == "빌라·단독·다가구" and (official_price is None or official_price <= 0):  # 빌라 등은 공시가격이 꼭 필요 (#13)
        missing.append("공시가격")                                 # 빠진 목록에 추가
    if senior_debt is None or senior_debt < 0:                     # 선순위 채권이 없거나 음수이면
        missing.append("선순위 채권(근저당 채권최고액)")           # 근저당이 없으면 0은 괜찮다
    return missing                                                 # 빠진 항목 리스트 돌려준다


def judge_level(hug_ok, debt_ratio, jeonse_ratio):
    # 역할: HUG 가입 여부·부채비율·전세가율로 위험/주의/안전을 if문으로 판정한다
    # 받는 것: HUG 가입 가능 여부, 부채비율, 전세가율
    # 돌려주는 것: "위험", "주의", "안전" 중 하나
    if not hug_ok or debt_ratio > 80:         # HUG 가입 불가 또는 부채비율 80% 초과
        return "위험"                         # 가장 높은 위험 단계 반환
    if debt_ratio > 70 or jeonse_ratio > 70:  # 부채비율 70~80% 또는 전세가율 70% 초과
        return "주의"                         # 주의 단계 반환
    return "안전"                             # 위 조건에 해당 없으면 안전 반환


def make_reasons(total, senior_debt, hug_limit, senior_limit, hug_90_ok, hug_60_ok, debt_ratio, jeonse_ratio):
    # 역할: 판정 이유(어떤 HUG 조건·비율 기준에 걸렸는지)를 문장으로 만든다
    # 받는 것: 합계, 선순위, HUG 90% 한도, 60% 한도, 두 조건 통과 여부, 두 비율
    # 돌려주는 것: 판정 이유 문장 리스트
    reasons = []                                                                                                                  # 이유 문장을 담을 리스트
    if not hug_90_ok:                                                                                                             # HUG 90% 조건에 걸렸으면
        reasons.append("보증금+선순위 채권 " + format(total, ",") + "만 원이 HUG 한도(주택가격의 90%) " + format(round(hug_limit), ",") + "만 원을 넘어 보증보험 가입이 어렵습니다.")
    if not hug_60_ok:                                                                                                             # HUG 60% 선순위 조건에 걸렸으면
        reasons.append("선순위 채권 " + format(senior_debt, ",") + "만 원이 HUG 선순위 한도(" + format(round(senior_limit), ",") + "만 원, 보증한도의 60%)를 넘어 HUG 보증보험 가입이 어렵습니다.")
    if debt_ratio > 80:                                                                                                           # 부채비율 80% 초과면
        reasons.append("부채비율이 80%를 넘어 깡통전세 위험이 큽니다. (공식 법령 규칙이 아니라 전세 위험도 판단에 흔히 쓰는 경고 기준입니다.)")
    elif debt_ratio > 70:                                                                                                         # 부채비율 70% 초과면
        reasons.append("부채비율이 70%를 넘었습니다. (공식 법령 규칙이 아니라 흔히 쓰는 경고 기준입니다.)")
    if jeonse_ratio > 70:                                                                                                         # 전세가율 70% 초과면
        reasons.append("전세가율이 70%를 넘었습니다.")
    if len(reasons) == 0:                                                                                                         # 위험 신호가 하나도 없으면
        reasons.append("계산상 위험 신호는 없지만, 잔금일에 등기부를 다시 확인해야 합니다.")
    return reasons                                                                                                                # 이유 문장 리스트 돌려준다


def find_missing_tenant(region, deposit, day, no_mortgage):
    # 역할: 최우선변제 확인에 필요한 값 중 빠진 것을 찾는다. 빠지면 되묻는다
    # 받는 것: 지역, 만 원 단위 보증금, 근저당 날짜 숫자, 근저당 없음 여부
    # 돌려주는 것: 빠진 항목 이름 리스트
    missing = []                                                          # 빠진 항목을 모을 리스트
    if not region:                                                        # 지역이 비어 있으면
        missing.append("지역(시·구)")
    elif str(region).strip() in AMBIGUOUS_GU:                             # 서울·부산 등에 모두 있는 구 이름만 오면 (#5)
        missing.append("시·도 이름(예: 서울 " + str(region).strip() + ", 부산 " + str(region).strip() + ")")
    # [정여준 수정 · 2줄] 12/4 4ef1f39 '없어' 답과 구 이름만 온 경우 처리
    elif str(region).strip().endswith("구") and " " not in str(region).strip() and find_tier(str(region)) == TIER_ETC:  # 어느 시인지 모르는 구 이름만 온 경우
        missing.append("시 이름(예: 수원 " + str(region).strip() + ")")                  # 추정하지 않고 시 이름을 되묻는다
    if deposit is None or deposit <= 0:                                   # 보증금이 없거나 0 이하이면
        missing.append("보증금")
    if day is None and not no_mortgage:                                   # 날짜도 없고 근저당 없음도 아니면 (#3)
        missing.append("근저당 설정일(없으면 '없음')")
    return missing                                                        # 빠진 항목 리스트 돌려준다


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
    house_kind = normalize_house_type(house_type)                                  # 집 종류를 두 가지 기준으로 정리 (#13)
    deposit = to_number(deposit)                                                   # 먼저 전부 숫자로 바꾼다
    market_price = to_number(market_price)
    official_price = to_number(official_price)
    senior_debt = to_number(senior_debt)
    missing = find_missing_risk(house_kind, deposit, market_price, official_price, senior_debt)
    if len(missing) > 0:
        return {"missing": missing}                                                # 값이 빠지면 계산하지 않고 이것만 돌려준다 → 되묻기

    hug_house_price = market_price                                                 # 아파트·오피스텔은 시세를 그대로 HUG 주택가격으로 쓴다
    if house_kind == "빌라·단독·다가구":                                           # 빌라·단독·다가구는
        hug_house_price = official_price * 140 / 100                               # 공시가격 × 140%를 HUG 주택가격으로 쓴다 (#13)
    hug_limit = hug_house_price * 90 / 100                                         # 가입 조건 ①: 주택가격 × 90%
    senior_limit = hug_limit * 60 / 100                                            # 가입 조건 ②: 선순위 채권 ≤ (주택가격 × 90%) × 60% (더 엄격한 기준 적용)
    total = deposit + senior_debt                                                  # 보증금 + 선순위 채권
    hug_90_ok = total <= hug_limit                                                 # 90% 한도 통과 여부
    hug_60_ok = senior_debt <= senior_limit                                        # 60% 한도 통과 여부
    hug_ok = hug_90_ok and hug_60_ok                                               # 두 조건을 모두 만족해야 HUG 가입 가능
    debt_ratio = total * 100 / market_price                                        # 부채비율(깡통 지표). 곱하기를 먼저 해서 소수 오차를 줄인다
    jeonse_ratio = deposit * 100 / market_price                                    # 전세가율
    level = judge_level(hug_ok, debt_ratio, jeonse_ratio)
    reasons = make_reasons(total, senior_debt, hug_limit, senior_limit, hug_90_ok, hug_60_ok, debt_ratio, jeonse_ratio)
    # [정여준 수정 · 2줄] 12/5 f1a093d HUG 보증금 상한 안내
    if deposit > 50000:                                                            # 보증금 상한은 지역에 따라 달라 계산하지 않고 안내만 한다 (#19)
        reasons.append("보증금이 5억 원을 넘습니다. HUG 보증보험은 보증금이 수도권 7억 원, 그 외 지역 5억 원 이하여야 하고 이 조건은 계산에 넣지 않았으니 HUG(1566-9009)에 확인하세요.")
    return {"house_type": house_kind, "level": level, "jeonse_ratio": round(jeonse_ratio, 1), "debt_ratio": round(debt_ratio, 1),
            "hug_limit": round(hug_limit), "senior_limit": round(senior_limit), "hug_ok": hug_ok,
            "senior_debt": senior_debt, "reasons": reasons}


def is_no_mortgage(mortgage_date):
    # 역할: 근저당 설정일 답이 '근저당 없음'인지 가린다. '알 수 없음'은 없음으로 보지 않는다 (#26)
    # 받는 것: 근저당 설정일 입력값
    # 돌려주는 것: 근저당이 실제로 없는 집이면 True
    if mortgage_date is None:                                           # 빈 값이면 없음으로 보지 않는다
        return False
    text = str(mortgage_date).strip()                                   # 앞뒤 공백 정리
    for unknown in ["모르", "모름", "알 수", "확인"]:                   # 모른다는 표현이 들어 있으면
        if unknown in text:                                             # 빠진 값으로 보아 되묻는다
            return False
    return "없" in text or text == "0"                                  # 실제로 근저당이 없다는 답만 True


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
    deposit = to_number(deposit)                                          # 보증금을 만 원 단위 정수로 변환
    no_mortgage = is_no_mortgage(mortgage_date)                           # "알 수 없음"은 제외하고 근저당 없음만 인정 (#26)
    day = to_day(mortgage_date)                                           # 날짜 글자를 숫자로 변환
    missing = find_missing_tenant(region, deposit, day, no_mortgage)      # 빠진 항목 이름 리스트
    if len(missing) > 0:                                                  # 하나라도 빠졌으면
        return {"missing": missing}                                       # 계산하지 않고 되묻기로 보낸다

    tier = find_tier(str(region))                                         # 지역 구분 찾기
    area_notes = region_notes(str(region))                                # 동에 따라 다른 지역 확인 안내 (이슈 #4)
    if not no_mortgage and day < NEW_STANDARD_DAY:                        # 2023-02-21 이전 근저당이면 옛 기준이므로 (#12)
        old_notes = ["근저당 설정일이 2023-02-21 이전이라 옛 시행령 기준이 적용됩니다. 현재 기준보다 보호 금액이 낮을 수 있으므로 직접 확인이 필요합니다."] + area_notes
        return {"tier": tier, "limit": 0, "applies": False, "protected": 0, "old_standard": True, "notes": old_notes}

    limit = SMALL_TENANT_TABLE[tier][0]                                   # 소액임차인 보증금 상한
    money = SMALL_TENANT_TABLE[tier][1]                                   # 먼저 받는 금액
    applies = deposit <= limit                                            # 보증금이 상한 이하여야 소액임차인
    protected = 0                                                         # 보호 금액 초기값
    if applies:                                                           # 기준 이내이면
        protected = min(deposit, money)                                   # 보증금이 더 작으면 보증금까지만

    notes = ["실제 받는 금액은 경매 결과에 따라 달라질 수 있고, 기준표는 시행령 개정으로 바뀔 수 있습니다."] + area_notes
    if no_mortgage:                                                       # 근저당이 없는 집이면 (#3)
        notes.append("선순위 근저당이 없다면 경매에서 근저당과 배당 순서를 다툴 일이 없습니다.")
    return {"tier": tier, "limit": limit, "applies": applies, "protected": protected, "old_standard": False, "notes": notes}


TOOLS = [search_docs, analyze_risk, check_small_tenant]  # LLM에게 알려 줄 도구 3개 (함수 이름·설명문이 LLM에게 전달된다)
TOOL_BY_NAME = {}                                        # 도구 이름 → 함수. LLM이 이름을 말하면 이 표로 실제 함수를 찾는다
for tool in TOOLS:
    TOOL_BY_NAME[tool.__name__] = tool