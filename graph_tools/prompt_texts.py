# prompt_texts.py  [하민우] 글자 모음. 프롬프트·면책 문구·판정별 안내와, 도구 결과·LLM 답을 글자로 다듬는 함수들 (question_flow.py가 가져다 쓴다)
# 역할: 프롬프트·면책 문구·특약 문구와, 결과를 글자로 다듬는 함수 모음
# 흐름: question_flow.py가 불러 씀 → risk_text/tenant_text(계산 요약), build_side_guide(오른쪽 패널), safe_clauses(특약)
# [정여준 수정] 표시가 붙은 곳은 정여준이 AI(Claude Code) 도움으로 고친 부분입니다. 표시 아래 이어진 줄이 해당하며, 지운 줄은 git show 커밋번호로 봅니다.

SYSTEM_PROMPT = """너는 첫 전세를 구하는 사회초년생을 돕는 '전세가드'다.
1. 초보자가 알아듣게 쉬운 말로 설명한다.
2. 금액·위험 판단은 반드시 도구로 하고, 직접 계산하지 않는다.
3. 값이 없으면 추정하지 말고 되묻는다.
4. 문서에 없는 내용은 모른다고 답한다."""

DISCLAIMER = "\n\n---\n※ 변호사 자문이 아닌 공식 자료 기반 정보 안내입니다. 대한법률구조공단(132)·HUG 전세피해지원센터에서 확인하세요. (자료 기준: 안내서 2025.8~9, 법령 2026.7.1 시행, HUG 2026.12 확인)"

LEVEL_GUIDE = {  # 판정별로 답변에 꼭 넣을 내용
    "안전": "기본 체크리스트를 알려주고, 안전해도 잔금일에 등기부를 다시 확인하라고 안내해라.",
    "주의": "체크리스트와 함께 더 확인할 서류를 알려주고, 잔금일 등기부 재확인도 안내해라.",
    # [정여준 수정 · 2줄] 12/4 6eac3de 낱말로 바로 분류, 특약은 코드가 붙임 / 12/4 e1a7c01 점검 검색어 고정, '안전' 단정 금지
    "위험": "체크리스트와 계약 당일 행동 순서를 알려주고 계약 보류를 권장한다고 분명히 말해라.",
    "없음": "도구 계산 결과를 쉬운 말로 풀어서 설명해라. '안전하다'고 단정하지 마라. 먼저 받는 것은 보증금의 일부이고 나머지는 못 받을 수 있다고 말해라.",
}

LEVEL_QUERY = {  # 판정별로 안내서에서 찾을 내용 (search_docs에 넣는 검색어)
    "안전": "전세계약 체크리스트 잔금일 등기부 재확인",
    "주의": "전세계약 체크리스트 추가 확인 서류",
    "위험": "선순위 근저당 말소 특약 잔금 등기부 재확인",
    "없음": "소액임차인 최우선변제 대항력 확정일자",
}

# [정여준 수정 · 2줄] 12/4 e1a7c01 점검 검색어 고정, '안전' 단정 금지
# 점검 질문을 그대로 검색하면 카드 키·청소 같은 생활 특약 조각(A to Z p.49)이 걸려서, 대신 이 말로 찾는다
CHECK_QUERY = "계약 당일 체크리스트 서명 영수증 등기부 재확인"

EMPTY_SIDE_GUIDE = "집 조건(보증금·시세·공시가·근저당)을 입력하면, 상황에 맞는 **체크리스트**와 **특약 문구**가 여기에 생성됩니다."

