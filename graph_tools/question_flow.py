# question_flow.py  [하민우] LangGraph 에이전트. 분류 → (문서 답변 | 조회 불가 안내 | 도구 실행 → 정보 확인 → 되묻기 또는 판정별 답변)
# 역할: LangGraph 에이전트. 질문을 나누고 도구를 부르고 답을 만든다
# 흐름: chat() → classify → (rag_answer | refuse | run_tools → route_info → ask 또는 answer_by_level) → finish
# [정여준 수정] 표시가 붙은 곳은 정여준이 AI(Claude Code) 도움으로 고친 부분입니다. 표시 아래 이어진 줄이 해당하며, 지운 줄은 git show 커밋번호로 봅니다.
import uuid  # 새 대화 번호 만들기
from typing import TypedDict
from dotenv import load_dotenv
from langgraph.graph import StateGraph, START, END
from langgraph.checkpoint.memory import MemorySaver
from rag_llm.select_model import GEMINI_MODEL, get_llm
from rag_llm.search_documents import search_docs
from graph_tools.risk_calculator import TOOLS, TOOL_BY_NAME, to_number, SEOUL_GU, AMBIGUOUS_GU, CROWDED_CITIES, METRO_CITIES
# [정여준 수정 · 1줄] 12/4 e1a7c01 점검 검색어 고정, '안전' 단정 금지
from graph_tools.prompt_texts import SYSTEM_PROMPT, DISCLAIMER, LEVEL_GUIDE, LEVEL_QUERY, CLASSIFY_PROMPT, EMPTY_SIDE_GUIDE, NO_CLAUSE_GUIDE, CHECK_QUERY, clean, risk_text, tenant_text, build_side_guide, safe_clauses, missing_guide

load_dotenv()                                                                                                    # .env의 GEMINI_API_KEY 값을 읽어 온다
thread = {"id": "1"}                                                                                             # 지금 대화의 번호. 번호가 같으면 MemorySaver가 앞 대화를 기억한다
last_run = {"steps": [], "tools": [], "tool_logs": [], "model": "",
            # [정여준 수정 · 1줄] 12/5 6a7d8b9 패널 유지, 오류 시 초기화, 빠진 최우선변제 안내, 정리
            "side_header": EMPTY_SIDE_GUIDE, "checklist": [], "clauses": "", "side_changed": True,
            "has_calc_panel": False, "has_senior_debt": True}                                                    # app.py가 화면에 보여 주려고 읽어 가는 마지막 실행 정보


class State(TypedDict, total=False):  # 상태 딕셔너리에 들어갈 키 이름 목록 (클래스 모양이지만 키 선언일 뿐)
    question: str                     # 이번에 들어온 질문
    messages: list                    # 지금까지의 대화 (사용자·AI 말)
    kind: str                         # 질문 종류: 용어 / 위험도 / 조회불가
    waiting: bool                     # True면 되묻고 답을 기다리는 중
    results: dict                     # 도구 이름 → 도구 결과
    note: str                         # 도구를 고르지 않았을 때 LLM이 한 말
    steps: list                       # 지나온 단계 (화면 표시용)
    tools: list                       # 호출한 도구 이름 (화면 표시용)
    tool_logs: list                   # 어떤 도구를 어떤 값으로 어떻게 썼는지 상세 로그
    level: str                        # 마지막 위험 판정 단계(위험/주의/안전/없음)
    answer: str                       # 화면에 보여 줄 최종 답


def ask_llm(prompt):
    # 역할: LLM에 프롬프트를 보내고 응답을 정리해 돌려준다
    # 받는 것: 프롬프트 글자
    # 돌려주는 것: 깔끔하게 다듬은 LLM 응답 글자
    return clean(get_llm().invoke(prompt).content)  # 모델을 불러 답을 받고 글자로 다듬는다


def finish(state, body, steps, tools, tool_logs=None, level=None):
    # 역할: 모든 답변의 마무리: 대화 기록 저장, 면책 문구 부착, 단계·도구 로그 정리
    # 받는 것: 상태 딕셔너리, 답 본문, 추가 단계 리스트, 추가 도구 리스트, 추가 도구 로그 리스트, 판정 단계
    # 돌려주는 것: 갱신된 상태 딕셔너리
    if tool_logs is None:                                                     # 추가 상세 로그가 없으면
        tool_logs = []                                                        # 빈 리스트로 둔다
    if level is None:                                                         # 판정 단계가 따로 없으면
        level = state.get("level", "없음")                                    # 기존 판정 단계를 유지한다
    messages = state["messages"] + [{"role": "assistant", "content": body}]   # 다음 질문 때 LLM이 볼 수 있게 기록
    return {"messages": messages, "answer": body + DISCLAIMER, "waiting": False,
            "steps": state["steps"] + steps, "tools": state["tools"] + tools,
            "tool_logs": state.get("tool_logs", []) + tool_logs, "level": level}


