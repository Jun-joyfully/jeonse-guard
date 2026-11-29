# 전세가드 (jeonse-guard)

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
