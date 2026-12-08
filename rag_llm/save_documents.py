# save_documents.py  [정여준] PDF를 조각으로 나눠 chroma_db/에 저장하기 (처음 한 번 실행)
# 역할: 공식 PDF를 조각으로 잘라 chroma_db/에 저장한다 (검색 준비)
# 흐름: main() → find_pdf_names() → split_pdf() → open_db() 연결 확인 → save_chunks() → save_batch()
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


def find_pdf_names():
    # 역할: pdf_files 폴더에서 저장할 PDF만 고른다 (내용이 겹치는 체크리스트 파일은 뺀다)
    # 받는 것: 없음
    # 돌려주는 것: 저장할 PDF 파일 이름 목록
    names = []
    for name in os.listdir(PDF_FOLDER):
        if name.endswith(".pdf") and name not in SKIP_FILES:
            names.append(name)
    return names


def split_pdf(name):
    # 역할: PDF 한 개를 쪽마다 읽어 600자 조각으로 자르고, 조각마다 문서명·쪽수를 붙인다
    # 받는 것: PDF 파일 이름
    # 돌려주는 것: {글자, 문서명, 쪽수}가 담긴 조각 목록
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


def save_batch(db, chunks):
    # 역할: 조각 묶음의 글자와 출처를 함께 저장소에 넣는다 (이때 Gemini 임베딩을 부른다)
    # 받는 것: 저장소, 조각 목록
    # 돌려주는 것: 없음
    texts = []
    sources = []
    for chunk in chunks:
        texts.append(chunk["text"])
        sources.append({"source": chunk["source"], "page": chunk["page"]})
    db.add_texts(texts, sources)


def save_chunks(db, chunks):
    # 역할: 조각을 40개씩 나눠 저장하고 사이에 60초 쉰다. 무료 한도(분당)에 걸리지 않게 한다
    # 받는 것: 저장소, 전체 조각 목록
    # 돌려주는 것: 없음
    for start in range(0, len(chunks), BATCH_SIZE):
        if start > 0:
            print(WAIT_SECONDS, "초 쉬는 중...")
            time.sleep(WAIT_SECONDS)
        batch = chunks[start:start + BATCH_SIZE]
        save_batch(db, batch)
        print("저장", start + len(batch), "/", len(chunks))


def main():
    # 역할: 모든 PDF를 자른 뒤 연결을 확인하고, 예전 조각을 비우고 새로 저장한다
    # 받는 것: 없음
    # 돌려주는 것: 없음 (진행 상황을 출력함)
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
