# question_flow.py  [B] LangGraph 에이전트. 분류 → (문서 답변 | 조회 불가 안내 | 도구 실행 → 정보 확인 → 되묻기 또는 판정별 답변)
import os    # 환경변수(.env 값) 읽기
import uuid  # 새 대화 번호 만들기
from typing import TypedDict
from dotenv import load_dotenv
from langgraph.graph import StateGraph, START, END
from langgraph.checkpoint.memory import MemorySaver
from rag_llm.select_model import get_llm
from rag_llm.search_documents import search_docs
from graph_tools.risk_calculator import TOOLS, TOOL_BY_NAME
from graph_tools.prompt_texts import SYSTEM_PROMPT, DISCLAIMER, LEVEL_GUIDE, LEVEL_QUERY, CLASSIFY_PROMPT, clean, risk_text, tenant_text

load_dotenv()                                       # .env의 LLM=ollama 또는 gemini 값을 읽어 온다
thread = {"id": "1"}                                # 지금 대화의 번호. 번호가 같으면 MemorySaver가 앞 대화를 기억한다
last_run = {"steps": [], "tools": [], "model": ""}  # app.py가 화면에 보여 주려고 읽어 가는 마지막 실행 정보


class State(TypedDict, total=False):  # 상태 딕셔너리에 들어갈 키 이름 목록 (클래스 모양이지만 키 선언일 뿐)
    question: str                     # 이번에 들어온 질문
    messages: list                    # 지금까지의 대화 (사용자·AI 말)
    kind: str                         # 질문 종류: 용어 / 위험도 / 조회불가
    waiting: bool                     # True면 되묻고 답을 기다리는 중
    results: dict                     # 도구 이름 → 도구 결과
    note: str                         # 도구를 고르지 않았을 때 LLM이 한 말
    steps: list                       # 지나온 단계 (화면 표시용)
    tools: list                       # 호출한 도구 이름 (화면 표시용)
    answer: str                       # 화면에 보여 줄 최종 답


def ask_llm(prompt):  # 프롬프트(글자)를 LLM에게 보내고 깔끔한 답 글자를 돌려줌
    return clean(get_llm().invoke(prompt).content)


def finish(state, body, steps, tools):                                       # 완성된 답 본문을 받아 대화에 기록하고, 화면용 최종 답(+면책 문구)을 돌려줌
    messages = state["messages"] + [{"role": "assistant", "content": body}]  # 다음 질문 때 LLM이 볼 수 있게 기록
    return {"messages": messages, "answer": body + DISCLAIMER, "waiting": False,
            "steps": state["steps"] + steps, "tools": state["tools"] + tools}


def classify(state):              # (1단계) 질문을 받아 종류(용어/위험도/조회불가)를 정해 상태에 넣어 돌려줌
    messages = state.get("messages", []) + [{"role": "user", "content": state["question"]}]
    kind = state.get("kind", "")
    if not state.get("waiting"):  # 되묻기 직후의 답이면 종류를 다시 정하지 않고 그대로 둔다
        answer = ask_llm(CLASSIFY_PROMPT + state["question"])
        kind = "용어"             # 애매하면 문서 답변으로
        if "조회불가" in answer:
            kind = "조회불가"
        elif "위험도" in answer:
            kind = "위험도"
    return {"messages": messages, "kind": kind, "results": {}, "note": "", "steps": ["질문 분류: " + kind], "tools": []}


def route_kind(state):  # (분기 1) 질문 종류를 보고 다음에 갈 노드 이름을 돌려줌
    if state["kind"] == "조회불가":
        return "refuse"
    if state["kind"] == "위험도":
        return "run_tools"
    return "rag_answer"


def rag_answer(state):  # (용어 질문) 안내서에서 조각을 찾고, 그 내용만 근거로 쉬운 설명을 써서 돌려줌
    docs = search_docs(state["question"])
    prompt = (SYSTEM_PROMPT + "\n\n[안내서 조각]\n" + docs + "\n\n[질문]\n" + state["question"] +
              "\n\n안내서 조각에 있는 내용만 근거로 답하고, 끝에 출처(문서명·쪽수)를 적어라.")
    return finish(state, ask_llm(prompt), ["문서 검색: search_docs", "답변 작성"], ["search_docs"])


def refuse(state):  # (조회 불가 질문) 조회할 수 없다고 말하고, 대신 할 수 있는 방법을 안내서에서 찾아 돌려줌
    docs = search_docs("집주인 세금 체납 확인 방법 납세증명서 안심전세앱")
    prompt = (SYSTEM_PROMPT + "\n\n[안내서 조각]\n" + docs + "\n\n[질문]\n" + state["question"] +
              "\n\n개인 세무 정보는 조회할 수 없다고 먼저 말하고, 안내서 조각에서 대신 할 수 있는 방법만 안내해라.")
    return finish(state, ask_llm(prompt), ["조회 불가 안내", "문서 검색: search_docs"], ["search_docs"])


def run_one_tool(name, args):                     # 도구 이름과 인자(딕셔너리)를 받아 그 함수를 실행하고 결과를 돌려줌
    try:
        return TOOL_BY_NAME[name](**args)         # **args: 딕셔너리를 "이름=값" 인자들로 펼쳐서 넘긴다
    except TypeError:
        return {"missing": ["금액과 지역 정보"]}  # LLM이 인자를 잘못 만들었으면 값을 다시 받는 것으로 처리