# 특약 문구 모음. 말소·담보권 설정 금지 특약은 문서에 근거가 있고(표준계약서 p.2, 종합안내서 p.31·38: 전입신고·확정일자 다음날까지 담보권 설정 금지),
# 보증보험·세금 특약은 근거가 없어 '참고용 예시'로 안내한다.
CLAUSE_REMOVE = "**선순위 말소 특약**: \"임대인은 잔금 지급과 동시에 기존 근저당권을 전액 상환·말소하기로 하며, 미이행 시 계약을 해제하고 계약금을 반환한다.\""
CLAUSE_NO_CHANGE = "**담보권 설정 금지 특약**: \"임대인은 임차인의 전입신고·확정일자 다음날까지 해당 주택에 새로운 근저당 등 담보권을 설정하지 않으며, 위반 시 계약을 해제하고 계약금을 배액 배상한다.\""
CLAUSE_HUG = "**전세보증보험 특약(참고용)**: \"임차인의 전세보증금반환보증 가입이 임대인 또는 목적물의 하자로 거절될 경우, 임차인은 본 계약을 해제할 수 있고 임대인은 계약금을 즉시 반환한다.\""
CLAUSE_TAX = "**세금 체납 해제 특약(참고용)**: \"임대인의 국세·지방세 체납 사실이 확인될 경우 임차인은 본 계약을 해제할 수 있고 임대인은 계약금을 즉시 반환한다.\""
CLAUSE_NOTE = "\n\n> 위 문구는 참고용 예시입니다. 실제 계약서에 넣기 전에 공인중개사·대한법률구조공단(132)에 확인하세요."


def clause_text(clauses):
    # 역할: 특약 문구에 번호와 '참고용' 안내를 붙인다
    # 받는 것: 특약 문구 리스트
    # 돌려주는 것: 번호를 붙이고 참고용 안내를 단 특약 글자
    lines = []                                         # 번호를 붙인 특약 줄을 담을 리스트
    number = 1                                         # 특약 번호는 1부터 시작한다
    for clause in clauses:                             # 특약을 하나씩 꺼낸다
        lines.append(str(number) + ". " + clause)      # "1. 특약 문구" 모양으로 붙인다
        number = number + 1                            # 다음 번호로 넘어간다
    return "### 추천 특약 문구\n" + "\n".join(lines) + CLAUSE_NOTE


def risk_guide(risk):
    # 역할: 위험도 판정 결과에 맞는 체크리스트와 특약을 만든다
    # 받는 것: analyze_risk 결과 딕셔너리
    # 돌려주는 것: (안내 제목, 체크리스트 항목 리스트, 특약 문구 글자)
    level = risk["level"]                                                        # 위험 / 주의 / 안전 판정
    header = "### [" + level + " 판정] 조건 맞춤 체크리스트 · 특약"             # 상단 제목
    checklist = []                                                               # 네모박스 체크리스트 항목을 모을 리스트
    clauses = []                                                                 # 상황별 추천 특약 문구를 모을 리스트
    if not risk["hug_ok"]:                                                       # HUG 가입 조건 미충족 
        checklist.append("HUG 가입 조건(주택가격 90% 한도 또는 선순위 60%) 미충족 — 계약 보류 검토")
        checklist.append("임대인에게 보증금 감액 또는 선순위 근저당 말소 가능 여부 확인")
        clauses.append(CLAUSE_HUG)
    if risk["debt_ratio"] > 80:                                                  # 부채비율 80% 초과면
        checklist.append("부채비율 80% 초과(깡통전세 위험) — 주변 실제 매매가·경매 낙찰가 추가 확인")
    if risk["jeonse_ratio"] > 70:                                                # 전세가율 70% 초과면
        checklist.append("전세가율 70% 초과 — 국토부 실거래가 공개시스템으로 최근 시세 재확인")
    if level != "안전" and risk.get("senior_debt", 1) > 0:                       # 선순위 채권이 있을 때만 말소 특약을 붙인다 (#20)
        clauses.append(CLAUSE_REMOVE)
    checklist.append("임대인 신분증·국세 및 지방세 완납증명서 확인")
    checklist.append("잔금 당일 등기부등본 재발급 후 새로운 근저당·가압류 여부 확인")
    checklist.append("잔금일 당일 전입신고 및 확정일자 즉시 신청")
    clauses.append(CLAUSE_NO_CHANGE)
    return header, checklist, clause_text(clauses)


