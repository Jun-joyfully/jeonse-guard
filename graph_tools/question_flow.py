# question_flow.py  [하민우] LangGraph 에이전트. 분류 → (문서 답변 | 조회 불가 안내 | 도구 실행 → 정보 확인 → 되묻기 또는 판정별 답변)
# 역할: LangGraph 에이전트. 질문을 나누고 도구를 부르고 답을 만든다
# 흐름: chat() → classify → (rag_answer | refuse | run_tools → route_info → ask 또는 answer_by_level) → finish
# [정여준 수정] 표시가 붙은 곳은 정여준이 AI(Claude Code) 도움으로 고친 부분입니다. 표시 아래 이어진 줄이 해당하며, 지운 줄은 git show 커밋번호로 봅니다.
import uuid
from typing import TypedDict
from dotenv import load_dotenv
from langgraph.graph import StateGraph, START, END
from langgraph.checkpoint.memory import MemorySaver
from rag_llm.select_model import GEMINI_MODEL, get_llm
from rag_llm.search_documents import search_docs
from graph_tools.risk_calculator import TOOLS, TOOL_BY_NAME, to_number, SEOUL_GU, AMBIGUOUS_GU, CROWDED_CITIES, METRO_CITIES
# [정여준 수정 · 1줄] 12/4 e1a7c01 점검 검색어 고정, '안전' 단정 금지
from graph_tools.prompt_texts import SYSTEM_PROMPT, DISCLAIMER, LEVEL_GUIDE, LEVEL_QUERY, CLASSIFY_PROMPT, EMPTY_SIDE_GUIDE, NO_CLAUSE_GUIDE, CHECK_QUERY, clean, risk_text, tenant_text, build_side_guide, safe_clauses, missing_guide

load_dotenv()
thread = {"id": "1"}
last_run = {"steps": [], "tools": [], "tool_logs": [], "model": "",
            # [정여준 수정 · 1줄] 12/5 6a7d8b9 패널 유지, 오류 시 초기화, 빠진 최우선변제 안내, 정리
            "side_header": EMPTY_SIDE_GUIDE, "checklist": [], "clauses": "", "side_changed": True,
            "has_calc_panel": False, "has_senior_debt": True}


class State(TypedDict, total=False):
    question: str
    messages: list
    kind: str
    waiting: bool
    results: dict
    note: str
    steps: list
    tools: list
    tool_logs: list
    level: str
    answer: str


def ask_llm(prompt):
    # 역할: LLM에 프롬프트를 보내고 응답을 정리해 돌려준다
    # 받는 것: 프롬프트 글자
    # 돌려주는 것: 깔끔하게 다듬은 LLM 응답 글자
    return clean(get_llm().invoke(prompt).content)


def finish(state, body, steps, tools, tool_logs=None, level=None):
    # 역할: 모든 답변의 마무리: 대화 기록 저장, 면책 문구 부착, 단계·도구 로그 정리
    # 받는 것: 상태 딕셔너리, 답 본문, 추가 단계 리스트, 추가 도구 리스트, 추가 도구 로그 리스트, 판정 단계
    # 돌려주는 것: 갱신된 상태 딕셔너리
    if tool_logs is None:
        tool_logs = []
    if level is None:
        level = state.get("level", "없음")
    messages = state["messages"] + [{"role": "assistant", "content": body}]
    return {"messages": messages, "answer": body + DISCLAIMER, "waiting": False,
            "steps": state["steps"] + steps, "tools": state["tools"] + tools,
            "tool_logs": state.get("tool_logs", []) + tool_logs, "level": level}


QUESTION_WORDS = ["?", "알려", "뭐", "어떻게", "왜", "줘"]
# [정여준 수정 · 1줄] 12/4 4ef1f39 '없어' 답과 구 이름만 온 경우 처리
ANSWER_WORDS = ["서울", "아파트", "오피스텔", "빌라", "다세대", "연립", "단독", "다가구", "없"]
PLACES = SEOUL_GU + AMBIGUOUS_GU + CROWDED_CITIES + METRO_CITIES


