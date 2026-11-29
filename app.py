# app.py  [B] Gradio 웹 화면. 채팅창 + 예시 질문 버튼 3개 + 지나온 단계·호출된 도구·사용 모델 표시
import gradio as gr
from graph_tools import question_flow  # question_flow.chat(message, history)로 답을 받고, question_flow.last_run에서 실행 정보를 읽는다

EXAMPLES = [  # [버튼 이름, 눌렀을 때 보낼 질문]. 기획서의 하루 시나리오(아침·낮·저녁) 순서
    ["아침 · 용어 질문", "중개사가 보낸 등기부에 '채권최고액', '을구'라고 적혀 있는데 무슨 뜻이야?"],
    ["낮 · 위험도 판정", "수원 팔달구 빌라, 보증금 1억5천, 시세 2억2천, 공시가 1억4천, 근저당 3천인데 안전해?"],
    ["저녁 · 계약 전 점검", "내일 계약서에 도장 찍어. 계약 전에 마지막으로 점검할 체크리스트랑 특약 문구, 당일 행동 순서 알려줘"],
]
EMPTY_INFO = "아직 질문이 없습니다."
HEADER = ("# 전세가드\n첫 전세 계약을 앞둔 사회초년생을 위한 계약 도우미입니다. 금액과 시·구 이름만 입력하세요 (이름·동·호수는 입력하지 마세요).\n\n"
          "> 변호사 자문이 아닌 공식 자료 기반 정보 안내입니다. 대한법률구조공단(132)·HUG 전세피해지원센터에서 확인하세요.")


def info_text():          # 받는 값 없음. 마지막 실행의 단계·도구·모델을 마크다운 글로 만들어 돌려줌
    run = question_flow.last_run  # question_flow.py가 매번 남겨 두는 실행 정보
    if len(run["steps"]) == 0:
        return EMPTY_INFO
    lines = ["**지나온 단계**"]
    for step in run["steps"]:
        lines.append("- " + step)
    tools_text = "없음"
    if len(run["tools"]) > 0:
        tools_text = ", ".join(run["tools"])
    lines.append("\n**호출된 도구**: " + tools_text)
    lines.append("\n**사용 모델**: " + run["model"])
    return "\n".join(lines)


def send(message, history):                           # 입력한 말과 대화 기록을 받아 (빈 입력칸, 답을 붙인 대화 기록, 실행 정보 글)을 돌려줌
    if message.strip() == "":
        return "", history, info_text()               # 빈 입력이면 아무것도 안 한다
    try:
        answer, tools = question_flow.chat(message, history)  # 에이전트에게 질문한다
    except Exception as error:                        # 모델 서버가 꺼져 있는 등의 오류가 나도 화면이 죽지 않게 한다
        answer = "답변을 만드는 중 오류가 났습니다. 모델 서버(Ollama)가 켜져 있는지 확인해 주세요.\n\n" + str(error)
    history = history + [{"role": "user", "content": message}, {"role": "assistant", "content": answer}]
    return "", history, info_text()


def reset():  # 받는 값 없음. 입력칸·대화·실행 정보를 비워서 돌려줌 (대화가 비면 question_flow.chat이 새 대화로 시작한다)
    return "", [], EMPTY_INFO


with gr.Blocks(title="전세가드") as demo:                                                  # 화면 전체 틀
    gr.Markdown(HEADER)
    gr.Markdown("**사용 중인 모델**: " + question_flow.model_name())
    chatbot = gr.Chatbot(height=420, label="대화")                                         # 채팅창
    box = gr.Textbox(placeholder="질문을 입력하고 Enter", show_label=False)                # 입력칸
    buttons = []                                                                           # 예시 질문 버튼들
    with gr.Row():
        for example in EXAMPLES:
            buttons.append(gr.Button(example[0]))                                          # 버튼 이름
    info = gr.Markdown(EMPTY_INFO)                                                         # 지나온 단계·도구·모델 표시칸
    clear = gr.Button("새 대화")
    box.submit(send, [box, chatbot], [box, chatbot, info])                                 # Enter를 누르면 send 실행
    for i in range(len(EXAMPLES)):
        buttons[i].click(send, [gr.State(EXAMPLES[i][1]), chatbot], [box, chatbot, info])  # 버튼을 누르면 그 질문으로 send 실행
    clear.click(reset, None, [box, chatbot, info])

if __name__ == "__main__":
    demo.launch(server_name="127.0.0.1")  # 0.0.0.0: GPU 서버에서 띄워도 다른 PC 브라우저로 접속 가능