def tenant_guide(tenant):
    # 역할: 최우선변제 확인 결과에 맞는 체크리스트와 특약을 만든다
    # 받는 것: check_small_tenant 결과 딕셔너리
    # 돌려주는 것: (안내 제목, 체크리스트 항목 리스트, 특약 문구 글자)
    header = "### [최우선변제 확인] 조건 맞춤 체크리스트 · 특약"
    checklist = []                                                               # 체크리스트 항목을 모을 리스트
    if tenant.get("old_standard"):                                               # 2023-02-21 이전 근저당이면
        checklist.append("2023-02-21 이전 근저당 설정일 기준 옛 소액임차인 기준표 직접 확인")
    elif not tenant["applies"]:                                                  # 소액임차인 상한 초과이면
        checklist.append("소액임차인 보증금 상한 초과 — 최우선변제 보호가 어려우므로 전세보증보험 가입 가능 여부 확인")
    else:                                                                        # 소액임차인 해당이면
        checklist.append("경매 시 선순위 근저당과 배당 순위 확인 (보호금액 한도 내 배당 여부 점검)")
    checklist.append("등기부등본 을구에서 최초 근저당 설정일 정확히 재확인")
    checklist.append("잔금일 당일 전입신고 및 확정일자 완료 (대항력·우선변제권 확보)")
    return header, checklist, clause_text([CLAUSE_NO_CHANGE, CLAUSE_HUG])


def tax_guide():
    # 역할: 세금 체납 질문에 직접 조회 대신 확인할 항목과 특약을 만든다
    # 받는 것: 없음
    # 돌려주는 것: (안내 제목, 체크리스트 항목 리스트, 특약 문구 글자)
    header = "### [세금·신용 확인] 맞춤 체크리스트 · 특약"
    checklist = ["안심전세앱에서 임대인 관련 정보 및 주변 시세 확인",
                 "임대인에게 국세·지방세 납세증명서(완납증명서) 제시 요청",
                 "계약 전 미납국세 열람 신청 동의 여부 확인"]
    return header, checklist, clause_text([CLAUSE_TAX])


def contract_guide():
    # 역할: 계약 직전 점검 질문에 기본 체크리스트와 특약 3개를 만든다
    # 받는 것: 없음
    # 돌려주는 것: (안내 제목, 체크리스트 항목 리스트, 특약 문구 글자)
    header = "### [계약 전 점검] 맞춤 체크리스트 · 특약"
    checklist = ["등기부등본 갑구(실소유자 일치 여부) 및 을구(근저당·신탁 여부) 확인",
                 "건축물대장 열람으로 위반건축물·근린생활시설 여부 확인",
                 "임대인 신분증·국세 및 지방세 완납증명서 확인",
                 "잔금 당일 등기부 재확인 후 전입신고·확정일자·전세보증보험 신청"]
    return header, checklist, clause_text([CLAUSE_HUG, CLAUSE_NO_CHANGE, CLAUSE_REMOVE])


def build_side_guide(kind, results, message, waiting):
    # 역할: 질문 종류와 도구 결과에 맞는 함수를 골라 오른쪽 패널 내용을 만든다
    # 받는 것: 질문 종류, 도구 실행 결과 딕셔너리, 사용자 질문 글, 되묻기 대기 여부
    # 돌려주는 것: (안내 제목 글자, 체크리스트 항목 리스트, 특약 문구 글자)
    if waiting:                                                                  # 아직 빠진 값을 되묻는 중이면
        return ("입력하신 조건을 확인 중입니다. 빠진 값을 알려주시면 맞춤 체크리스트와 특약을 생성합니다.", [], "")
    risk = results.get("analyze_risk")                                           # 위험도 계산 결과 꺼내기
    tenant = results.get("check_small_tenant")                                   # 최우선변제 확인 결과 꺼내기
    if isinstance(risk, dict) and "level" in risk:                               # 위험도 계산이 완료된 경우
        return risk_guide(risk)
    if isinstance(tenant, dict) and "tier" in tenant:                            # 최우선변제 확인이 완료된 경우
        return tenant_guide(tenant)
    if kind == "조회불가":                                                       # 집주인 세금 체납 등 조회 불가 요청인 경우
        return tax_guide()
    if "체크리스트" in message or "특약" in message:                            # 계약 점검용 체크리스트·특약을 직접 요청한 경우
        return contract_guide()
    return EMPTY_SIDE_GUIDE, [], ""                                              # 단순 용어 질문이면 아직 생성하지 않는다

