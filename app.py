# app.py  [B] Gradio 웹 화면. 왼쪽 채팅창·PDF 업로드·도구 로그 + 오른쪽 체크리스트·특약 문구 패널
import os                  # 첨부 파일 이름만 꺼낼 때 쓴다
import gradio as gr
from pypdf import PdfReader             # 올린 전세계약서 PDF에서 글자를 뽑을 때 쓴다
from graph_tools import question_flow   # question_flow.chat(message, history)로 답을 받고, question_flow.last_run에서 실행 정보를 읽는다
from graph_tools.prompt_texts import EMPTY_SIDE_GUIDE  # 조건 입력 전 오른쪽 패널에 보여 줄 대기 안내 문구

MAX_PDF_CHARS = 6000  # PDF 글자가 너무 길면 토큰 한도를 넘기므로 앞부분 6000자까지만 읽는다
EXAMPLES = [          # [버튼 이름, 눌렀을 때 보낼 질문]. 기획서의 하루 시나리오(아침·낮·저녁) 순서
    ["아침 · 용어 질문", "중개사가 보낸 등기부에 '채권최고액', '을구'라고 적혀 있는데 무슨 뜻이야?"],
    ["낮 · 위험도 판정", "수원 팔달구 빌라, 보증금 1억5천, 시세 2억2천, 공시가 1억4천, 근저당 3천인데 안전해?"],
    ["저녁 · 계약 전 점검", "내일 계약서에 도장 찍어. 마지막으로 점검할 체크리스트랑 넣어야 할 특약 문구, 계약 당일에 다시 확인할 것 알려줘"],
]
EMPTY_INFO = "아직 질문이 없습니다."
HEADER = ("# 전세가드\n첫 전세 계약을 앞둔 사회초년생을 위한 계약 도우미입니다. 금액과 시·구 이름만 입력하세요 (이름·동·호수는 입력하지 마세요).\n\n"
          "> 변호사 자문이 아닌 공식 자료 기반 정보 안내입니다. 대한법률구조공단(132)·HUG 전세피해지원센터에서 확인하세요.")


# 받는 것: 업로드된 PDF 파일 경로 / 돌려주는 것: PDF에서 뽑은 글자
# 왜 필요한가: 사용자가 올린 전세계약서 PDF를 파일로 저장하지 않고 메모리에서만 읽어 질문에 붙이기 위해
def read_pdf(file_path):
    if not file_path:                                      # 올린 파일이 없으면
        return ""                                          # 빈 글자를 돌려준다
    reader = PdfReader(file_path)                          # PDF 파일을 연다
    pages = []                                             # 쪽별 글자를 담을 리스트
    for page in reader.pages:                              # 한 쪽씩 꺼낸다
        text = page.extract_text()                         # 그 쪽의 글자를 뽑는다
        if text:                                           # 글자가 있으면
            pages.append(text.strip())                     # 리스트에 추가한다
    joined = "\n\n".join(pages)                            # 쪽별 글자를 합친다
    return joined[:MAX_PDF_CHARS]                          # 토큰 한도를 넘지 않게 길이를 제한한다


# 받는 것: 없음 / 돌려주는 것: 마지막 실행의 단계·도구 상세 설명·모델 마크다운 글
# 왜 필요한가: 읽는 사람이 어떤 도구를 어떤 값으로 어떻게 썼는지 바로 이해할 수 있게 보여 주기 위해
def info_text():
    run = question_flow.last_run                           # question_flow.py가 매번 남겨 두는 실행 정보
    if len(run["steps"]) == 0:                             # 아직 실행 기록이 없으면
        return EMPTY_INFO                                  # 안내 문구만 돌려준다
    lines = ["**진행 순서**"]                              # 출력할 줄을 담는 리스트
    for step in run["steps"]:                              # 지나온 단계를 하나씩 꺼낸다
        lines.append("- " + step)                          # 불릿 목록으로 붙인다
    logs = run.get("tool_logs", [])                        # 도구별 상세 설명 목록을 꺼낸다
    if len(logs) > 0:                                      # 상세 설명이 있으면
        lines.append("\n**도구 사용 내역 (상세)**")        # 제목 추가
        for item in logs:                                  # 도구별 설명을 하나씩 꺼낸다
            lines.append("- " + item)                      # 읽는 사람 기준의 한국어 문장으로 출력
    elif len(run["tools"]) > 0:                            # 상세 설명이 비어 있고 이름만 있으면
        lines.append("\n**사용한 도구**: " + ", ".join(run["tools"]))
    else:                                                  # 호출한 도구가 전혀 없으면
        lines.append("\n**사용한 도구**: 없음")
    lines.append("\n**사용 모델**: " + run["model"])       # 사용 모델 줄 추가
    return "\n".join(lines)                                # 줄바꿈으로 합쳐 돌려준다


