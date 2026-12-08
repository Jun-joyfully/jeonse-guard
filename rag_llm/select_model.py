# select_model.py  [정여준] 답변에 쓸 AI 모델 (Gemini)
from langchain_google_genai import ChatGoogleGenerativeAI                     # LangChain에서 Gemini 답변 모델을 쓰게 해 주는 도구

# 무료 등급 하루 500번 (12/6 AI Studio 확인). 발표 15번(약 180번 호출)을 하려고 20번짜리 gemini-3-flash-preview에서 바꿈
GEMINI_MODEL = "gemini-3.5-flash-lite"                                         # 답변에 쓸 모델 이름
# 답을 빨리 받기 위한 설정: 생각 수준은 낮게(기본은 high), 실패하면 2번만 다시 시도, 60초 넘으면 포기
THINKING_LEVEL = "low"                                                         # 생각 수준: 낮을수록 빨리 답한다
MAX_RETRIES = 2                                                                # 오류가 나면 다시 시도하는 횟수
TIMEOUT_SECONDS = 60                                                           # 이 시간(초)이 지나면 기다리지 않고 포기


# 받는 것: 없음 / 돌려주는 것: Gemini 모델 (키는 .env의 GEMINI_API_KEY를 패키지가 읽음)
# 왜 필요한가: 모델을 한 곳에서만 정해, 바꿀 때 이 파일만 고치면 되게 하기 위해
def get_llm():
    return ChatGoogleGenerativeAI(model=GEMINI_MODEL, thinking_level=THINKING_LEVEL,     # 위에서 정한 설정으로 모델을 만들어
                                  max_retries=MAX_RETRIES, timeout=TIMEOUT_SECONDS)      # question_flow.py에 돌려준다
