# save_documents.py  [정여준] PDF를 조각으로 나눠 chroma_db/에 저장하기 (처음 한 번 실행)
# 다시 실행하면 예전 조각을 비우고 새로 저장합니다.
import os                                                                      # 폴더 안 파일 목록을 보고 경로를 만드는 도구
import time                                                                    # 묶음 사이에 쉬게(sleep) 하는 도구

from langchain_text_splitters import RecursiveCharacterTextSplitter            # 긴 글을 정해진 길이로 자르는 도구
from pypdf import PdfReader                                                    # PDF에서 쪽마다 글자를 읽는 도구

from rag_llm.search_documents import open_db                                   # 검색할 때와 같은 저장소를 여는 함수

PDF_FOLDER = "pdf_files"                                                       # 공식 PDF가 들어 있는 폴더
# 종합안내서 1~2쪽과 글자가 똑같아서 뺀다
SKIP_FILES = ["(국토교통부)안심 전세계약 체크리스트.pdf"]
CHUNK_SIZE = 600                                                               # 조각 하나의 최대 글자 수
CHUNK_OVERLAP = 100                                                            # 앞 조각과 겹치게 둘 글자 수 (문장이 잘려도 앞뒤 뜻이 이어지게)
# 무료 등급은 1분에 보낼 수 있는 글자 양(토큰 3만 개)에 한도가 있어 40개씩 보내고 60초 쉰다
# (90개씩 보냈더니 법 조문처럼 빽빽한 조각에서 한도를 넘었다)
BATCH_SIZE = 40                                                                # 한 번에 보내는 조각 수
WAIT_SECONDS = 60                                                              # 묶음 사이에 쉬는 시간(초)
# 장 표지("PART 03 계약 체결 후 확인할 사항 50")처럼 글자가 거의 없는 조각은 검색 자리만 차지해서 뺀다
MIN_LENGTH = 60


# 받는 것: 없음 / 돌려주는 것: 저장할 PDF 파일 이름 목록
# 왜 필요한가: PDF가 아닌 파일과 내용이 겹치는 파일을 빼기 위해
def find_pdf_names():
    names = []                                                                 # 저장할 파일 이름을 모을 리스트
    for name in os.listdir(PDF_FOLDER):                                        # pdf_files 폴더의 파일을 하나씩 보면서
        if name.endswith(".pdf") and name not in SKIP_FILES:                   # PDF이고 뺄 파일이 아니면
            names.append(name)                                                 # 목록에 넣는다
    return names                                                               # 파일 이름 목록을 돌려준다


# 받는 것: PDF 파일 이름 / 돌려주는 것: {글자, 문서명, 쪽수}가 담긴 조각 목록
# 왜 필요한가: 긴 문서를 검색하기 좋은 크기로 자르고, 조각마다 출처를 붙이기 위해
def split_pdf(name):
    splitter = RecursiveCharacterTextSplitter(chunk_size=CHUNK_SIZE, chunk_overlap=CHUNK_OVERLAP)  # 600자, 100자 겹침으로 자르는 도구
    path = os.path.join(PDF_FOLDER, name)                                      # "pdf_files/파일이름" 경로를 만든다
    reader = PdfReader(path)                                                   # PDF 파일을 연다
    chunks = []                                                                # 잘린 조각을 모을 리스트
    page_number = 0                                                            # 지금 읽는 쪽 번호
    for page in reader.pages:                                                  # 한 쪽씩 읽으면서
        page_number = page_number + 1                                          # 쪽 번호를 1 올린다 (1쪽부터)
        text = page.extract_text()                                             # 그 쪽의 글자를 꺼낸다
        for piece in splitter.split_text(text):                                # 글자를 600자 조각으로 잘라 하나씩 보면서
            if len(piece.strip()) < MIN_LENGTH:                                # 60자보다 짧은 조각(장 표지 등)은
                continue                                                       # 저장하지 않고 건너뛴다
            chunk = {"text": piece, "source": name, "page": page_number}       # 조각 글자와 출처(문서명·쪽수)를 함께 묶는다
            chunks.append(chunk)                                               # 조각 목록에 넣는다
    return chunks                                                              # 이 PDF의 조각 목록을 돌려준다


# 받는 것: 저장소, 조각 목록 / 돌려주는 것: 없음
# 왜 필요한가: 조각의 글자와 출처를 저장소에 함께 넣기 위해
def save_batch(db, chunks):
    texts = []                                                                 # 조각 글자만 모을 리스트
    sources = []                                                               # 조각 출처만 모을 리스트 (글자와 같은 순서)
    for chunk in chunks:                                                       # 조각을 하나씩 보면서
        texts.append(chunk["text"])                                            # 글자는 글자 리스트에
        sources.append({"source": chunk["source"], "page": chunk["page"]})     # 출처는 출처 리스트에 넣는다
    db.add_texts(texts, sources)                                               # 좌표로 바꿔 저장소에 저장한다 (여기서 Gemini 임베딩을 부름)


# 받는 것: 저장소, 전체 조각 목록 / 돌려주는 것: 없음
# 왜 필요한가: 한 번에 너무 많이 보내 무료 한도(분당)에 걸리지 않게 나눠 보내기 위해
def save_chunks(db, chunks):
    for start in range(0, len(chunks), BATCH_SIZE):                            # 0, 40, 80, ... 번째부터 40개씩
        if start > 0:                                                          # 첫 묶음이 아니면
            print(WAIT_SECONDS, "초 쉬는 중...")                               # 쉰다고 알려 주고
            time.sleep(WAIT_SECONDS)                                           # 60초 쉰다 (분당 한도가 풀리게)
        batch = chunks[start:start + BATCH_SIZE]                               # 이번에 보낼 40개를 잘라
        save_batch(db, batch)                                                  # 저장한다
        print("저장", start + len(batch), "/", len(chunks))                    # 몇 개까지 저장했는지 보여 준다


# 받는 것: 없음 / 돌려주는 것: 없음 (진행 상황을 출력함)
# 왜 필요한가: 모든 PDF를 먼저 자른 뒤, 한꺼번에 나눠 저장하기 위해
def main():
    all_chunks = []                                                            # 모든 PDF의 조각을 모을 리스트
    for name in find_pdf_names():                                              # 저장할 PDF를 하나씩
        chunks = split_pdf(name)                                               # 조각으로 자르고
        print(name, "→ 조각", len(chunks), "개")                               # 몇 개로 잘렸는지 보여 준 뒤
        all_chunks = all_chunks + chunks                                       # 전체 목록에 더한다
    if len(all_chunks) == 0:                                                   # 조각이 하나도 없으면 (PDF가 없으면)
        print(PDF_FOLDER + " 폴더에 저장할 PDF 글자가 없습니다.")             # 안내하고
        return                                                                 # 저장하지 않고 끝낸다
    db = open_db()                                                             # 저장소를 연다
    # 좌표 모델에 연결되지 않으면(키 없음 등) 여기서 멈춰서, 예전 조각이 지워지지 않게 한다
    db.embeddings.embed_query("연결 확인")
    db.reset_collection()                                                      # 연결이 되면 예전 조각을 비우고
    save_chunks(db, all_chunks)                                                # 새 조각을 40개씩 나눠 저장한다


if __name__ == "__main__":                                                     # 이 파일을 직접 실행했을 때만 (python -m rag_llm.save_documents)
    main()                                                                     # 저장을 시작한다