# 받는 것: 없음 / 돌려주는 것: (오른쪽 패널 제목, 체크박스 목록 업데이트, 특약 문구 업데이트)
# 왜 필요한가: 사용자가 조건을 입력했을 때만 맞춤 체크리스트(네모박스)와 특약을 오른쪽 패널에 띄우기 위해
def side_guide_outputs():
    run = question_flow.last_run                                                # 마지막 실행 결과를 꺼낸다
    header = run.get("side_header", EMPTY_SIDE_GUIDE)                           # 오른쪽 패널 제목
    checklist = run.get("checklist", [])                                        # 체크박스에 넣을 항목 리스트
    clauses = run.get("clauses", "")                                            # 추천 특약 문구 글자
    box_update = gr.update(choices=checklist, value=[], visible=len(checklist) > 0)  # 항목이 있을 때만 네모박스 체크리스트를 보여 준다
    clause_update = gr.update(value=clauses, visible=clauses != "")             # 특약이 있을 때만 특약 칸을 보여 준다
    return header, box_update, clause_update


# 받는 것: 사용자 입력 글, 첨부 PDF 경로, 대화 기록 / 돌려주는 것: (빈 입력칸, 빈 파일칸, 새 대화 기록, 실행 로그, 오른쪽 제목, 체크리스트, 특약)
# 왜 필요한가: 질문과 전세계약서 PDF 내용을 함께 에이전트에게 보내고 채팅창·로그·맞춤 체크리스트를 갱신하기 위해
def send(message, pdf_file, history):
    clean_msg = message.strip()                                                # 앞뒤 공백을 없앤다
    if clean_msg == "" and not pdf_file:                                       # 글도 없고 파일도 없으면
        header, box_up, clause_up = side_guide_outputs()                       # 현재 오른쪽 패널 상태를 유지한다
        return "", None, history, info_text(), header, box_up, clause_up
    user_label = clean_msg                                                     # 채팅창에 표시할 사용자 말
    prompt_msg = clean_msg                                                     # 에이전트에게 실제로 보낼 질문
    if pdf_file:                                                               # 전세계약서 PDF가 올라왔으면
        file_name = os.path.basename(str(pdf_file))                            # 파일 이름만 꺼낸다
        if prompt_msg == "":                                                   # 질문 글 없이 PDF만 올렸으면
            prompt_msg = "첨부한 전세계약서 PDF를 읽고 위험 요소와 확인해야 할 특약·주의사항을 알려줘."
            user_label = "[PDF 첨부: " + file_name + "] 계약서 검토 요청"      # 채팅창 표시 문구
        else:                                                                  # 질문 글과 함께 올렸으면
            user_label = prompt_msg + "\n\n[PDF 첨부: " + file_name + "]"      # 질문 아래에 첨부 표시
        try:
            pdf_text = read_pdf(pdf_file)                                      # PDF에서 글자를 뽑는다
        except Exception as error:                                             # 깨진 PDF 등 읽기 실패 시
            pdf_text = ""                                                      # 본문은 비워 둔다
            prompt_msg = prompt_msg + "\n\n(PDF를 읽는 중 오류가 났습니다: " + str(error) + ")"
        if pdf_text != "":                                                     # 뽑은 글자가 있으면
            prompt_msg = prompt_msg + "\n\n[첨부한 전세계약서 PDF 내용]\n" + pdf_text
        else:                                                                  # 스캔 이미지 PDF라 글자가 없으면
            prompt_msg = prompt_msg + "\n\n(첨부한 PDF에서 글자를 읽지 못했습니다. 스캔본일 수 있습니다.)"
    try:
        answer, tools = question_flow.chat(prompt_msg, history)                # 에이전트에게 질문한다
    except Exception as error:                                                 # API 키·네트워크 등 오류가 나도 화면이 죽지 않게 막는다
        answer = "답변을 만드는 중 오류가 났습니다. `.env`의 `GEMINI_API_KEY`와 네트워크·무료 요청 한도를 확인해 주세요.\n\n" + str(error)
    history = history + [{"role": "user", "content": user_label}, {"role": "assistant", "content": answer}]
    header, box_up, clause_up = side_guide_outputs()                           # 조건에 맞춰 생성된 체크리스트·특약을 꺼낸다
    return "", None, history, info_text(), header, box_up, clause_up           # 화면과 오른쪽 패널을 모두 갱신한다


