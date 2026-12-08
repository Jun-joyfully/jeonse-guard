# select_model.py  [정여준] 답변에 쓸 AI 모델 (Gemini)
# 역할: 답변에 쓸 Gemini 모델을 정하는 곳. 모델을 바꿀 때 이 파일만 고친다
# 흐름: question_flow.py → get_llm() → Gemini 모델
from langchain_google_genai import ChatGoogleGenerativeAI

# 무료 등급 하루 500번 (12/6 AI Studio 확인). 발표 15번(약 180번 호출)을 하려고 20번짜리 gemini-3-flash-preview에서 바꿈
GEMINI_MODEL = "gemini-3.5-flash-lite"
# 답을 빨리 받기 위한 설정: 생각 수준은 낮게(기본은 high), 실패하면 2번만 다시 시도, 60초 넘으면 포기
THINKING_LEVEL = "low"
MAX_RETRIES = 2
TIMEOUT_SECONDS = 60


def get_llm():
    # 역할: 답변에 쓸 Gemini 모델을 만든다. 모델 설정을 이 함수 한 곳에서만 정해 바꾸기 쉽게 한다
    # 받는 것: 없음
    # 돌려주는 것: Gemini 모델 (키는 .env의 GEMINI_API_KEY를 패키지가 읽음)
    return ChatGoogleGenerativeAI(model=GEMINI_MODEL, thinking_level=THINKING_LEVEL,
                                  max_retries=MAX_RETRIES, timeout=TIMEOUT_SECONDS)