def is_short_answer(question):
    # 역할: 입력이 되묻기에 대한 짧은 답(날짜·금액·집 종류·지역)인지, 새 질문인지 구별한다
    # 받는 것: 사용자 입력 글
    # 돌려주는 것: 되묻기에 대한 짧은 답(날짜·금액·집 종류·지역)이면 True
    text = question.strip()
    if len(text) > 25:
        return False
    for word in QUESTION_WORDS:
        if word in text:
            return False
    for word in ANSWER_WORDS:
        if word in text:
            return True
    for place in PLACES:
        if place in text:
            return True
    # [정여준 수정 · 2줄] 12/4 4ef1f39 '없어' 답과 구 이름만 온 경우 처리
    if text.endswith("구"):
        return True
    for char in text:
        if char.isdigit():
            return True
    return False


# [정여준 수정 · 15줄] 12/4 6eac3de 낱말로 바로 분류, 특약은 코드가 붙임
def quick_kind(question):
    # 역할: 낱말만 보고 분명한 질문이면 바로 종류를 정한다. LLM 분류 호출을 아껴 시간과 한도를 줄인다
    # 받는 것: 사용자 질문 글
    # 돌려주는 것: 말만 보고 분명하면 질문 종류, 애매하면 빈 글자
    has_number = False
    for char in question:
        if char.isdigit():
            has_number = True
    if "조회" in question and ("체납" in question or "신용" in question):
        return "조회불가"
    if has_number and ("안전" in question or "최우선" in question or "깡통" in question):
        return "위험도"
    if not has_number and ("뜻" in question or "특약" in question or "체크리스트" in question):
        return "용어"
    if ("공시가격" in question or "공시가" in question or "시세" in question or "근저당" in question) and "체납" not in question and "세금" not in question:
        if "어디" in question or "몰라" in question or "모르" in question or "보는" in question or "확인" in question:
            return "용어"
    return ""


def classify(state):
    # 역할: 질문을 용어·위험도·조회불가로 나눈다 (LangGraph 첫 노드)
    # 받는 것: 상태 딕셔너리
    # 돌려주는 것: 질문 종류(용어·위험도·조회불가)가 담긴 상태 딕셔너리
    messages = state.get("messages", []) + [{"role": "user", "content": state["question"]}]
    kind = state.get("kind", "")
    keep_kind = state.get("waiting") and is_short_answer(state["question"])
    if not keep_kind:
        # [정여준 수정 · 2줄] 12/4 6eac3de 낱말로 바로 분류, 특약은 코드가 붙임
        kind = quick_kind(state["question"])
    if not keep_kind and kind == "":
        answer = ask_llm(CLASSIFY_PROMPT + state["question"])
        kind = "용어"
        if "조회불가" in answer:
            kind = "조회불가"
        elif "위험도" in answer:
            kind = "위험도"
    return {"messages": messages, "kind": kind, "results": {}, "note": "", "steps": ["질문 분류: " + kind], "tools": [], "tool_logs": [], "level": "없음"}


def route_kind(state):
    # 역할: 질문 종류에 따라 다음 노드(문서 답변·조회 불가·도구 실행)를 고른다
    # 받는 것: 상태 딕셔너리
    # 돌려주는 것: 다음에 실행할 노드 이름 글자
    if state["kind"] == "조회불가":
        return "refuse"
    if state["kind"] == "위험도":
        return "run_tools"
    return "rag_answer"


# [정여준 수정 · 9줄] 12/4 4f04430 앞 대화 전달, 특약 추가 검색
def last_answer(messages):
    # 역할: 바로 앞 AI 답의 앞부분을 꺼낸다. 이어지는 질문에서 앞의 판정을 잊지 않게 한다
    # 받는 것: 대화 기록 리스트
    # 돌려주는 것: 바로 앞 AI 답의 앞부분 500자 (없으면 빈 글자)
    text = ""
    for message in messages:
        if message["role"] == "assistant":
            text = message["content"]
    return text[:500]