QUESTION_WORDS = ["?", "알려", "뭐", "어떻게", "왜", "줘"]                                       # 이런 말이 있으면 되묻기 답이 아니라 새 질문이다
# [정여준 수정 · 1줄] 12/4 4ef1f39 '없어' 답과 구 이름만 온 경우 처리
ANSWER_WORDS = ["서울", "아파트", "오피스텔", "빌라", "다세대", "연립", "단독", "다가구", "없"]  # 되묻기 답에 자주 나오는 말 (집 종류·시도·근저당 "없음/없어")
PLACES = SEOUL_GU + AMBIGUOUS_GU + CROWDED_CITIES + METRO_CITIES                                 # 지역 이름 목록 (risk_calculator.py의 목록을 이어 붙인다)


def is_short_answer(question):
    # 역할: 입력이 되묻기에 대한 짧은 답(날짜·금액·집 종류·지역)인지, 새 질문인지 구별한다
    # 받는 것: 사용자 입력 글
    # 돌려주는 것: 되묻기에 대한 짧은 답(날짜·금액·집 종류·지역)이면 True
    text = question.strip()                                                                  # 앞뒤 공백을 없앤다
    if len(text) > 25:                                                                       # 길면 새 질문으로 본다
        return False
    for word in QUESTION_WORDS:                                                              # 질문하는 말이 있으면
        if word in text:
            return False                                                                     # 새 질문으로 본다
    for word in ANSWER_WORDS:                                                                # 집 종류·시도·"없음"이 들어 있으면
        if word in text:
            return True
    for place in PLACES:                                                                     # 지역 이름이 들어 있으면
        if place in text:
            return True
    # [정여준 수정 · 2줄] 12/4 4ef1f39 '없어' 답과 구 이름만 온 경우 처리
    if text.endswith("구"):                                                                  # "영통구"처럼 구 이름만 답한 경우
        return True
    for char in text:                                                                        # 글자를 하나씩 확인한다
        if char.isdigit():                                                                   # 숫자(날짜·금액)가 들어 있으면
            return True
    return False                                                                             # 어디에도 해당하지 않으면 새 질문으로 본다


# [정여준 수정 · 15줄] 12/4 6eac3de 낱말로 바로 분류, 특약은 코드가 붙임
def quick_kind(question):
    # 역할: 낱말만 보고 분명한 질문이면 바로 종류를 정한다. LLM 분류 호출을 아껴 시간과 한도를 줄인다
    # 받는 것: 사용자 질문 글
    # 돌려주는 것: 말만 보고 분명하면 질문 종류, 애매하면 빈 글자
    has_number = False                                                                       # 숫자(금액)가 있는지
    for char in question:
        if char.isdigit():
            has_number = True
    if "조회" in question and ("체납" in question or "신용" in question):                    # 남의 세금·신용 조회 요청
        return "조회불가"
    if has_number and ("안전" in question or "최우선" in question or "깡통" in question):    # 금액을 주고 판정을 묻는 질문
        return "위험도"
    if not has_number and ("뜻" in question or "특약" in question or "체크리스트" in question):  # 용어·서류 질문
        return "용어"
    if ("공시가격" in question or "공시가" in question or "시세" in question or "근저당" in question) and "체납" not in question and "세금" not in question:
        if "어디" in question or "몰라" in question or "모르" in question or "보는" in question or "확인" in question:
            return "용어"                                                                    # 확인 방법 질문은 조회불가가 아니라 안내 답변으로 (#26)
    return ""                                                                                # 애매하면 LLM에게 맡긴다