# 받는 것: 없음 / 돌려주는 것: (빈 입력칸, 빈 파일칸, 빈 대화 기록, 초기 실행 로그, 대기 문구, 빈 체크리스트, 빈 특약)
# 왜 필요한가: '새 대화' 버튼을 눌렀을 때 화면·기억·오른쪽 패널을 초기 상태로 비우기 위해
def reset():
    empty_box = gr.update(choices=[], value=[], visible=False)                 # 체크리스트를 비우고 숨긴다
    empty_clause = gr.update(value="", visible=False)                          # 특약 칸을 비우고 숨긴다
    return "", None, [], EMPTY_INFO, EMPTY_SIDE_GUIDE, empty_box, empty_clause


with gr.Blocks(title="전세가드") as demo:                                                  # 화면 전체 틀
    gr.Markdown(HEADER)                                                                    # 상단 제목과 면책 문구 표시
    gr.Markdown("**사용 중인 모델**: " + question_flow.model_name())                       # 현재 사용 모델 표시
    with gr.Row():                                                                         # 화면을 왼쪽(채팅)과 오른쪽(체크리스트·특약)으로 나눈다
        with gr.Column(scale=2):                                                           # 왼쪽 채팅 영역 (넓게)
            chatbot = gr.Chatbot(height=420, label="대화")                                 # 채팅창
            box = gr.Textbox(placeholder="질문을 입력하고 Enter", show_label=False)        # 입력칸
            pdf_input = gr.File(label="전세계약서 PDF (선택)", file_types=[".pdf"], type="filepath")  # 계약서 PDF 업로드 칸
            buttons = []                                                                   # 예시 질문 버튼을 담을 리스트
            with gr.Row():                                                                 # 버튼들을 가로로 나열한다
                for example in EXAMPLES:                                                   # 예시 질문 3개를 하나씩 꺼낸다
                    buttons.append(gr.Button(example[0]))                                  # 버튼 이름으로 버튼을 만든다
            info = gr.Markdown(EMPTY_INFO)                                                 # 진행 순서·도구 사용 내역·모델 표시칸
            clear = gr.Button("새 대화")                                                   # 대화 초기화 버튼
        with gr.Column(scale=1):                                                           # 오른쪽 맞춤 체크리스트·특약 영역
            side_header = gr.Markdown(EMPTY_SIDE_GUIDE)                                    # 조건 입력 전에는 안내 문구만 표시
            checklist_box = gr.CheckboxGroup(choices=[], value=[], label="맞춤 체크리스트 (네모박스를 눌러 체크하세요)", visible=False, interactive=True)
            clause_box = gr.Markdown("", visible=False)                                    # 조건에 맞는 특약 문구 표시칸
    outputs = [box, pdf_input, chatbot, info, side_header, checklist_box, clause_box]      # send·reset이 한꺼번에 갱신할 화면 요소 목록
    box.submit(send, [box, pdf_input, chatbot], outputs)
    for i in range(len(EXAMPLES)):                                                         # 각 예시 버튼에 클릭 동작을 연결한다
        buttons[i].click(send, [gr.State(EXAMPLES[i][1]), pdf_input, chatbot], outputs)
    clear.click(reset, None, outputs)                                                      # 새 대화 버튼을 누르면 reset 실행

if __name__ == "__main__":
    demo.launch(server_name="127.0.0.1")                                                   # 로컬 브라우저에서 Gradio 서버 실행

