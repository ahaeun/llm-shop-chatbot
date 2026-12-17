"""
벡터 DB(Chroma)에 저장해 두고 답변하는 예제 (Ollama, 무료 로컬 모델)

webpages_rag.py와 흐름은 같고, 임베딩을 보관하는 곳만 다르다.
    webpages_rag.py         메모리에 보관 → 끄면 사라져서 실행할 때마다 전부 다시 임베딩
    webpages_rag_chroma.py  data/chroma_db 폴더에 저장 → 새로 생기거나 바뀐 조각만 임베딩

준비:
    Ollama 앱을 켜 둔다 (모델은 webpages_rag.py와 같음)
    source .venv/bin/activate
    uv pip install ollama httpx beautifulsoup4 numpy chromadb     # .venv에는 이미 설치되어 있음

실행:
    python -m rag.webpages_rag_chroma                          # 연습용 sample_pages 폴더
    python -m rag.webpages_rag_chroma https://주소1 https://주소2   # 실제 페이지 (운영하거나 허락받은 사이트만)

처음부터 다시 저장하고 싶으면 data/chroma_db 폴더를 지우고 실행한다.
"""

import sys
import threading
import time
from pathlib import Path

import chromadb
import ollama
from chromadb.api.client import SharedSystemClient
from chromadb.config import Settings

# 앞 예제의 함수를 그대로 사용
from rag.webpages_rag import EMBED_MODEL, SAMPLE_DIR, TOP_K, answer, embed, load_pages, split_chunks

ROOT = Path(__file__).resolve().parent.parent  # 프로젝트 맨 위 폴더
DB_DIR = ROOT / "data" / "chroma_db"
UPDATED_FILE = DB_DIR / "updated.txt"  # 내용을 바꿀 때마다 시각을 적는 표시 파일


def updated_at() -> str:
    return UPDATED_FILE.read_text() if UPDATED_FILE.exists() else ""


# ── 저장소 열기: collection은 일반 DB의 테이블과 비슷하다 ──────
def open_collection(name: str):
    client = chromadb.PersistentClient(path=str(DB_DIR), settings=Settings(anonymized_telemetry=False))
    return client.get_or_create_collection(
        # 임베딩 모델이 다르면 벡터를 서로 비교할 수 없으므로, 이름에 모델을 넣어 따로 저장한다
        name=f"{name}-{EMBED_MODEL}",
        embedding_function=None,  # 임베딩은 우리가 bge-m3로 직접 한다
        configuration={"hnsw": {"space": "cosine"}},
    )


# ── 준비. 저장된 것과 비교해서 달라진 조각만 임베딩하기 ─────────
def sync(collection, pages: dict, sources: list) -> None:
    """sources: 이번에 읽으려던 페이지 전체. pages: 그중 실제로 읽은 페이지."""
    chunks = {}
    for source, text in pages.items():
        for i, chunk in enumerate(split_chunks(source, text)):
            chunks[f"{source}#{i}"] = chunk

    saved = collection.get(include=["documents", "metadatas"])
    saved_texts = dict(zip(saved["ids"], saved["documents"]))
    saved_sources = dict(zip(saved["ids"], (m["source"] for m in saved["metadatas"])))

    changed = [id for id, chunk in chunks.items() if saved_texts.get(id) != chunk["text"]]
    # 이번에 읽기에 실패한 페이지는 지우지 않고, 전에 저장한 내용을 계속 쓴다
    failed = set(sources) - set(pages)
    removed = [id for id in saved_texts if id not in chunks and saved_sources[id] not in failed]

    start = time.perf_counter()
    if changed:
        texts = [chunks[id]["text"] for id in changed]
        collection.upsert(  # 없으면 추가, 있으면 덮어쓰기
            ids=changed,
            documents=texts,                                            # 원문: LLM에게 읽힐 때 사용
            embeddings=embed(texts),                                    # 벡터: 찾을 때 사용
            metadatas=[{"source": chunks[id]["source"]} for id in changed],  # 출처
        )
    if removed:
        collection.delete(ids=removed)
    if changed or removed:
        # 켜져 있는 챗봇이 이 파일을 보고 저장소를 다시 연다 (search_latest)
        UPDATED_FILE.write_text(time.strftime("%Y-%m-%d %H:%M:%S"))
    seconds = time.perf_counter() - start

    print(f"새로 임베딩 {len(changed)}개, 저장된 것 사용 {collection.count() - len(changed)}개, "
          f"삭제 {len(removed)}개 ({seconds:.2f}초)")


# ── 켜져 있는 챗봇용: 바뀐 내용이 있으면 다시 열고 검색 ─────────
# Chroma는 검색 목록을 처음 열 때 메모리에 올려 두고 다시 읽지 않는다.
# 그래서 다른 프로그램(크롤링)이 내용을 바꾸면, 켜져 있는 챗봇은 예전 목록으로 검색한다.
_lock = threading.Lock()   # 다시 여는 동안 다른 질문의 검색이 끼어들지 않게 막는다
_loaded_at = updated_at()  # 이 프로그램이 마지막으로 읽은 내용의 시각


def search_latest(question: str, name: str) -> list:
    global _loaded_at
    with _lock:
        if updated_at() != _loaded_at:
            SharedSystemClient.clear_system_cache()  # 메모리에 올려 둔 저장소를 버린다
            _loaded_at = updated_at()
            print(f"안내문이 바뀌어 다시 불러왔습니다 ({_loaded_at})")
        return search(question, open_collection(name))


# ── 질문. 가까운 조각 찾기 (비교 계산을 Chroma가 해 준다) ────────
def search(question: str, collection) -> list:
    result = collection.query(
        query_embeddings=embed([question]),
        n_results=TOP_K,
        include=["documents", "metadatas", "distances"],
    )
    # Chroma는 거리(작을수록 가까움)를 준다. 1에서 빼면 앞 예제와 같은 유사도가 된다
    return [
        (1 - distance, {"source": meta["source"], "text": text})
        for text, meta, distance in zip(
            result["documents"][0], result["metadatas"][0], result["distances"][0]
        )
    ]


def main():
    urls = sys.argv[1:]
    sources = urls or [p.name for p in SAMPLE_DIR.glob("*.html")]
    collection = open_collection("web" if urls else "sample")
    sync(collection, load_pages(urls), sources)
    if collection.count() == 0:
        sys.exit("저장된 내용이 없습니다.")

    print("질문하세요 (종료: q)")
    while True:
        question = input("\n나: ").strip()
        if question.lower() == "q":
            break
        if not question:
            continue
        found = search(question, collection)
        print("  찾은 조각:")
        for score, chunk in found:
            print(f"   {score:.2f}  {chunk['source']}  {chunk['text'][:45]!r}")
        print(f"상담원: {answer(question, found)}")


if __name__ == "__main__":
    try:
        main()
    except ConnectionError:
        sys.exit("Ollama에 연결할 수 없습니다. Ollama 앱이 켜져 있는지 확인하세요.")
    except ollama.ResponseError as e:
        sys.exit(f"Ollama 오류: {e.error}")