def classify(state):
    # 역할: 질문을 용어·위험도·조회불가로 나눈다 (LangGraph 첫 노드)
    # 받는 것: 상태 딕셔너리
    # 돌려주는 것: 질문 종류(용어·위험도·조회불가)가 담긴 상태 딕셔너리
    messages = state.get("messages", []) + [{"role": "user", "content": state["question"]}]  # 이번 질문을 대화 기록에 추가
    kind = state.get("kind", "")                                                             # 직전 대화의 질문 종류를 꺼낸다
    keep_kind = state.get("waiting") and is_short_answer(state["question"])                  # 되묻기에 대한 짧은 답이면 종류를 그대로 둔다 (LLM 호출도 아낀다)
    if not keep_kind:                                                                        # 새 질문이면 되묻는 중이어도 매번 새로 분류한다
        # [정여준 수정 · 2줄] 12/4 6eac3de 낱말로 바로 분류, 특약은 코드가 붙임
        kind = quick_kind(state["question"])                                                # 분명한 질문은 바로 정한다
    if not keep_kind and kind == "":                                                        # 애매할 때만 LLM에게 묻는다
        answer = ask_llm(CLASSIFY_PROMPT + state["question"])                                # LLM에게 질문 종류를 물어본다
        kind = "용어"                                                                        # 애매하면 문서 답변으로 정한다
        if "조회불가" in answer:                                                             # 개인 정보 조회 요구면
            kind = "조회불가"
        elif "위험도" in answer:                                                             # 금액 계산·최우선변제 질문이면
            kind = "위험도"
    return {"messages": messages, "kind": kind, "results": {}, "note": "", "steps": ["질문 분류: " + kind], "tools": [], "tool_logs": [], "level": "없음"}


def route_kind(state):
    # 역할: 질문 종류에 따라 다음 노드(문서 답변·조회 불가·도구 실행)를 고른다
    # 받는 것: 상태 딕셔너리
    # 돌려주는 것: 다음에 실행할 노드 이름 글자
    if state["kind"] == "조회불가":  # 조회 불가 질문이면
        return "refuse"              # 거절 안내 노드로 이동
    if state["kind"] == "위험도":    # 위험도·최우선변제 질문이면
        return "run_tools"           # 도구 실행 노드로 이동
    return "rag_answer"              # 나머지는 문서 검색 답변 노드로 이동


# [정여준 수정 · 9줄] 12/4 4f04430 앞 대화 전달, 특약 추가 검색
def last_answer(messages):
    # 역할: 바로 앞 AI 답의 앞부분을 꺼낸다. 이어지는 질문에서 앞의 판정을 잊지 않게 한다
    # 받는 것: 대화 기록 리스트
    # 돌려주는 것: 바로 앞 AI 답의 앞부분 500자 (없으면 빈 글자)
    text = ""                                                                                  # 앞 답이 없으면 빈 글자
    for message in messages:                                                                   # 대화를 처음부터 훑는다
        if message["role"] == "assistant":                                                     # AI가 한 말이면
            text = message["content"]                                                          # 가장 마지막 것이 남는다
    return text[:500]                                                                          # 판정이 적힌 앞부분만 쓴다


def rag_answer(state):
    # 역할: 용어·서류·특약 질문을 공식 안내서 조각과 앞 대화를 근거로 설명한다 (노드)
    # 받는 것: 상태 딕셔너리
    # 돌려주는 것: 문서 근거 기반 설명이 담긴 완료 상태
    # [정여준 수정 · 20줄] 12/4 e1a7c01 점검 검색어 고정, '안전' 단정 금지 / 12/4 4f04430 앞 대화 전달, 특약 추가 검색 / 12/4 6eac3de 낱말로 바로 분류, 특약은 코드가 붙임
    query = state["question"]                                                                  # 보통은 질문 그대로 검색한다
    if "체크리스트" in query or "특약 문구" in query:                                          # 계약 전 점검 질문이면
        query = CHECK_QUERY                                                                    # 생활 특약이 안 걸리는 검색어로 바꾼다
    docs = search_docs(query)                                                                  # 공식 안내서에서 비슷한 조각 3개를 찾는다
    logs = [format_tool_log("search_docs", {"query": query[:60]}, docs)]                       # 검색 도구 상세 로그 생성
    guide = "안내서 조각에 있는 내용만 근거로 짧게 답하고, 끝에 출처(문서명·쪽수)를 적어라."
    if "특약" in state["question"]:                                                            # 특약을 물으면 보증금 보호 특약도 찾는다
        more = search_docs(LEVEL_QUERY["위험"])                                                # 근저당 말소·담보권 설정 금지 조각
        docs = docs + "\n\n" + more
        logs.append(format_tool_log("search_docs", {"query": LEVEL_QUERY["위험"]}, more))
    before = last_answer(state["messages"])                                                    # 앞에서 한 답
    history = ""
    if before != "":                                                                           # 이어지는 질문이면
        history = "\n\n[앞 대화]\n" + before
        guide = guide + " 앞 대화의 판정이 '위험'이면 계약 보류를 권장한다고 맨 먼저 다시 말해라."
    prompt = SYSTEM_PROMPT + history + "\n\n[안내서 조각]\n" + docs + "\n\n[질문]\n" + state["question"] + "\n\n" + guide + NO_CLAUSE_GUIDE
    body = ask_llm(prompt)
    if "특약" in state["question"]:                                                            # 검증한 특약 문구를 붙인다
        has_debt = last_run.get("has_senior_debt", True)                                       # 앞 대화에서 선순위 0원이었으면 말소 특약 제외 (#20)
        if len(state["messages"]) <= 1:                                                        # 새 대화면 기본 특약 2개 모두 표시
            has_debt = True
        body = body + "\n\n" + safe_clauses(has_debt)
    return finish(state, body, ["문서 검색: search_docs", "답변 작성"], ["search_docs"], logs)


