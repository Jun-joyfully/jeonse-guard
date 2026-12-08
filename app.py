# app.py  [하민우] Gradio 웹 화면. 왼쪽 채팅창·도구 로그 + 오른쪽 체크리스트·특약 문구 패널
# 역할: Gradio 웹 화면 (http://localhost:7860)
# 흐름: 질문 입력 → send() → question_flow.chat() → 채팅창 + info_text() 로그 + side_guide_outputs() 패널
# [정여준 수정] 표시가 붙은 곳은 정여준이 AI(Claude Code) 도움으로 고친 부분입니다. 표시 아래 이어진 줄이 해당하며, 지운 줄은 git show 커밋번호로 봅니다.
import gradio as gr
from graph_tools import question_flow
from graph_tools.prompt_texts import EMPTY_SIDE_GUIDE

EXAMPLES = [
    ["아침 · 용어 질문", "중개사가 보낸 등기부에 '채권최고액', '을구'라고 적혀 있는데 무슨 뜻이야?"],
    ["낮 · 위험도 판정", "수원 팔달구 빌라, 보증금 1억5천, 시세 2억2천, 공시가 1억4천, 근저당 3천인데 안전해?"],
    ["저녁 · 계약 전 점검", "내일 계약서에 도장 찍어. 마지막으로 점검할 체크리스트랑 넣어야 할 특약 문구, 계약 당일에 다시 확인할 것 알려줘"],
]
EMPTY_INFO = "아직 질문이 없습니다."
# [정여준 수정 · 1줄] 12/5 6a7d8b9 패널 유지, 오류 시 초기화, 빠진 최우선변제 안내, 정리
ERROR_INFO = "이번 질문은 오류가 나서 진행 기록이 없습니다."
HEADER = ("# 전세가드\n첫 전세 계약을 앞둔 사회초년생을 위한 계약 도우미입니다. 금액과 시·구 이름만 입력하세요 (이름·동·호수는 입력하지 마세요).\n\n"
          "> 변호사 자문이 아닌 공식 자료 기반 정보 안내입니다. 대한법률구조공단(132)·HUG 전세피해지원센터에서 확인하세요.")


def info_text():
    # 역할: 마지막 실행의 단계·도구·모델을 화면 왼쪽 로그 글로 만든다
    # 받는 것: 없음
    # 돌려주는 것: 마지막 실행의 단계·도구 상세 설명·모델 마크다운 글
    run = question_flow.last_run
    if len(run["steps"]) == 0:
        return EMPTY_INFO
    lines = ["**진행 순서**"]
    for step in run["steps"]:
        lines.append("- " + step)
    logs = run.get("tool_logs", [])
    if len(logs) > 0:
        lines.append("\n**도구 사용 내역 (상세)**")
        for item in logs:
            lines.append("- " + item)
    else:
        lines.append("\n**사용한 도구**: 없음")
    lines.append("\n**사용 모델**: " + run["model"])
    return "\n".join(lines)


def side_guide_outputs():
    # 역할: 조건이 바뀌었을 때만 오른쪽 패널(체크리스트·특약)을 새로 그린다
    # 받는 것: 없음
    # 돌려주는 것: (오른쪽 패널 제목, 체크박스 목록 업데이트, 특약 문구 업데이트)
    run = question_flow.last_run
    # [정여준 수정 · 5줄] 12/5 6a7d8b9 패널 유지, 오류 시 초기화, 빠진 최우선변제 안내, 정리
    if not run["side_changed"]:
        return gr.update(), gr.update(), gr.update()
    header = run["side_header"]
    checklist = run["checklist"]
    clauses = run["clauses"]
    box_update = gr.update(choices=checklist, value=[], visible=len(checklist) > 0)
    clause_update = gr.update(value=clauses, visible=clauses != "")
    return header, box_update, clause_update