def rag_answer(state):
    # 역할: 용어·서류·특약 질문을 공식 안내서 조각과 앞 대화를 근거로 설명한다 (노드)
    # 받는 것: 상태 딕셔너리
    # 돌려주는 것: 문서 근거 기반 설명이 담긴 완료 상태
    # [정여준 수정 · 20줄] 12/4 e1a7c01 점검 검색어 고정, '안전' 단정 금지 / 12/4 4f04430 앞 대화 전달, 특약 추가 검색 / 12/4 6eac3de 낱말로 바로 분류, 특약은 코드가 붙임
    query = state["question"]
    if "체크리스트" in query or "특약 문구" in query:
        query = CHECK_QUERY
    docs = search_docs(query)
    logs = [format_tool_log("search_docs", {"query": query[:60]}, docs)]
    guide = "안내서 조각에 있는 내용만 근거로 짧게 답하고, 끝에 출처(문서명·쪽수)를 적어라."
    if "특약" in state["question"]:
        more = search_docs(LEVEL_QUERY["위험"])
        docs = docs + "\n\n" + more
        logs.append(format_tool_log("search_docs", {"query": LEVEL_QUERY["위험"]}, more))
    before = last_answer(state["messages"])
    history = ""
    if before != "":
        history = "\n\n[앞 대화]\n" + before
        guide = guide + " 앞 대화의 판정이 '위험'이면 계약 보류를 권장한다고 맨 먼저 다시 말해라."
    prompt = SYSTEM_PROMPT + history + "\n\n[안내서 조각]\n" + docs + "\n\n[질문]\n" + state["question"] + "\n\n" + guide + NO_CLAUSE_GUIDE
    body = ask_llm(prompt)
    if "특약" in state["question"]:
        has_debt = last_run.get("has_senior_debt", True)
        if len(state["messages"]) <= 1:
            has_debt = True
        body = body + "\n\n" + safe_clauses(has_debt)
    return finish(state, body, ["문서 검색: search_docs", "답변 작성"], ["search_docs"], logs)


def refuse(state):
    # 역할: 집주인 세금 등 조회할 수 없는 요청에 거절 안내와 공식 확인 방법을 준다 (노드)
    # 받는 것: 상태 딕셔너리
    # 돌려주는 것: 거절 안내와 대안이 담긴 완료 상태
    query = "집주인 세금 체납 확인 방법 납세증명서 안심전세앱"
    docs = search_docs(query)
    prompt = (SYSTEM_PROMPT + "\n\n[안내서 조각]\n" + docs + "\n\n[질문]\n" + state["question"] +
              "\n\n개인 세무 정보는 조회할 수 없다고 먼저 말하고, 안내서 조각에서 대신 할 수 있는 방법만 안내해라. 끝에 출처(문서명·쪽수)를 적어라.")
    log = format_tool_log("search_docs", {"query": query}, docs)
    return finish(state, ask_llm(prompt), ["조회 불가 안내", "문서 검색: search_docs"], ["search_docs"], [log])


def money_text(value):
    # 역할: 도구 로그에 보여 줄 금액을 "15000만 원" 같은 글자로 만든다
    # 받는 것: LLM이 넘긴 금액 값
    # 돌려주는 것: "15000만 원" 같은 글자 (값이 없으면 "없음")
    number = to_number(value)
    if number is None:
        return "없음"
    return str(number) + "만 원"