def refuse(state):
    # 역할: 집주인 세금 등 조회할 수 없는 요청에 거절 안내와 공식 확인 방법을 준다 (노드)
    # 받는 것: 상태 딕셔너리
    # 돌려주는 것: 거절 안내와 대안이 담긴 완료 상태
    query = "집주인 세금 체납 확인 방법 납세증명서 안심전세앱"                                 # 대안 안내 검색어
    docs = search_docs(query)                                                                  # 대안 안내용 문서를 찾는다
    prompt = (SYSTEM_PROMPT + "\n\n[안내서 조각]\n" + docs + "\n\n[질문]\n" + state["question"] +
              "\n\n개인 세무 정보는 조회할 수 없다고 먼저 말하고, 안내서 조각에서 대신 할 수 있는 방법만 안내해라. 끝에 출처(문서명·쪽수)를 적어라.")
    log = format_tool_log("search_docs", {"query": query}, docs)                               # 검색 도구 상세 로그 생성
    return finish(state, ask_llm(prompt), ["조회 불가 안내", "문서 검색: search_docs"], ["search_docs"], [log])


def money_text(value):
    # 역할: 도구 로그에 보여 줄 금액을 "15000만 원" 같은 글자로 만든다
    # 받는 것: LLM이 넘긴 금액 값
    # 돌려주는 것: "15000만 원" 같은 글자 (값이 없으면 "없음")
    number = to_number(value)             # 원 단위로 들어온 값도 만 원 단위로 맞춘다
    if number is None:                    # 값이 없으면
        return "없음"                     # "없음"만 보여 준다
    return str(number) + "만 원"          # 숫자 뒤에 단위를 붙인다


def format_tool_log(name, args, result):
    # 역할: 어떤 도구를 어떤 값으로 써서 무슨 결과가 났는지 한국어 로그로 만든다
    # 받는 것: 도구 이름, 인자 딕셔너리, 실행 결과
    # 돌려주는 것: 읽는 사람이 바로 이해할 수 있는 한국어 설명 로그
    if args is None:                                                              # 인자가 비어 있으면
        args = {}                                                                 # 빈 딕셔너리로 맞춘다
    if isinstance(result, dict) and "missing" in result:                          # 빠진 값이 있는 경우
        missing_text = ", ".join(result["missing"])                               # 빠진 항목 이름을 모은다
        if name == "analyze_risk":
            return "위험도 계산 도구(analyze_risk): " + missing_text + " 값이 빠져 계산하지 않고 사용자에게 다시 물어봤습니다."
        if name == "check_small_tenant":
            return "최우선변제 확인 도구(check_small_tenant): " + missing_text + " 값이 빠져 확인하지 않고 사용자에게 다시 물어봤습니다."
        return name + ": " + missing_text + " 값이 부족해 사용자에게 다시 물어봤습니다."
    if name == "analyze_risk":                                                    # 위험도 계산 도구 로그
        return ("위험도 계산 도구(analyze_risk): 집 종류(" + result.get("house_type", str(args.get("house_type", "?"))) +
"), 보증금 " + money_text(args.get("deposit")) + ", 시세 " +
                money_text(args.get("market_price")) + ", 공시가 " + money_text(args.get("official_price")) +
                ", 선순위 " + money_text(args.get("senior_debt")) + "으로 계산해 '" + result["level"] +
                "'(전세가율 " + str(result["jeonse_ratio"]) + "%, 부채비율 " + str(result["debt_ratio"]) + "%)으로 판정했습니다.")
    if name == "check_small_tenant":                                              # 최우선변제 도구 로그
        base = ("최우선변제 확인 도구(check_small_tenant): 지역(" + str(args.get("region", "?")) + "), 보증금 " +
                money_text(args.get("deposit")) + ", 근저당일(" + str(args.get("mortgage_date", "?")) + ") 기준으로 ")
        if result.get("old_standard"):                                            # 옛 기준 근저당이면
            return base + "2023-02-21 이전 기준이라 직접 확인이 필요하다고 안내했습니다."
        if result["applies"]:                                                     # 소액임차인 기준 이내면
            return base + "'해당(최우선변제 보호금액 " + format(result["protected"], ",") + "만 원)'으로 확인했습니다."
        return base + "'해당 안 됨'으로 확인했습니다."
    query = str(args.get("query", ""))                                            # 검색어 꺼내기
    if len(query) > 35:                                                           # 검색어가 길면
        query = query[:35] + "..."                                                # 앞부분만 잘라 보여 준다
    if "저장된 안내서가 없어" in str(result):                                     # 검색 결과가 없을 때
        return "공식 안내서 검색 도구(search_docs): '" + query + "' 검색을 시도했으나 저장된 안내서(chroma_db)가 없어 안내서 없이 답했습니다."
    return "공식 안내서 검색 도구(search_docs): '" + query + "' 관련 공식 안내서 조각 3개를 찾아 답변 근거로 사용했습니다."


