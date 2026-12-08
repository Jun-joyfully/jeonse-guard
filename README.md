# 전세가드 (jeonse-guard)

첫 전세를 구하는 사회초년생이 금액을 입력하면, 계산 도구로 위험도를 따지고
공식 안내서를 근거로 설명·체크리스트·특약 문구를 주는 AI 에이전트입니다.

> 변호사 자문이 아닌 공식 자료 기반 정보 안내입니다. 개인정보(이름·주민번호·상세 주소)는 입력받지 않고, 대화는 파일에 저장하지 않습니다.

현재 상태: 문서 저장·검색, 계산 도구, LangGraph 흐름, 화면이 동작합니다. 필수 테스트 4종의 실행 결과는 [records/test_results.md](records/test_results.md)에 있습니다.

## 사용 기술

- RAG: Gemini 임베딩(`gemini-embedding-001`) + Chroma로 공식 안내서 검색
- 도구 호출: 위험도 계산, 최우선변제 확인, 문서 검색
- (가점) LangGraph: 질문 분류, 되묻기, 판정별 답변 분기
- LLM: Gemini API (`gemini-3.5-flash-lite`). 질문과 문서 조각이 구글 서버로 전송됩니다.

## 처음 한 번 준비하기

Windows PowerShell과 Python 3.14에서 확인했습니다.

1. VS Code에서 `Ctrl+Shift+P` → **Git: Clone** → 저장소 주소 붙여넣기
2. VS Code 확장 탭에서 **Python** 설치
3. 가상환경 만들기: `py -m venv .venv` (Linux: `python3 -m venv .venv`)
4. 가상환경 켜기: `.venv\Scripts\Activate.ps1` (Linux: `source .venv/bin/activate`)
5. 패키지 설치: `pip install -r requirements.txt`
6. 설정 파일 만들기: `Copy-Item .env.example .env` (Linux: `cp .env.example .env`)

Gemini 키는 `.env`에만 적습니다. **`.env`는 절대 커밋하지 않습니다.**

## Gemini API 키 준비

1. [Google AI Studio](https://aistudio.google.com)에서 API 키를 발급합니다.
2. `.env`의 `GEMINI_API_KEY=` 뒤에 붙여 넣습니다. 채팅이나 커밋에는 절대 넣지 않습니다.
3. AI Studio의 Rate limit 화면에서 쓰는 모델의 무료 하루 요청 수를 확인합니다.

무료 등급은 하루 요청 수에 한도가 있고, 한국 시각 오후 5시(태평양 시간 자정)에 초기화됩니다. 같은 질문을 반복하는 테스트는 줄여 주세요.

## 실행 방법

항상 `jeonse-guard` 폴더에서 실행합니다.

1. `python -m rag_llm.save_documents` (처음 한 번, 약 7~9분. 무료 한도 때문에 나눠서 보냅니다)
2. `python app.py` 실행 후 브라우저에서 `http://localhost:7860`

`pdf_files/`에 들어 있는 공식 문서입니다. 체크리스트는 종합안내서 부록과 내용이 같아 저장할 때 뺍니다.

- 국토부 전세사기 피해예방 종합안내서 + 안심 전세계약 체크리스트
- 서울시 「전세사기 예방 A to Z」
- 주택임대차 표준계약서
- 주택임대차보호법 + 시행령

## 알려진 한계

- Gemini 무료 등급은 하루 한도가 있습니다. 지금 답변 모델은 하루 500번(2026-12-06 AI Studio 확인)이고 질문 1개에 1~3번 씁니다. 문서 검색에 쓰는 임베딩 모델은 하루 1,000번입니다. 한도는 바뀔 수 있으니 AI Studio에서 확인합니다.
- 위험도와 최우선변제를 함께 물었는데 근저당 설정일이 없으면, 위험도를 먼저 답하고 최우선변제는 설정일을 넣어 다시 물어 달라고 안내합니다.
- 수도권 과밀억제권역은 시·군·구 이름으로만 구분합니다. 동에 따라 달라지는 인천(송도 등)·남양주·시흥은 법령과 다를 수 있어 '확인 필요' 안내를 붙입니다.
- 부채비율 80%·70%는 흔히 쓰는 경고 기준이며, HUG의 부채비율 계산법과 같지 않습니다.

## 폴더와 파일

```
jeonse-guard/
├── app.py                      # [하민우] Gradio 웹 화면 실행
│
├── rag_llm/                    # [정여준] 문서 검색 + AI 모델
│   ├── save_documents.py       #     PDF를 조각내어 저장
│   ├── search_documents.py     #     비슷한 문서 조각 찾기 (출처·쪽수 포함)
│   └── select_model.py         #     Gemini 모델 만들기
│
├── graph_tools/                # [하민우] LangGraph 흐름 + 계산 도구
│   ├── question_flow.py        #     질문 분류, 되묻기, 답변 순서
│   ├── risk_calculator.py      #     전세 위험도·최우선변제 계산
│   └── prompt_texts.py         #     AI 지시문과 안내 문구
│
├── pdf_files/                  # [정여준] 공식 안내서 PDF
└── records/                    # [정여준] 시나리오·테스트 기록
    ├── scenario.md             #     시나리오와 테스트 기대값
    └── test_results.md         #     실제 테스트 결과
```

`chroma_db/`는 `save_documents.py`가 만들며 GitHub에 올리지 않습니다.

## 파일 사이 약속

이 모양을 바꿀 때는 먼저 팀원에게 알립니다.

| 만드는 사람 | 함수 | 쓰는 곳 |
|---|---|---|
| 정여준 | `get_llm()` → 모델                                          | `question_flow.py`                       |
| 정여준 | `search_docs(query: str) -> str` (LLM이 읽을 설명문 포함)     | `risk_calculator.py`, `question_flow.py` |
| 하민우 | `chat(message, history) -> (답변, 호출한_도구_목록)`          | `app.py`                                 |

금액은 모두 **만 원 단위 정수**입니다 (1억 5천 = 15000).

## Git 규칙

1. 작업 전에 항상 Pull
2. 자기 파일만 고치고 작은 단위로 커밋 (예: `feat: analyze_risk 126% 룰 추가`)
3. 커밋 후 바로 Push

## 코드 원칙

- 함수, `if`, `for`, 리스트, 딕셔너리만 사용 (클래스, `lambda`, 리스트 컴프리헨션 금지)
- 한 줄에 한 가지 동작
- 파일 맨 위에 역할과 흐름, 함수 이름 바로 아래에 역할·받는 것·돌려주는 것 주석
- `create_react_agent` 같은 기성품 에이전트 함수 금지
