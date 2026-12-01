# save_documents.py  [A] PDF를 조각으로 나눠 chroma_db/에 저장하기 (처음 한 번 실행)
# 다시 실행하면 예전 조각을 비우고 새로 저장합니다.
import os

from langchain_text_splitters import RecursiveCharacterTextSplitter
from pypdf import PdfReader

from rag_llm.search_documents import open_db

PDF_FOLDER = "pdf_files"
# 종합안내서 1~2쪽과 글자가 똑같아서 뺀다
SKIP_FILES = ["(국토교통부)안심 전세계약 체크리스트.pdf"]
CHUNK_SIZE = 600
CHUNK_OVERLAP = 100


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
            chunk = {"text": piece, "source": name, "page": page_number}
            chunks.append(chunk)
    return chunks


# 받는 것: 저장소, 조각 목록 / 돌려주는 것: 없음
# 왜 필요한가: 조각의 글자와 출처를 저장소에 함께 넣기 위해
def save_chunks(db, chunks):
    texts = []
    sources = []
    for chunk in chunks:
        texts.append(chunk["text"])
        sources.append({"source": chunk["source"], "page": chunk["page"]})
    db.add_texts(texts, sources)


# 받는 것: 없음 / 돌려주는 것: 없음 (문서별 조각 수를 출력함)
# 왜 필요한가: 모든 PDF를 차례로 자르고 저장하기 위해
def main():
    names = find_pdf_names()
    if len(names) == 0:
        print(PDF_FOLDER + " 폴더에 저장할 PDF가 없습니다.")
        return
    db = open_db()
    # 좌표 모델이 꺼져 있으면 여기서 멈춰서, 예전 조각이 지워지지 않게 한다
    db.embeddings.embed_query("연결 확인")
    db.reset_collection()
    for name in names:
        chunks = split_pdf(name)
        # 글자가 없는 스캔 PDF는 저장할 조각이 없다
        if len(chunks) > 0:
            save_chunks(db, chunks)
        print(name, "→ 조각", len(chunks), "개 저장")


if __name__ == "__main__":
    main()
