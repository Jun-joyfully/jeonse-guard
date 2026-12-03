# select_model.py  [A] 답변에 쓸 AI 모델 (Gemini)
from langchain_google_genai import ChatGoogleGenerativeAI

# 무료 등급에서 쓸 수 있는지 AI Studio에서 확인한 모델
GEMINI_MODEL = "gemini-3-flash-preview"


# 받는 것: 없음 / 돌려주는 것: Gemini 모델 (키는 .env의 GEMINI_API_KEY를 패키지가 읽음)
# 왜 필요한가: 모델을 한 곳에서만 정해, 바꿀 때 이 파일만 고치면 되게 하기 위해
def get_llm():
    return ChatGoogleGenerativeAI(model=GEMINI_MODEL)
