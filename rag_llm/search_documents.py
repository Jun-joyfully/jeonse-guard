# search_documents.py  [정여준] 질문과 비슷한 문서 조각 찾기
# 역할: 질문과 비슷한 공식 안내서 조각을 출처와 함께 찾는다 (도구 search_docs)
# 흐름: 질문 → open_db() → 비슷한 조각 3개 검색 → [문서명 p.쪽수] + 조각 글자
# 먼저 save_documents.py를 실행해 조각을 저장해야 찾을 수 있습니다.
from dotenv import load_dotenv
from langchain_chroma import Chroma
from langchain_google_genai import GoogleGenerativeAIEmbeddings

# .env의 GEMINI_API_KEY를 읽는다. save_documents.py만 따로 실행할 때도 필요하다
load_dotenv()

DB_FOLDER = "chroma_db"
EMBEDDING_MODEL = "gemini-embedding-001"
RESULT_COUNT = 3


def open_db():
    # 역할: chroma_db 저장소를 연다. 저장할 때와 검색할 때 같은 폴더·같은 임베딩 모델을 쓰게 한다
    # 받는 것: 없음
    # 돌려주는 것: 조각을 넣고 찾는 저장소(Chroma)
    embeddings = GoogleGenerativeAIEmbeddings(model=EMBEDDING_MODEL)
    return Chroma(persist_directory=DB_FOLDER, embedding_function=embeddings)


# 아래 설명문은 AI에게 도구 설명으로 전달되므로 지우지 않습니다.
def search_docs(query: str) -> str:
    # 역할: 질문과 가장 비슷한 공식 안내서 조각 3개를 찾아 [문서명 p.쪽수] 출처를 붙인다 (도구 1)
    # 받는 것: 질문 글자
    # 돌려주는 것: 문서 조각과 출처가 담긴 글자
    """전세 용어·서류·절차·특약에 대한 질문의 근거를 공식 안내서에서 찾는다. 가장 비슷한 문서 조각 3개와 출처(문서명·쪽수)를 돌려준다.

    Args:
        query: 찾고 싶은 내용 (예: 채권최고액 뜻)
    """
    db = open_db()
    found = db.similarity_search(query, k=RESULT_COUNT)
    if len(found) == 0:
        return "저장된 안내서가 없어 근거를 찾지 못했습니다."
    parts = []
    for document in found:
        # 파일 이름에서 .pdf를 지워 읽기 쉬운 문서명으로 만든다
        name = document.metadata["source"].replace(".pdf", "")
        page = str(document.metadata["page"])
        parts.append("[" + name + " p." + page + "]\n" + document.page_content)
    return "\n\n".join(parts)