def run_one_tool(name, args):
    # 역할: 도구 하나를 실행한다. LLM이 잘못된 인자를 넘겨도 멈추지 않고 되묻기로 넘긴다
    # 받는 것: 도구 이름 글자, 인자 딕셔너리
    # 돌려주는 것: 도구 실행 결과
    if args is None:                              # 인자가 비어 오면
        args = {}                                 # 빈 딕셔너리로 맞춘다
    try:
        return TOOL_BY_NAME[name](**args)         # **args: 딕셔너리를 "이름=값" 인자들로 펼쳐서 넘긴다
    except TypeError:
        return {"missing": ["금액과 지역 정보"]}  # LLM이 인자를 잘못 만들었으면 값을 다시 받는 것으로 처리


TENANT_WORDS = ["최우선", "소액", "경매", "먼저 받"]  # 최우선변제를 직접 물었는지 볼 때 쓰는 말


def asked_tenant(question):
    # 역할: 사용자가 최우선변제를 직접 물었는지 확인한다 (묻지 않은 도구 호출을 거르기 위해)
    # 받는 것: 사용자 질문 글
    # 돌려주는 것: 최우선변제를 직접 물었으면 True
    for word in TENANT_WORDS:                      # 최우선변제 관련 말을 하나씩 확인한다
        if word in question:                       # 질문에 그 말이 들어 있으면
            return True                            # 직접 물은 것으로 본다
    return False                                   # 하나도 없으면 묻지 않은 것으로 본다


def run_tools(state):
    # 역할: LLM이 고른 계산·검색 도구를 파이썬 코드로 실행한다 (노드)
    # 받는 것: 상태 딕셔너리
    # 돌려주는 것: 호출한 도구 결과와 단계가 담긴 상태 딕셔너리
    llm = get_llm().bind_tools(TOOLS)                                              # LLM에게 도구 3개의 이름·설명을 알려 준다
    reply = llm.invoke([{"role": "system", "content": SYSTEM_PROMPT}] + state["messages"])  # 대화를 보고 도구를 고르게 한다
    results = {}                                                                   # 도구 이름별 결과를 담을 딕셔너리
    names = []                                                                     # 호출한 도구 이름을 담을 리스트
    logs = []                                                                      # 도구별 상세 실행 로그를 담을 리스트
    tool_calls = getattr(reply, "tool_calls", None)                                # 응답에서 도구 호출 목록을 꺼낸다
    if tool_calls is None:                                                         # 목록이 없으면
        tool_calls = []                                                            # 빈 리스트로 둔다
    called = []                                                                    # LLM이 고른 도구 이름 목록
    for call in tool_calls:
        called.append(call["name"])
    skip_tenant = "analyze_risk" in called and not asked_tenant(state["question"])  # 위험도만 물었으면 최우선변제는 건너뛴다
    for call in tool_calls:                                                        # LLM이 "이 도구를 이 값으로 불러줘"라고 요청한 목록
        if call["name"] == "check_small_tenant" and skip_tenant:                   # 묻지 않은 최우선변제 도구면
            continue                                                               # 실행·로그·단계에 남기지 않고 넘어간다
        if call["name"] in TOOL_BY_NAME:                                        # 등록된 도구 이름이면
            res = run_one_tool(call["name"], call.get("args"))                     # 실행은 우리 코드가 한다
            results[call["name"]] = res                                            # 결과 저장
            names.append(call["name"])                                             # 호출 기록에 추가한다
            logs.append(format_tool_log(call["name"], call.get("args"), res))      # 상세 로그 한 줄 추가
    step = "도구 실행: " + ", ".join(names)                                        # 단계 표시 문구 생성
    if len(names) == 0:                                                            # 고른 도구가 없으면
        step = "도구 실행: 고른 도구 없음"                                         # 없음으로 표시
    return {"results": results, "note": clean(reply.content), "steps": state["steps"] + [step], "tools": names, "tool_logs": logs}


