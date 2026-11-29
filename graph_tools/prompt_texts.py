# prompt_texts.py  [B] 글자 모음. 프롬프트·면책 문구·판정별 안내와, 도구 결과·LLM 답을 글자로 다듬는 함수들 (question_flow.py가 가져다 쓴다)

SYSTEM_PROMPT = """너는 첫 전세를 구하는 사회초년생을 돕는 '전세가드'다.
1. 초보자가 알아듣게 쉬운 말로 설명한다.
2. 금액·위험 판단은 반드시 도구로 하고, 직접 계산하지 않는다.
3. 값이 없으면 추정하지 말고 되묻는다.
4. 문서에 없는 내용은 모른다고 답한다."""

DISCLAIMER = "\n\n---\n※ 변호사 자문이 아닌 공식 자료 기반 정보 안내입니다. 대한법률구조공단(132)·HUG 전세피해지원센터에서 확인하세요. (자료 기준일: 2026-11)"

LEVEL_GUIDE = {  # 판정별로 답변에 꼭 넣을 내용
    "안전": "기본 체크리스트를 알려주고, 안전해도 잔금일에 등기부를 다시 확인하라고 안내해라.",
    "주의": "체크리스트와 함께 더 확인할 서류를 알려주고, 잔금일 등기부 재확인도 안내해라.",
    "위험": "체크리스트, 특약 문구, 계약 당일 행동 순서를 알려주고 계약 보류를 권장한다고 분명히 말해라.",
    "없음": "도구 계산 결과를 쉬운 말로 풀어서 설명해라.",
}

LEVEL_QUERY = {  # 판정별로 안내서에서 찾을 내용 (search_docs에 넣는 검색어)
    "안전": "전세계약 체크리스트 잔금일 등기부 재확인",
    "주의": "전세계약 체크리스트 추가 확인 서류",
    "위험": "전세사기 예방 특약 문구 계약 당일 행동",
    "없음": "소액임차인 최우선변제 대항력 확정일자",
}

CLASSIFY_PROMPT = """다음 질문의 종류를 한 단어로만 답해라.
용어: 전세 용어·서류·절차·특약을 묻는 질문
위험도: 금액으로 위험도를 계산하거나 최우선변제 여부를 묻는 질문
조회불가: 집주인 세금 체납 같은 개인 정보 조회를 요구하는 질문
질문: """


def clean(text):                           # LLM 답(글자 또는 조각 리스트)을 받아 <think> 생각 부분을 지운 깔끔한 글자로 돌려줌
    if isinstance(text, list):             # Gemini는 답을 조각 리스트로 줄 때가 있다
        pieces = []
        for part in text:
            if isinstance(part, dict):
                pieces.append(part.get("text", ""))
            else:
                pieces.append(str(part))
        text = "".join(pieces)
    if "</think>" in text:
        text = text.split("</think>")[-1]  # 생각 과정은 버리고 뒤쪽 답만 쓴다
    return text.strip()


def risk_text(result):                                 # analyze_risk 결과(딕셔너리)를 받아 화면에 그대로 보여 줄 계산 결과 글을 돌려줌
    hug = "가입 불가"
    if result["hug_ok"]:
        hug = "가입 가능"
    lines = ["**판정: " + result["level"] + "**",
             "- 전세가율: " + str(result["jeonse_ratio"]) + "%",
             "- 부채비율(깡통 지표): " + str(result["debt_ratio"]) + "%",
             "- HUG 가입 한도: " + format(result["hug_limit"], ",") + "만 원 (" + hug + ")"]
    for reason in result["reasons"]:
        lines.append("- " + reason)
    if result["level"] == "위험":
        lines.append("- **계약 보류를 권장합니다.**")  # 판정이 위험이면 LLM이 빼먹어도 항상 들어가게 한다
    return "\n".join(lines)


def tenant_text(result):  # check_small_tenant 결과(딕셔너리)를 받아 화면에 그대로 보여 줄 계산 결과 글을 돌려줌
    answer = "해당 안 됨"
    if result["applies"]:
        answer = "해당"
    lines = ["**최우선변제 확인: " + answer + "**",
             "- 지역 구분: " + result["tier"],
             "- 소액임차인 보증금 상한: " + format(result["limit"], ",") + "만 원",
             "- 먼저 받을 수 있는 금액: " + format(result["protected"], ",") + "만 원"]
    for note in result["notes"]:
        lines.append("- " + note)
    return "\n".join(lines)