# [정여준 수정 · 7줄] 12/5 6a7d8b9 패널 유지, 오류 시 초기화, 빠진 최우선변제 안내, 정리
def empty_panel():
    # 역할: 오른쪽 패널을 비운다 (새 대화·오류 때 이전 내용이 남지 않게)
    # 받는 것: 없음
    # 돌려주는 것: (대기 문구, 숨긴 빈 체크리스트, 숨긴 빈 특약)
    empty_box = gr.update(choices=[], value=[], visible=False)
    empty_clause = gr.update(value="", visible=False)
    return EMPTY_SIDE_GUIDE, empty_box, empty_clause


def send(message, history):
    # 역할: 보내기 버튼: 질문을 에이전트에 보내고 채팅창·로그·패널을 갱신한다
    # 받는 것: 사용자 입력 글, 대화 기록
    # 돌려주는 것: (빈 입력칸, 새 대화 기록, 실행 로그, 오른쪽 제목, 체크리스트, 특약)
    clean_msg = message.strip()
    if clean_msg == "":
        # [정여준 수정 · 1줄] 12/5 6a7d8b9 패널 유지, 오류 시 초기화, 빠진 최우선변제 안내, 정리
        return "", history, gr.update(), gr.update(), gr.update(), gr.update()
    try:
        answer, tools = question_flow.chat(clean_msg, history)
        # [정여준 수정 · 2줄] 12/5 6a7d8b9 패널 유지, 오류 시 초기화, 빠진 최우선변제 안내, 정리
        log = info_text()
        header, box_up, clause_up = side_guide_outputs()
    except Exception as error:
        answer = "답변을 만드는 중 오류가 났습니다. `.env`의 `GEMINI_API_KEY`와 네트워크·무료 요청 한도를 확인해 주세요.\n\n" + str(error)
        # [정여준 수정 · 2줄] 12/5 6a7d8b9 패널 유지, 오류 시 초기화, 빠진 최우선변제 안내, 정리
        log = ERROR_INFO
        header, box_up, clause_up = empty_panel()
    history = history + [{"role": "user", "content": clean_msg}, {"role": "assistant", "content": answer}]
    # [정여준 수정 · 1줄] 12/5 6a7d8b9 패널 유지, 오류 시 초기화, 빠진 최우선변제 안내, 정리
    return "", history, log, header, box_up, clause_up


def reset():
    # 역할: 새 대화 버튼: 화면·대화 기억·오른쪽 패널을 처음 상태로 비운다
    # 받는 것: 없음
    # 돌려주는 것: (빈 입력칸, 빈 대화 기록, 초기 실행 로그, 대기 문구, 빈 체크리스트, 빈 특약)
    # [정여준 수정 · 2줄] 12/5 6a7d8b9 패널 유지, 오류 시 초기화, 빠진 최우선변제 안내, 정리
    header, empty_box, empty_clause = empty_panel()
    return "", [], EMPTY_INFO, header, empty_box, empty_clause


with gr.Blocks(title="전세가드") as demo:
    gr.Markdown(HEADER)
    gr.Markdown("**사용 중인 모델**: " + question_flow.model_name())
    with gr.Row():
        with gr.Column(scale=2):
            chatbot = gr.Chatbot(height=420, label="대화")
            box = gr.Textbox(placeholder="질문을 입력하고 Enter", show_label=False)
            buttons = []
            with gr.Row():
                for example in EXAMPLES:
                    buttons.append(gr.Button(example[0]))
            info = gr.Markdown(EMPTY_INFO)
            clear = gr.Button("새 대화")
        with gr.Column(scale=1):
            side_header = gr.Markdown(EMPTY_SIDE_GUIDE)
            checklist_box = gr.CheckboxGroup(choices=[], value=[], label="맞춤 체크리스트 (네모박스를 눌러 체크하세요)", visible=False, interactive=True)
            clause_box = gr.Markdown("", visible=False)
    outputs = [box, chatbot, info, side_header, checklist_box, clause_box]
    box.submit(send, [box, chatbot], outputs)
    for i in range(len(EXAMPLES)):
        buttons[i].click(send, [gr.State(EXAMPLES[i][1]), chatbot], outputs)
    clear.click(reset, None, outputs)

if __name__ == "__main__":
    demo.launch(server_name="127.0.0.1")