def collect_missing(results):
    # 역할: 여러 도구 결과에서 빠진 값 이름을 한 번에 모은다
    # 받는 것: 도구 실행 결과 딕셔너리
    # 돌려주는 것: 빠진 값 이름 리스트
    missing = []                                                        # 빠진 값 이름을 모을 리스트
    for name in results:                                                # 도구 결과를 하나씩 확인한다
        if isinstance(results[name], dict) and "missing" in results[name]:  # 빠진 값이 있다고 표시됐으면
            missing = missing + results[name]["missing"]                # 목록에 이어 붙인다
    return missing


def route_info(state):
    # 역할: 빠진 값이 있으면 되묻기(ask)로, 없으면 판정별 답변(answer_by_level)으로 보낸다
    # 받는 것: 상태 딕셔너리
    # 돌려주는 것: 다음 노드 이름("ask" 또는 "answer_by_level")
    results = state["results"]                                                    # 실행된 도구 결과 딕셔너리
    risk = results.get("analyze_risk")                                            # 위험도 계산 결과 (없으면 None)
    if isinstance(risk, dict) and "level" in risk:                                # 위험도 판정이 이미 나왔으면
        return "answer_by_level"                                                  # 다른 도구에 빠진 값이 있어도 판정을 먼저 보여 준다
    has_calc = "analyze_risk" in results or "check_small_tenant" in results       # 계산 도구가 실제로 불렸는지 확인 (#10)
    if not has_calc or len(collect_missing(results)) > 0:                         # 계산 도구가 안 불렸거나 값이 빠졌으면
        return "ask"                                                              # 되묻기 노드로 이동
    return "answer_by_level"                                                      # 값이 다 있으면 판정별 답변 노드로 이동


def ask(state):
    # 역할: 값이 부족할 때 추정하지 않고 필요한 값과 확인 방법을 되묻는다 (노드)
    # 받는 것: 상태 딕셔너리
    # 돌려주는 것: 되묻기 질문과 waiting=True가 담긴 완료 상태
    missing = collect_missing(state["results"])                                     # 빠진 값 목록을 모은다
    text = state["note"]                                                            # 도구가 안 불렸다면 LLM이 한 말을 그대로 쓴다
    if len(missing) > 0:                                                            # 빠진 항목이 있으면
        text = ask_llm("사용자에게 아래 값을 알려 달라고 쉬운 말로 짧게 물어라. 절대 추정하지 마라. "
                       "모르는 값을 '없음'이라고 적으라고 안내하지 마라. 근저당이 실제로 없는 집일 때만 '근저당 없음'이라고 하라고 안내해라. "
                       "금액은 '1억5천'처럼 말해도 되고, 근저당 설정일은 '2023-05-10'처럼 날짜로 부탁해라.\n필요한 값: " + ", ".join(missing))
        if text != "":
            text = text + missing_guide(missing)                                    # 시세·공시가격·등기부 확인 방법 안내 추가 (#26)
    if text == "":                                                                  # 응답이 비어 있으면
        text = "계산에 필요한 집 정보(보증금, 시세, 공시가격, 근저당 금액)를 알려주세요."  # 기본 안내 질문 사용
    result = finish(state, text, ["정보 확인: 빠진 값 있음 → 되묻기"], [])          # 답변 마무리
    result["waiting"] = True                                                        # 다음 입력은 이 질문에 대한 답이다
    return result


def make_summary(results):
    # 역할: 끝까지 계산된 도구 결과만 모아 판정 단계와 계산 요약을 만든다
    # 받는 것: 도구 실행 결과 딕셔너리
    # 돌려주는 것: (판정 단계 글자, 계산 요약 글자)
    parts = []                                                                        # 계산 요약 블록을 담을 리스트
    level = "없음"                                                                    # 기본 판정은 없음
    risk = results.get("analyze_risk")                                                # 위험도 계산 결과
    if isinstance(risk, dict) and "level" in risk:                                    # 끝까지 계산됐으면 (빠진 값이 있으면 건너뜀)
        level = risk["level"]                                                         # 판정은 파이썬 if문 결과를 그대로 쓴다
        parts.append(risk_text(risk))                                                 # 위험도 계산 결과 글 추가
    tenant = results.get("check_small_tenant")                                        # 최우선변제 확인 결과
    if isinstance(tenant, dict) and "tier" in tenant:                                 # 끝까지 확인됐으면 (빠진 값이 있으면 건너뜀)
        parts.append(tenant_text(tenant))                                             # 최우선변제 결과 글 추가
    # [정여준 수정 · 3줄] 12/5 6a7d8b9 패널 유지, 오류 시 초기화, 빠진 최우선변제 안내, 정리
    elif isinstance(tenant, dict) and "missing" in tenant:                            # 함께 물은 최우선변제에 빠진 값이 있으면
        parts.append("**최우선변제는 아직 확인하지 못했습니다** (빠진 값: " + ", ".join(tenant["missing"]) + ").\n"
                     "'최우선변제도 확인해줘, 근저당 설정일은 2024-01-01'처럼 다시 말해 주세요.")  # 조용히 빠지지 않게 알린다
    return level, "\n\n".join(parts)                                                  # 판정과 요약을 돌려준다


