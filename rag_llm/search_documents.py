# search_documents.py  [정여준] 질문과 비슷한 문서 조각 찾기
# 먼저 save_documents.py를 실행해 조각을 저장해야 찾을 수 있습니다.
from dotenv import load_dotenv                                                 # .env 파일의 값을 읽어 오는 도구
from langchain_chroma import Chroma                                            # 문서 조각을 저장하고 찾는 저장소(Chroma)
from langchain_google_genai import GoogleGenerativeAIEmbeddings                # 글자를 숫자 좌표로 바꾸는 Gemini 임베딩 모델

# .env의 GEMINI_API_KEY를 읽는다. save_documents.py만 따로 실행할 때도 필요하다
load_dotenv()

DB_FOLDER = "chroma_db"                                                        # 조각을 저장하는 폴더 이름
EMBEDDING_MODEL = "gemini-embedding-001"                                       # 글자를 좌표로 바꿀 모델 이름
RESULT_COUNT = 3                                                               # 검색할 때 돌려줄 조각 개수


# 받는 것: 없음 / 돌려주는 것: 조각을 넣고 찾는 저장소(Chroma)
# 왜 필요한가: 저장할 때와 검색할 때 같은 폴더와 같은 좌표 모델을 쓰기 위해
def open_db():
    embeddings = GoogleGenerativeAIEmbeddings(model=EMBEDDING_MODEL)           # 좌표 모델을 준비하고
    return Chroma(persist_directory=DB_FOLDER, embedding_function=embeddings)  # chroma_db 폴더의 저장소를 열어 돌려준다


# 받는 것: 질문 글자 / 돌려주는 것: 문서 조각과 출처가 담긴 글자
# 왜 필요한가: AI가 공식 안내서를 근거로 답하게 하기 위해
# 아래 설명문은 AI에게 도구 설명으로 전달되므로 지우지 않습니다.
def search_docs(query: str) -> str:
    """전세 용어·서류·절차·특약에 대한 질문의 근거를 공식 안내서에서 찾는다. 가장 비슷한 문서 조각 3개와 출처(문서명·쪽수)를 돌려준다.

    Args:
        query: 찾고 싶은 내용 (예: 채권최고액 뜻)
    """
    db = open_db()                                                             # 저장소를 연다
    found = db.similarity_search(query, k=RESULT_COUNT)                        # 질문과 좌표가 가장 가까운 조각 3개를 찾는다
    if len(found) == 0:                                                        # 찾은 조각이 없으면 (저장을 아직 안 했으면)
        return "저장된 안내서가 없어 근거를 찾지 못했습니다."                  # 안내 문장을 돌려준다
    parts = []                                                                 # 출처를 붙인 조각을 모을 리스트
    for document in found:                                                     # 찾은 조각을 하나씩 보면서
        # 파일 이름에서 .pdf를 지워 읽기 쉬운 문서명으로 만든다
        name = document.metadata["source"].replace(".pdf", "")
        page = str(document.metadata["page"])                                  # 저장할 때 함께 넣은 쪽 번호
        parts.append("[" + name + " p." + page + "]\n" + document.page_content)  # [문서명 p.쪽수] 아래에 조각 글자를 붙인다
    return "\n\n".join(parts)                                                  # 조각 3개를 빈 줄로 이어 한 글자로 돌려준다
