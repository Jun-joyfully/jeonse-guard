# 전세가드 (jeonse-guard)

<<<<<<< HEAD
첫 전세를 구하는 사회초년생이 금액만 입력하면, 계산 도구가 위험도(안전/주의/위험)를 판정하고
공식 안내서를 근거로 쉬운 설명·체크리스트·특약 문구를 알려 주는 AI 에이전트입니다.

## 사용한 수업 기술
1. **RAG** - 공식 PDF를 조각 내어 Chroma에 저장하고, 질문과 비슷한 조각 3개를 찾아 근거로 사용
2. **도구 호출** - LLM이 계산 도구(analyze_risk, check_small_tenant)와 문서 검색(search_docs)을 골라 호출
3. (가점) **LangGraph** - 질문 분류 → 되묻기/도구 실행/문서 답변으로 갈라지는 흐름

## 실행 방법
```
python -m venv .venv
.venv\Scripts\activate          # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env            # LLM=ollama (기본) 또는 gemini
ollama pull qwen3.5:9b
ollama pull bge-m3
python ingest.py                # 처음 한 번만: data/의 PDF를 chroma_db/에 저장
python app.py                   # 브라우저에서 http://localhost:7860
```

## 파일 구성
| 파일 | 하는 일 | 담당 |
|---|---|---|
| ingest.py | PDF → 조각 → 임베딩 → 저장 | A |
| rag.py | search_docs(query): 가장 비슷한 조각 3개 + 출처 | A |
| llm.py | get_llm(): .env의 LLM 값에 따라 Qwen3.5 또는 Gemini | A |
| tools.py | 계산 도구 2개 + 위험 판정 규칙 | B |
| graph.py | LangGraph 흐름, chat(message, history) | B |
| texts.py | 프롬프트·면책 문구·결과 문장 만들기 (graph.py가 사용) | B |
| app.py | Gradio 화면 | B |

※ 법률 자문이 아닌 공식 자료 기반 정보 안내입니다. 개인정보(이름·주민번호·상세 주소)는 입력받지 않고, 대화는 파일에 저장하지 않습니다.
=======
첫 전세를 구하는 사회초년생이 금액을 입력하면, 계산 도구로 위험도를 따지고
공식 안내서를 근거로 설명·체크리스트·특약 문구를 주는 AI 에이전트입니다.

> 변호사 자문이 아닌 공식 자료 기반 정보 안내입니다.

현재 상태: `tools.py`, `graph.py`, `app.py`는 올라와 있고, `ingest.py`, `rag.py`, `llm.py`는 **작성 예정**입니다.
`graph.py`가 쓰는 `texts.py`가 아직 없어 전체 실행은 되지 않습니다.

## 사용 기술

- RAG: bge-m3 + Chroma로 공식 안내서 검색
- 도구 호출: 위험도 계산, 최우선변제 확인, 문서 검색
- LangGraph: 질문 분류, 되묻기, 판정별 답변 분기
- LLM: GPU 서버의 Ollama `qwen3.5:9b` (기본), Gemini (선택)

## 처음 한 번 준비하기

Windows PowerShell과 Python 3.14에서 확인했습니다.

1. VS Code에서 `Ctrl+Shift+P` → **Git: Clone** → 저장소 주소 붙여넣기
2. VS Code 확장 탭에서 **Python** 설치
3. 가상환경 만들기: `py -m venv .venv` (Linux: `python3 -m venv .venv`)
4. 가상환경 켜기: `.venv\Scripts\Activate.ps1` (Linux: `source .venv/bin/activate`)
5. 패키지 설치: `pip install -r requirements.txt`
6. 설정 파일 만들기: `Copy-Item .env.example .env` (Linux: `cp .env.example .env`)

Gemini 키는 `.env`에만 적습니다. **`.env`는 절대 커밋하지 않습니다.**

## GPU 서버 준비

서버 접속 방식은 아직 정해지지 않았습니다. 접속한 뒤 서버 터미널에서 실행합니다.

```bash
ollama pull qwen3.5:9b
ollama pull bge-m3
```

## 실행 방법 (작성 예정)

1. `data/`에 아래 PDF를 넣고 `python ingest.py`
2. `python app.py`

- 국토부 전세사기 피해예방 종합안내서 + 안심 전세계약 체크리스트
- 서울시 「전세사기 예방 A to Z」
- 주택임대차 표준계약서
- 주택임대차보호법 + 시행령

## 파일과 담당

| 파일 | 담당 | 역할 |
|---|---|---|
| `ingest.py` | A | PDF → 조각 → 임베딩 → 저장 |
| `rag.py` | A | 가장 비슷한 조각 3개와 출처 찾기 |
| `llm.py` | A | Qwen3.5 또는 Gemini 고르기 |
| `tools.py` | B | 계산 도구 2개와 위험 판정 규칙 |
| `graph.py` | B | LangGraph 흐름 |
| `texts.py` | B | 프롬프트와 안내 문구 (아직 올라오지 않음) |
| `app.py` | B (변경될 수 있음) | Gradio 채팅 화면 |
| `tests.md`, `ai_log.md` | 공동 | 실제 테스트 결과, AI 활용 장면 |

`chroma_db/`는 `ingest.py`가 만들며 GitHub에 올리지 않습니다.

## 파일 사이 약속

이 모양을 바꿀 때는 먼저 팀원에게 알립니다.

| 만드는 사람 | 함수 | 쓰는 곳 |
|---|---|---|
| A | `get_llm()` → 모델 | `graph.py` |
| A | `search_docs(query: str) -> str` (LLM이 읽을 설명문 포함) | `tools.py`, `graph.py` |
| B | `chat(message, history) -> (답변, 호출한_도구_목록)` | `app.py` |

금액은 모두 **만 원 단위 정수**입니다 (1억 5천 = 15000).

## Git 규칙

1. 작업 전에 항상 Pull
2. 자기 파일만 고치고 작은 단위로 커밋 (예: `feat: analyze_risk 126% 룰 추가`)
3. 커밋 후 바로 Push

## 코드 원칙

설명하지 못하는 코드는 커밋하지 않습니다.

- 함수, `if`, `for`, 리스트, 딕셔너리만 사용 (클래스, `lambda`, 리스트 컴프리헨션 금지)
- 한 줄에 한 가지 동작
- 함수마다 한국어 주석 2줄: 무엇을 받아 돌려주는지, 왜 필요한지
- 파일 100줄, 함수 30줄 안팎
- `create_react_agent` 같은 기성품 에이전트 함수 금지
>>>>>>> 4fc52f40cf884aaddf6d9dd63ce5b994ea0d2d25