def format_tool_log(name, args, result):
    # 역할: 어떤 도구를 어떤 값으로 써서 무슨 결과가 났는지 한국어 로그로 만든다
    # 받는 것: 도구 이름, 인자 딕셔너리, 실행 결과
    # 돌려주는 것: 읽는 사람이 바로 이해할 수 있는 한국어 설명 로그
    if args is None:
        args = {}
    if isinstance(result, dict) and "missing" in result:
        missing_text = ", ".join(result["missing"])
        if name == "analyze_risk":
            return "위험도 계산 도구(analyze_risk): " + missing_text + " 값이 빠져 계산하지 않고 사용자에게 다시 물어봤습니다."
        if name == "check_small_tenant":
            return "최우선변제 확인 도구(check_small_tenant): " + missing_text + " 값이 빠져 확인하지 않고 사용자에게 다시 물어봤습니다."
        return name + ": " + missing_text + " 값이 부족해 사용자에게 다시 물어봤습니다."
    if name == "analyze_risk":
        return ("위험도 계산 도구(analyze_risk): 집 종류(" + result.get("house_type", str(args.get("house_type", "?"))) +
"), 보증금 " + money_text(args.get("deposit")) + ", 시세 " +
                money_text(args.get("market_price")) + ", 공시가 " + money_text(args.get("official_price")) +
                ", 선순위 " + money_text(args.get("senior_debt")) + "으로 계산해 '" + result["level"] +
                "'(전세가율 " + str(result["jeonse_ratio"]) + "%, 부채비율 " + str(result["debt_ratio"]) + "%)으로 판정했습니다.")
    if name == "check_small_tenant":
        base = ("최우선변제 확인 도구(check_small_tenant): 지역(" + str(args.get("region", "?")) + "), 보증금 " +
                money_text(args.get("deposit")) + ", 근저당일(" + str(args.get("mortgage_date", "?")) + ") 기준으로 ")
        if result.get("old_standard"):
            return base + "2023-02-21 이전 기준이라 직접 확인이 필요하다고 안내했습니다."
        if result["applies"]:
            return base + "'해당(최우선변제 보호금액 " + format(result["protected"], ",") + "만 원)'으로 확인했습니다."
        return base + "'해당 안 됨'으로 확인했습니다."
    query = str(args.get("query", ""))
    if len(query) > 35:
        query = query[:35] + "..."
    if "저장된 안내서가 없어" in str(result):
        return "공식 안내서 검색 도구(search_docs): '" + query + "' 검색을 시도했으나 저장된 안내서(chroma_db)가 없어 안내서 없이 답했습니다."
    return "공식 안내서 검색 도구(search_docs): '" + query + "' 관련 공식 안내서 조각 3개를 찾아 답변 근거로 사용했습니다."


def run_one_tool(name, args):
    # 역할: 도구 하나를 실행한다. LLM이 잘못된 인자를 넘겨도 멈추지 않고 되묻기로 넘긴다
    # 받는 것: 도구 이름 글자, 인자 딕셔너리
    # 돌려주는 것: 도구 실행 결과
    if args is None:
        args = {}
    try:
        return TOOL_BY_NAME[name](**args)
    except TypeError:
        return {"missing": ["금액과 지역 정보"]}


TENANT_WORDS = ["최우선", "소액", "경매", "먼저 받"]


def asked_tenant(question):
    # 역할: 사용자가 최우선변제를 직접 물었는지 확인한다 (묻지 않은 도구 호출을 거르기 위해)
    # 받는 것: 사용자 질문 글
    # 돌려주는 것: 최우선변제를 직접 물었으면 True
    for word in TENANT_WORDS:
        if word in question:
            return True
    return False


def run_tools(state):
    # 역할: LLM이 고른 계산·검색 도구를 파이썬 코드로 실행한다 (노드)
    # 받는 것: 상태 딕셔너리
    # 돌려주는 것: 호출한 도구 결과와 단계가 담긴 상태 딕셔너리
    llm = get_llm().bind_tools(TOOLS)
    reply = llm.invoke([{"role": "system", "content": SYSTEM_PROMPT}] + state["messages"])
    results = {}
    names = []
    logs = []
    tool_calls = getattr(reply, "tool_calls", None)
    if tool_calls is None:
        tool_calls = []
    called = []
    for call in tool_calls:
        called.append(call["name"])
    skip_tenant = "analyze_risk" in called and not asked_tenant(state["question"])
    for call in tool_calls:
        if call["name"] == "check_small_tenant" and skip_tenant:
            continue
        if call["name"] in TOOL_BY_NAME:
            res = run_one_tool(call["name"], call.get("args"))
            results[call["name"]] = res
            names.append(call["name"])
            logs.append(format_tool_log(call["name"], call.get("args"), res))
    step = "도구 실행: " + ", ".join(names)
    if len(names) == 0:
        step = "도구 실행: 고른 도구 없음"
    return {"results": results, "note": clean(reply.content), "steps": state["steps"] + [step], "tools": names, "tool_logs": logs}