# [정여준 수정 · 12줄] 12/6 d1fbe31 특약 지시문 다시 씀 / 12/4 6eac3de 낱말로 바로 분류, 특약은 코드가 붙임
# 특약을 LLM이 새로 쓰면 문서와 다른 기간·생활 특약이 섞여서, 특약 문구는 쓰지 말라고 하고 아래 검증된 문구를 코드가 붙인다
# 지시를 잘 지키도록 프롬프트의 맨 끝에 붙인다. '한 문장만 써라'고 하면 뜻 설명까지 빼먹거나 "문구가 없다"고 덧붙여서, 빼라고만 한다
NO_CLAUSE_GUIDE = ("\n\n[마지막 규칙: 꼭 지켜라] 계약서에 넣을 특약 문구와 따옴표 예문은 프로그램이 답 아래에 따로 붙인다. "
                   "너는 특약 문구를 쓰지 말고, 특약 문구 항목이나 제목도 만들지 마라. 특약 문구가 없다, 모른다, 적지 않는다는 말도 하지 마라. "
                   "질문의 나머지(뜻, 이유, 체크리스트, 확인할 것)에는 빠짐없이 답해라. 특약의 뜻을 물으면 그 뜻은 설명해라. "
                   "담보권 설정 금지 기간은 '전입신고·확정일자 다음날까지'이고, '일주일 뒤'는 등기부를 다시 확인하는 시점이다.")


def safe_clauses(has_senior_debt=True):
    # 역할: 답변 아래에 붙일 검증된 특약 문구를 만든다. 선순위가 0원이면 말소 특약을 뺀다 (#20)
    # 받는 것: 선순위 채권 존재 여부(기본 True)
    # 돌려주는 것: 보증금을 지키는 특약과 근거 쪽수 글자
    clauses = [CLAUSE_NO_CHANGE]                                                 # 담보권 설정 금지 특약은 항상 포함
    if has_senior_debt:                                                          # 선순위 근저당이 있을 때만
        clauses = [CLAUSE_REMOVE, CLAUSE_NO_CHANGE]                              # 선순위 말소 특약을 함께 붙인다
    return clause_text(clauses) + " (근거: A to Z p.47, 표준계약서 p.2, 종합안내서 p.31)"


def missing_guide(missing):
    # 역할: 빠진 값(시세·공시가격·등기부)을 어디서 확인하는지 안내 문장을 만든다 (#26)
    # 받는 것: 빠진 항목 이름 리스트
    # 돌려주는 것: 시세·공시가격·등기부 확인 방법 안내 글자
    hints = []                                                                   # 중복 없이 안내 문구를 담을 리스트
    joined = " ".join(missing)                                                   # 빠진 항목 이름을 하나로 묶는다
    if "공시가격" in joined:
        hints.append("- **공시가격 확인**: 부동산공시가격알리미(realtyprice.kr)에서 주소로 조회할 수 있습니다.")
    if "시세" in joined:
        hints.append("- **매매 시세 확인**: 국토부 실거래가 공개시스템(rt.molit.go.kr), KB부동산, 안심전세앱에서 확인할 수 있습니다.")
    if "선순위" in joined or "근저당" in joined:
        hints.append("- **근저당 금액·설정일 확인**: 인터넷등기소(iros.go.kr)에서 등기부등본 '을구'를 확인하세요. (근저당이 실제로 없는 집이면 '근저당 없음'이라고 알려주세요.)")
    if len(hints) == 0:
        return ""
    return "\n\n**어디서 확인하나요?**\n" + "\n".join(hints)


CLASSIFY_PROMPT = """다음 질문의 종류를 한 단어로만 답해라.
용어: 전세 용어·서류·절차·특약을 묻는 질문 (공시가격·시세·등기부 확인 방법 질문 포함)
위험도: 금액으로 위험도를 계산하거나 최우선변제 여부를 묻는 질문
조회불가: 집주인의 세금 체납·신용·개인정보 조회를 요구하는 질문
질문: """


