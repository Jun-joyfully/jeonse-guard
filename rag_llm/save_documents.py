# save_documents.py  [A] PDF를 조각으로 나눠 chroma_db/에 저장하기 (처음 한 번 실행)
# 다시 실행하면 예전 조각을 비우고 새로 저장합니다.
import os
import time

from langchain_text_splitters import RecursiveCharacterTextSplitter
from pypdf import PdfReader

from rag_llm.search_documents import open_db

PDF_FOLDER = "pdf_files"
# 종합안내서 1~2쪽과 글자가 똑같아서 뺀다
SKIP_FILES = ["(국토교통부)안심 전세계약 체크리스트.pdf"]
CHUNK_SIZE = 600
CHUNK_OVERLAP = 100
# 무료 등급은 1분에 보낼 수 있는 글자 양(토큰 3만 개)에 한도가 있어 40개씩 보내고 60초 쉰다
# (90개씩 보냈더니 법 조문처럼 빽빽한 조각에서 한도를 넘었다)
BATCH_SIZE = 40
WAIT_SECONDS = 60
# 장 표지("PART 03 계약 체결 후 확인할 사항 50")처럼 글자가 거의 없는 조각은 검색 자리만 차지해서 뺀다
MIN_LENGTH = 60


# 받는 것: 없음 / 돌려주는 것: 저장할 PDF 파일 이름 목록
# 왜 필요한가: PDF가 아닌 파일과 내용이 겹치는 파일을 빼기 위해
def find_pdf_names():
    names = []
    for name in os.listdir(PDF_FOLDER):
        if name.endswith(".pdf") and name not in SKIP_FILES:
            names.append(name)
    return names


# 받는 것: PDF 파일 이름 / 돌려주는 것: {글자, 문서명, 쪽수}가 담긴 조각 목록
# 왜 필요한가: 긴 문서를 검색하기 좋은 크기로 자르고, 조각마다 출처를 붙이기 위해
def split_pdf(name):
    splitter = RecursiveCharacterTextSplitter(chunk_size=CHUNK_SIZE, chunk_overlap=CHUNK_OVERLAP)
    path = os.path.join(PDF_FOLDER, name)
    reader = PdfReader(path)
    chunks = []
    page_number = 0
    for page in reader.pages:
        page_number = page_number + 1
        text = page.extract_text()
        for piece in splitter.split_text(text):
            if len(piece.strip()) < MIN_LENGTH:
                continue
            chunk = {"text": piece, "source": name, "page": page_number}
            chunks.append(chunk)
    return chunks


# 받는 것: 저장소, 조각 목록 / 돌려주는 것: 없음
# 왜 필요한가: 조각의 글자와 출처를 저장소에 함께 넣기 위해
def save_batch(db, chunks):
    texts = []
    sources = []
    for chunk in chunks:
        texts.append(chunk["text"])
        sources.append({"source": chunk["source"], "page": chunk["page"]})
    db.add_texts(texts, sources)


# 받는 것: 저장소, 전체 조각 목록 / 돌려주는 것: 없음
# 왜 필요한가: 한 번에 너무 많이 보내 무료 한도(분당)에 걸리지 않게 나눠 보내기 위해
def save_chunks(db, chunks):
    for start in range(0, len(chunks), BATCH_SIZE):
        if start > 0:
            print(WAIT_SECONDS, "초 쉬는 중...")
            time.sleep(WAIT_SECONDS)
        batch = chunks[start:start + BATCH_SIZE]
        save_batch(db, batch)
        print("저장", start + len(batch), "/", len(chunks))


# 받는 것: 없음 / 돌려주는 것: 없음 (진행 상황을 출력함)
# 왜 필요한가: 모든 PDF를 먼저 자른 뒤, 한꺼번에 나눠 저장하기 위해
def main():
    all_chunks = []
    for name in find_pdf_names():
        chunks = split_pdf(name)
        print(name, "→ 조각", len(chunks), "개")
        all_chunks = all_chunks + chunks
    if len(all_chunks) == 0:
        print(PDF_FOLDER + " 폴더에 저장할 PDF 글자가 없습니다.")
        return
    db = open_db()
    # 좌표 모델에 연결되지 않으면(키 없음 등) 여기서 멈춰서, 예전 조각이 지워지지 않게 한다
    db.embeddings.embed_query("연결 확인")
    db.reset_collection()
    save_chunks(db, all_chunks)


if __name__ == "__main__":
    main()