def collect_missing(results):
    # 역할: 여러 도구 결과에서 빠진 값 이름을 한 번에 모은다
    # 받는 것: 도구 실행 결과 딕셔너리
    # 돌려주는 것: 빠진 값 이름 리스트
    missing = []
    for name in results:
        if isinstance(results[name], dict) and "missing" in results[name]:
            missing = missing + results[name]["missing"]
    return missing


def route_info(state):
    # 역할: 빠진 값이 있으면 되묻기(ask)로, 없으면 판정별 답변(answer_by_level)으로 보낸다
    # 받는 것: 상태 딕셔너리
    # 돌려주는 것: 다음 노드 이름("ask" 또는 "answer_by_level")
    results = state["results"]
    risk = results.get("analyze_risk")
    if isinstance(risk, dict) and "level" in risk:
        return "answer_by_level"
    has_calc = "analyze_risk" in results or "check_small_tenant" in results
    if not has_calc or len(collect_missing(results)) > 0:
        return "ask"
    return "answer_by_level"


def ask(state):
    # 역할: 값이 부족할 때 추정하지 않고 필요한 값과 확인 방법을 되묻는다 (노드)
    # 받는 것: 상태 딕셔너리
    # 돌려주는 것: 되묻기 질문과 waiting=True가 담긴 완료 상태
    missing = collect_missing(state["results"])
    text = state["note"]
    if len(missing) > 0:
        text = ask_llm("사용자에게 아래 값을 알려 달라고 쉬운 말로 짧게 물어라. 절대 추정하지 마라. "
                       "모르는 값을 '없음'이라고 적으라고 안내하지 마라. 근저당이 실제로 없는 집일 때만 '근저당 없음'이라고 하라고 안내해라. "
                       "금액은 '1억5천'처럼 말해도 되고, 근저당 설정일은 '2023-05-10'처럼 날짜로 부탁해라.\n필요한 값: " + ", ".join(missing))
        if text != "":
            text = text + missing_guide(missing)
    if text == "":
        text = "계산에 필요한 집 정보(보증금, 시세, 공시가격, 근저당 금액)를 알려주세요."
    result = finish(state, text, ["정보 확인: 빠진 값 있음 → 되묻기"], [])
    result["waiting"] = True
    return result


def make_summary(results):
    # 역할: 끝까지 계산된 도구 결과만 모아 판정 단계와 계산 요약을 만든다
    # 받는 것: 도구 실행 결과 딕셔너리
    # 돌려주는 것: (판정 단계 글자, 계산 요약 글자)
    parts = []
    level = "없음"
    risk = results.get("analyze_risk")
    if isinstance(risk, dict) and "level" in risk:
        level = risk["level"]
        parts.append(risk_text(risk))
    tenant = results.get("check_small_tenant")
    if isinstance(tenant, dict) and "tier" in tenant:
        parts.append(tenant_text(tenant))
    # [정여준 수정 · 3줄] 12/5 6a7d8b9 패널 유지, 오류 시 초기화, 빠진 최우선변제 안내, 정리
    elif isinstance(tenant, dict) and "missing" in tenant:
        parts.append("**최우선변제는 아직 확인하지 못했습니다** (빠진 값: " + ", ".join(tenant["missing"]) + ").\n"
                     "'최우선변제도 확인해줘, 근저당 설정일은 2024-01-01'처럼 다시 말해 주세요.")
    return level, "\n\n".join(parts)