def answer_by_level(state):
    # 역할: 위험·주의·안전 판정에 맞는 안내와 체크리스트·특약을 안내서 근거로 붙인다 (노드)
    # 받는 것: 상태 딕셔너리
    # 돌려주는 것: 계산 요약과 판정별 안내가 합쳐진 완료 상태
    results = state["results"]                                                        # 도구 실행 결과 딕셔너리
    level, summary = make_summary(results)                                            # 판정과 계산 요약을 만든다
    docs = results.get("search_docs", "")                                             # LLM이 문서 검색 도구도 골랐다면 그 결과를 쓴다
    if docs == "":                                                                    # 문서 검색을 아직 안 했으면
        docs = search_docs(LEVEL_QUERY[level])                                        # 판정에 맞는 내용을 우리가 찾는다
    calc_block = ""                                                                   # 프롬프트에 넣을 계산 결과 블록
    if summary != "":                                                                 # 계산 결과가 있을 때만
        calc_block = "\n\n[도구 계산 결과]\n" + summary                               # 계산 결과 블록을 만든다
    prompt = (SYSTEM_PROMPT + calc_block + "\n\n[안내서 조각]\n" + docs + "\n\n[질문]\n" + state["question"] +
              # [정여준 수정 · 2줄] 12/4 4f04430 앞 대화 전달, 특약 추가 검색 / 12/4 6eac3de 낱말로 바로 분류, 특약은 코드가 붙임
              "\n\n" + LEVEL_GUIDE[level] + " 판정과 숫자는 도구 계산 결과를 그대로 쓰고 바꾸지 마라. "
              "계산 결과는 화면 위에 이미 보여 주니 다시 나열하지 말고 짧게 답해라. 끝에 출처(문서명·쪽수)를 적어라." + NO_CLAUSE_GUIDE)
    explanation = ask_llm(prompt)                                                     # 안내서 근거로 설명문을 만든다
    body = explanation                                                                # 계산 요약이 없으면 설명만 쓴다
    if summary != "":                                                                 # 계산 요약이 있으면
        body = summary + "\n\n" + explanation                                         # 요약 아래에 설명을 붙인다
    # [정여준 수정 · 2줄] 12/4 6eac3de 낱말로 바로 분류, 특약은 코드가 붙임
    if level == "위험" or level == "주의":                                            # 위험 신호가 있으면 검증한 특약을 붙인다
        risk = results.get("analyze_risk")
        has_debt = True
        if isinstance(risk, dict) and "senior_debt" in risk:                          # 선순위 채권이 0원이면 말소 특약을 뺀다 (#20)
            has_debt = risk["senior_debt"] > 0
        body = body + "\n\n" + safe_clauses(has_debt)
    new_steps = ["문서 검색: search_docs", "답변 작성"]                               # 기본 추가 단계
    if level != "없음":                                                               # 위험도 계산을 했을 때만
        new_steps = ["판정: " + level] + new_steps                                    # 판정 단계를 맨 앞에 적는다
    new_tools = []                                                                    # 추가 도구 기록
    new_logs = []                                                                     # 추가 상세 로그 기록
    if "search_docs" not in state["tools"]:                                           # LLM이 이미 골랐다면 중복해서 적지 않는다
        new_tools = ["search_docs"]                                                   # 검색 도구 사용을 기록한다
        new_logs = [format_tool_log("search_docs", {"query": LEVEL_QUERY[level]}, docs)]  # 상세 로그 추가
    return finish(state, body, new_steps, new_tools, new_logs, level)