def run_tools(state):                                                         # (도구 호출) LLM이 대화를 보고 도구를 고르면, 그 도구를 실행해 결과를 모아 돌려줌
    llm = get_llm().bind_tools(TOOLS)                                         # LLM에게 도구 3개의 이름·설명을 알려 준다
    reply = llm.invoke([{"role": "system", "content": SYSTEM_PROMPT}] + state["messages"])
    results = {}
    names = []
    for call in reply.tool_calls:                                             # LLM이 "이 도구를 이 값으로 불러줘"라고 요청한 목록
        if call["name"] in TOOL_BY_NAME:
            results[call["name"]] = run_one_tool(call["name"], call["args"])  # 실행은 우리 코드가 한다
            names.append(call["name"])
    step = "도구 실행: " + ", ".join(names)
    if len(names) == 0:
        step = "도구 실행: 고른 도구 없음"
    return {"results": results, "note": clean(reply.content), "steps": state["steps"] + [step], "tools": names}


def collect_missing(results):  # 도구 결과들을 훑어서 "빠졌다"고 한 값의 이름 목록을 돌려줌
    missing = []
    for name in results:
        if isinstance(results[name], dict) and "missing" in results[name]:
            missing = missing + results[name]["missing"]
    return missing


def route_info(state):  # (분기 2 · 정보 확인) 값이 빠졌거나 도구가 안 불렸으면 되묻기, 아니면 판정별 답변으로
    if len(state["results"]) == 0 or len(collect_missing(state["results"])) > 0:
        return "ask"
    return "answer_by_level"


def ask(state):               # (되묻기) 빠진 값을 쉬운 말로 물어보는 질문을 만들고, "답을 기다리는 중"으로 표시해 돌려줌
    missing = collect_missing(state["results"])
    text = state["note"]      # 도구가 안 불렸다면 LLM이 한 말을 그대로 쓴다
    if len(missing) > 0:
        text = ask_llm("사용자에게 아래 값을 알려 달라고 쉬운 말로 짧게 물어라. 절대 추정하지 마라. 금액은 '1억5천'처럼 말해도 되고, "
                       "근저당 설정일은 '2023-05-10'처럼 날짜로 부탁해라.\n필요한 값: " + ", ".join(missing))
    if text == "":
        text = "계산에 필요한 집 정보(보증금, 시세, 공시가격, 근저당 금액)를 알려주세요."
    result = finish(state, text, ["정보 확인: 빠진 값 있음 → 되묻기"], [])
    result["waiting"] = True  # 다음 입력은 이 질문에 대한 답이다
    return result


def answer_by_level(state):                         # (판정별 답변) 도구 계산 결과를 그대로 보여 주고, 판정에 맞는 체크리스트·특약 안내를 붙여 돌려줌
    results = state["results"]
    parts = []
    level = "없음"
    if "analyze_risk" in results:
        level = results["analyze_risk"]["level"]    # 판정은 파이썬 if문 결과를 그대로 쓴다
        parts.append(risk_text(results["analyze_risk"]))
    if "check_small_tenant" in results:
        parts.append(tenant_text(results["check_small_tenant"]))
    summary = "\n\n".join(parts)
    docs = results.get("search_docs", "")           # LLM이 문서 검색 도구도 골랐다면 그 결과를 쓴다
    if docs == "":
        docs = search_docs(LEVEL_QUERY[level])      # 아니면 판정에 맞는 내용을 우리가 찾는다
    prompt = (SYSTEM_PROMPT + "\n\n[도구 계산 결과]\n" + summary + "\n\n[안내서 조각]\n" + docs + "\n\n[질문]\n" + state["question"] +
              "\n\n" + LEVEL_GUIDE[level] + " 판정과 숫자는 도구 계산 결과를 그대로 쓰고 바꾸지 마라. 끝에 출처를 적어라.")
    body = summary + "\n\n" + ask_llm(prompt)
    new_steps = ["문서 검색: search_docs", "답변 작성"]
    if level != "없음":
        new_steps = ["판정: " + level] + new_steps  # 위험도 계산을 했을 때만 판정 단계를 적는다
    new_tools = []
    if "search_docs" not in state["tools"]:         # LLM이 이미 골랐다면 중복해서 적지 않는다
        new_tools = ["search_docs"]
    return finish(state, body, new_steps, new_tools)


def model_name():  # 지금 쓰는 모델 이름을 돌려줌 (화면 표시용)
    if os.getenv("LLM") == "gemini":
        return "Gemini (질문이 구글 서버로 전송됨)"
    return "Qwen3.5 9B (로컬 Ollama, 질문이 밖으로 나가지 않음)"


def build_graph():                                                                          # 노드와 화살표를 이어 붙여 에이전트(그래프)를 만들어 돌려줌
    g = StateGraph(State)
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


def chat(message, history):                                 # 사용자 말과 지금까지의 대화를 받아 (답변 글, 호출한 도구 이름 목록)을 돌려줌 (app.py가 부르는 함수)
    if len(history) == 0:                                   # 화면의 대화가 비어 있으면 새 대화로 보고 번호를 새로 만든다 (= 기억도 새로 시작)
        thread["id"] = str(uuid.uuid4())
    config = {"configurable": {"thread_id": thread["id"]}}  # 이 번호의 대화 기억을 쓰라고 알려 준다
    state = agent.invoke({"question": message}, config)     # 그래프를 한 번 돌린다
    last_run["steps"] = state["steps"]                      # 화면에 보여 줄 정보를 남겨 둔다
    last_run["tools"] = state["tools"]
    last_run["model"] = model_name()
    return state["answer"], state["tools"]