def clean(text):
    # 역할: Gemini 응답(글자 또는 리스트)을 앞뒤 공백 없는 글자 하나로 정리한다
    # 받는 것: LLM이 돌려준 글자 또는 조각 리스트
    # 돌려주는 것: 앞뒤 공백을 정리한 글자
    if text is None:                           # 빈 값이 오면
        return ""                              # 빈 글자를 돌려준다
    if isinstance(text, list):                 # Gemini는 답을 조각 리스트로 줄 때가 있다
        pieces = []                            # 글자 조각을 모을 리스트
        for part in text:                      # 조각을 하나씩 꺼낸다
            if isinstance(part, dict):         # 딕셔너리 조각이면
                pieces.append(part.get("text", ""))  # text 키만 꺼내 붙인다
            else:                              # 그 외 자료형이면
                pieces.append(str(part))       # 글자로 바꿔 붙인다
        text = "".join(pieces)                 # 조각을 하나의 글자로 합친다
    return text.strip()                        # 앞뒤 공백을 정리해 돌려준다


def risk_text(result):
    # 역할: analyze_risk 결과를 화면용 요약으로 만든다. 숫자와 판정은 LLM이 바꾸지 못한다
    # 받는 것: analyze_risk 결과 딕셔너리
    # 돌려주는 것: 화면에 보여 줄 판정·비율 요약 글자
    hug = "가입 불가"                                                        # 기본값은 가입 불가
    if result["hug_ok"]:                                                     # HUG 두 조건을 모두 통과하면
        hug = "가입 가능"                                                    # 가입 가능으로 바꾼다
    lines = ["**판정: " + result["level"] + "**",                            # 판정 결과 줄
             "- 집 종류: " + result.get("house_type", "미지정"),             # 집 종류 줄 (#13)
             "- 전세가율: " + str(result["jeonse_ratio"]) + "%",             # 전세가율 줄
             "- 부채비율(깡통 지표): " + str(result["debt_ratio"]) + "%",   # 부채비율 줄
             "- HUG 가입 한도(90%): " + format(result["hug_limit"], ",") + "만 원 (" + hug + ")",
             "- HUG 선순위 한도(60%): " + format(result.get("senior_limit", 0), ",") + "만 원"]
    for reason in result["reasons"]:                                         # 판정 이유를 하나씩 꺼낸다
        lines.append("- " + reason)                                          # 이유 줄 추가
    if result["level"] == "위험":                                            # 판정이 위험이면
        lines.append("- **계약 보류를 권장합니다.**")                        # LLM이 빼먹어도 항상 들어가게 한다
    return "\n".join(lines)                                                  # 줄바꿈으로 합쳐 돌려준다


def tenant_text(result):
    # 역할: check_small_tenant 결과를 화면용 요약으로 만든다
    # 받는 것: check_small_tenant 결과 딕셔너리
    # 돌려주는 것: 화면에 보여 줄 최우선변제 요약 글자
    if result.get("old_standard"):                                                         # 2023-02-21 이전 근저당이면 (#12)
        lines = ["**최우선변제 확인: 확인 필요 (2023-02-21 이전 근저당)**",              # 옛 기준이라 단정하지 않는다
                 "- 지역 구분: " + result["tier"]]                                         # 지역 구분 줄
        for note in result["notes"]:                                                       # 안내 문구를 하나씩 꺼낸다
            lines.append("- " + note)                                                      # 안내 문구 추가
        return "\n".join(lines)                                                            # 줄바꿈으로 합쳐 돌려준다
    answer = "해당 안 됨"                                                                  # 기본값은 해당 안 됨
    if result["applies"]:                                                                  # 소액임차인 기준 이내면
        answer = "해당"                                                                    # 해당으로 바꾼다
    lines = ["**최우선변제 확인: " + answer + "**",                                        # 확인 결과 줄
             "- 지역 구분: " + result["tier"],                                             # 지역 구분 줄
             "- 소액임차인 보증금 상한: " + format(result["limit"], ",") + "만 원",        # 보증금 상한 줄
             "- 먼저 받을 수 있는 금액: " + format(result["protected"], ",") + "만 원"]    # 최우선변제 금액 줄
    for note in result["notes"]:                                                           # 주의 문구를 하나씩 꺼낸다
        lines.append("- " + note)                                                          # 주의 문구 추가
    return "\n".join(lines)                                                                # 줄바꿈으로 합쳐 돌려준다