def model_name():
    # 역할: 화면에 보여 줄 모델 이름과 '구글 서버로 전송됨' 안내를 만든다
    # 받는 것: 없음
    # 돌려주는 것: 화면에 표시할 현재 모델 이름 글자
    return "Gemini (" + GEMINI_MODEL + " · 질문이 구글 서버로 전송됨)"


def build_graph():
    # 역할: 노드(분류·도구·되묻기·답변)를 순서도로 묶어 LangGraph 에이전트를 만든다
    # 받는 것: 없음
    # 돌려주는 것: MemorySaver가 연결된 컴파일된 LangGraph 에이전트
    g = StateGraph(State)                                                                   # 상태 딕셔너리 기반 그래프 생성
    g.add_node("classify", classify)                                                        # add_node(이름, 함수): 노드 = 평범한 파이썬 함수
    g.add_node("rag_answer", rag_answer)
    g.add_node("refuse", refuse)
    g.add_node("run_tools", run_tools)
    g.add_node("ask", ask)
    g.add_node("answer_by_level", answer_by_level)
    g.add_edge(START, "classify")                                                           # 시작 → 분류
    g.add_conditional_edges("classify", route_kind, ["rag_answer", "refuse", "run_tools"])  # 분기 1
    g.add_conditional_edges("run_tools", route_info, ["ask", "answer_by_level"])            # 분기 2
    g.add_edge("rag_answer", END)
    g.add_edge("refuse", END)
    g.add_edge("ask", END)                                                                  # 되묻고 멈춘다. 사용자의 다음 말이 오면 처음부터 다시 돌고, MemorySaver가 앞 대화를 기억한다
    g.add_edge("answer_by_level", END)
    return g.compile(checkpointer=MemorySaver())                                            # MemorySaver: 대화 기억 장치


agent = build_graph()


def chat(message, history):
    # 역할: app.py가 부르는 약속된 입구. 질문을 에이전트에 보내 답변과 쓴 도구를 돌려준다
    # 받는 것: 사용자 말, 지금까지의 대화 기록
    # 돌려주는 것: (답변 글, 호출한 도구 이름 목록)
    if len(history) == 0:                                   # 화면의 대화가 비어 있으면 새 대화로 보고 번호를 새로 만든다 (= 기억도 새로 시작)
        thread["id"] = str(uuid.uuid4())
        last_run["has_calc_panel"] = False                  # 새 대화에서는 판정 패널 기록 초기화 (#21)
        last_run["has_senior_debt"] = True                  # 선순위 여부도 초기화 (#20)
    config = {"configurable": {"thread_id": thread["id"]}}  # 이 번호의 대화 기억을 쓰라고 알려 준다
    state = agent.invoke({"question": message}, config)     # 그래프를 한 번 돌린다
    last_run["steps"] = state["steps"]                      # 화면에 보여 줄 정보를 남겨 둔다
    last_run["tools"] = state["tools"]
    last_run["tool_logs"] = state.get("tool_logs", [])      # 어떤 도구를 어떻게 썼는지 상세 로그 저장
    results = state.get("results", {})
    risk = results.get("analyze_risk")
    if isinstance(risk, dict) and "senior_debt" in risk:    # 이번 턴에 위험도 계산이 끝났으면 선순위 0원 여부 기억 (#20)
        last_run["has_senior_debt"] = risk["senior_debt"] > 0
    has_new_calc = (isinstance(risk, dict) and "level" in risk) or (isinstance(results.get("check_small_tenant"), dict) and "tier" in results["check_small_tenant"])
    header, checklist, clauses = build_side_guide(state.get("kind", "용어"), results, message, state.get("waiting", False))
    keep_existing_calc = last_run.get("has_calc_panel", False) and not has_new_calc  # 낮 판정 패널이 이미 있으면 저녁 질문에서 덮어쓰지 않는다 (#21)
    # [정여준 수정 · 5줄] 12/5 6a7d8b9 패널 유지, 오류 시 초기화, 빠진 최우선변제 안내, 정리
    last_run["side_changed"] = (len(history) == 0 or header != EMPTY_SIDE_GUIDE) and not keep_existing_calc
    if last_run["side_changed"]:                            # 용어 질문이나 기존 판정 유지 시에는 보던 패널을 그대로 둔다
        last_run["side_header"] = header                    # 오른쪽 패널 제목 저장
        last_run["checklist"] = checklist                   # 오른쪽 패널 체크박스 항목 저장
        last_run["clauses"] = clauses                       # 오른쪽 패널 특약 문구 저장
        if has_new_calc:                                    # 새 계산 판정 패널이 떴으면 표시 (#21)
            last_run["has_calc_panel"] = True
    last_run["model"] = model_name()
    return state["answer"], state["tools"]