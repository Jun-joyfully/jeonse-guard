<<<<<<< HEAD
# llm.py  [A] .env의 LLM 값에 따라 로컬 Qwen3.5(기본) 또는 Gemini를 돌려준다. (기획서 5장 코드 그대로)
import os                                                  # 환경변수(.env 값)를 읽는다
from langchain_ollama import ChatOllama                    # 로컬 Ollama 모델용
from langchain_google_genai import ChatGoogleGenerativeAI  # Gemini용


def get_llm():                                                         # 받는 값 없음. .env의 LLM 값을 보고 모델 객체를 돌려줌 (나머지 코드는 어떤 모델인지 몰라도 된다)
    if os.getenv("LLM") == "gemini":
        return ChatGoogleGenerativeAI(model="gemini-3-flash-preview")  # Day 1에 무료 모델명 확인
    return ChatOllama(model="qwen3.5:9b")                              # 기본값: GPU 서버의 로컬 Qwen3.5
=======
# 담당: A
# 역할: get_llm() - .env의 LLM 값에 따라 Qwen3.5 또는 Gemini 고르기
>>>>>>> 4fc52f40cf884aaddf6d9dd63ce5b994ea0d2d25
