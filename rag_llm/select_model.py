# select_model.py  [A] 답변에 쓸 AI 모델 고르기
import os

from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_ollama import ChatOllama

LOCAL_MODEL = "qwen3.5:9b"
# Day 1에 무료 모델명인지 확인
GEMINI_MODEL = "gemini-3-flash-preview"


# 받는 것: 없음 / 돌려주는 것: .env의 LLM 값에 맞는 모델
# 왜 필요한가: 다른 코드를 고치지 않고 모델을 바꾸기 위해
def get_llm():
    if os.getenv("LLM") == "gemini":
        return ChatGoogleGenerativeAI(model=GEMINI_MODEL)
    return ChatOllama(model=LOCAL_MODEL)