def answer_by_level(state):
    # 역할: 위험·주의·안전 판정에 맞는 안내와 체크리스트·특약을 안내서 근거로 붙인다 (노드)
    # 받는 것: 상태 딕셔너리
    # 돌려주는 것: 계산 요약과 판정별 안내가 합쳐진 완료 상태
    results = state["results"]
    level, summary = make_summary(results)
    docs = results.get("search_docs", "")
    if docs == "":
        docs = search_docs(LEVEL_QUERY[level])
    calc_block = ""
    if summary != "":
        calc_block = "\n\n[도구 계산 결과]\n" + summary
    prompt = (SYSTEM_PROMPT + calc_block + "\n\n[안내서 조각]\n" + docs + "\n\n[질문]\n" + state["question"] +
              # [정여준 수정 · 2줄] 12/4 4f04430 앞 대화 전달, 특약 추가 검색 / 12/4 6eac3de 낱말로 바로 분류, 특약은 코드가 붙임
              "\n\n" + LEVEL_GUIDE[level] + " 판정과 숫자는 도구 계산 결과를 그대로 쓰고 바꾸지 마라. "
              "계산 결과는 화면 위에 이미 보여 주니 다시 나열하지 말고 짧게 답해라. 끝에 출처(문서명·쪽수)를 적어라." + NO_CLAUSE_GUIDE)
    explanation = ask_llm(prompt)
    body = explanation
    if summary != "":
        body = summary + "\n\n" + explanation
    # [정여준 수정 · 2줄] 12/4 6eac3de 낱말로 바로 분류, 특약은 코드가 붙임
    if level == "위험" or level == "주의":
        risk = results.get("analyze_risk")
        has_debt = True
        if isinstance(risk, dict) and "senior_debt" in risk:
            has_debt = risk["senior_debt"] > 0
        body = body + "\n\n" + safe_clauses(has_debt)
    new_steps = ["문서 검색: search_docs", "답변 작성"]
    if level != "없음":
        new_steps = ["판정: " + level] + new_steps
    new_tools = []
    new_logs = []
    if "search_docs" not in state["tools"]:
        new_tools = ["search_docs"]
        new_logs = [format_tool_log("search_docs", {"query": LEVEL_QUERY[level]}, docs)]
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
    g = StateGraph(State)
    g.add_node("classify", classify)
    g.add_node("rag_answer", rag_answer)
    g.add_node("refuse", refuse)
    g.add_node("run_tools", run_tools)
    g.add_node("ask", ask)
    g.add_node("answer_by_level", answer_by_level)
    g.add_edge(START, "classify")
    g.add_conditional_edges("classify", route_kind, ["rag_answer", "refuse", "run_tools"])
    g.add_conditional_edges("run_tools", route_info, ["ask", "answer_by_level"])
    g.add_edge("rag_answer", END)
    g.add_edge("refuse", END)
    g.add_edge("ask", END)
    g.add_edge("answer_by_level", END)
    return g.compile(checkpointer=MemorySaver())


agent = build_graph()


def chat(message, history):
    # 역할: app.py가 부르는 약속된 입구. 질문을 에이전트에 보내 답변과 쓴 도구를 돌려준다
    # 받는 것: 사용자 말, 지금까지의 대화 기록
    # 돌려주는 것: (답변 글, 호출한 도구 이름 목록)
    if len(history) == 0:
        thread["id"] = str(uuid.uuid4())
        last_run["has_calc_panel"] = False
        last_run["has_senior_debt"] = True
    config = {"configurable": {"thread_id": thread["id"]}}
    state = agent.invoke({"question": message}, config)
    last_run["steps"] = state["steps"]
    last_run["tools"] = state["tools"]
    last_run["tool_logs"] = state.get("tool_logs", [])
    results = state.get("results", {})
    risk = results.get("analyze_risk")
    if isinstance(risk, dict) and "senior_debt" in risk:
        last_run["has_senior_debt"] = risk["senior_debt"] > 0
    has_new_calc = (isinstance(risk, dict) and "level" in risk) or (isinstance(results.get("check_small_tenant"), dict) and "tier" in results["check_small_tenant"])
    header, checklist, clauses = build_side_guide(state.get("kind", "용어"), results, message, state.get("waiting", False))
    keep_existing_calc = last_run.get("has_calc_panel", False) and not has_new_calc
    # [정여준 수정 · 5줄] 12/5 6a7d8b9 패널 유지, 오류 시 초기화, 빠진 최우선변제 안내, 정리
    last_run["side_changed"] = (len(history) == 0 or header != EMPTY_SIDE_GUIDE) and not keep_existing_calc
    if last_run["side_changed"]:
        last_run["side_header"] = header
        last_run["checklist"] = checklist
        last_run["clauses"] = clauses
        if has_new_calc:
            last_run["has_calc_panel"] = True
    last_run["model"] = model_name()
    return state["answer"], state["tools"]