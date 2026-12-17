"""
여러 페이지를 읽고 답변하는 예제: 작은 RAG (Ollama, 무료 로컬 모델)

준비할 때:  페이지들 → 글만 뽑기 → 조각내기 → 임베딩해서 보관
질문할 때:  질문 임베딩 → 가까운 조각 찾기 → 조각의 원문과 질문을 모델에 보내기 → 답변

준비:
    Ollama 앱을 켜 둔다
    ollama pull gemma3:4b     # 답을 만드는 LLM
    ollama pull bge-m3        # 글을 벡터로 바꾸는 임베딩 모델
    source .venv/bin/activate
    uv pip install ollama httpx beautifulsoup4 numpy     # .venv에는 이미 설치되어 있음

실행:
    python -m rag.webpages_rag                          # 연습용 sample_pages 폴더
    python -m rag.webpages_rag https://주소1 https://주소2   # 실제 페이지 (운영하거나 허락받은 사이트만)
"""

import sys
import time
from pathlib import Path

import httpx
import numpy as np
import ollama

from rag.webpage_qa import extract_text, load_html  # 앞 예제의 함수를 그대로 사용

CHAT_MODEL = "gemma3:4b"
EMBED_MODEL = "bge-m3"
ROOT = Path(__file__).resolve().parent.parent  # 프로젝트 맨 위 폴더
SAMPLE_DIR = ROOT / "samples" / "sample_pages"
CHUNK_SIZE = 150   # 조각 하나의 목표 글자 수
TOP_K = 3          # 질문마다 모델에 보낼 조각 수


# ── 준비 1. 페이지들을 읽어 {출처: 글}로 모으기 ──────────────
def load_pages(urls) -> dict:
    if not urls:
        return {p.name: extract_text(p.read_bytes()) for p in sorted(SAMPLE_DIR.glob("*.html"))}
    pages = {}
    for i, url in enumerate(urls):
        if i > 0:
            time.sleep(1)  # 서버에 부담을 주지 않도록 쉬어 가며 읽기
        try:
            pages[url] = extract_text(load_html(url))
        except (httpx.HTTPError, httpx.InvalidURL) as e:
            print(f"건너뜀: {url} ({e})")
    return pages


# ── 준비 2. 글을 조각내기 (chunking) ─────────────────────
def split_chunks(source: str, text: str) -> list:
    """줄 단위로 모아 CHUNK_SIZE쯤에서 자른다. 무슨 페이지인지 알 수 있게 제목을 붙인다."""
    title, *lines = text.split("\n")
    groups, current = [], []
    for line in lines:
        if current and len("\n".join(current + [line])) > CHUNK_SIZE:
            groups.append(current)
            current = []
        current.append(line)
    if current:
        groups.append(current)
    return [{"source": source, "text": f"[{title}]\n" + "\n".join(g)} for g in groups]


# ── 임베딩: 글 여러 개 → 벡터 여러 개 ────────────────────
def embed(texts: list) -> np.ndarray:
    vectors = np.array(ollama.embed(model=EMBED_MODEL, input=texts).embeddings)
    # 길이를 1로 맞추면, 두 벡터를 곱해 더한 값이 곧 코사인 유사도가 된다
    return vectors / np.linalg.norm(vectors, axis=1, keepdims=True)


# ── 질문 1. 가까운 조각 찾기 ─────────────────────────────
def search(question: str, chunks: list, vectors: np.ndarray) -> list:
    scores = vectors @ embed([question])[0]
    best = np.argsort(scores)[::-1][:TOP_K]
    return [(float(scores[i]), chunks[i]) for i in best]


# ── 질문 2. 찾은 조각의 원문과 질문을 모델에 보내기 ──────────
SYSTEM = "너는 쇼핑몰 상담원이야. 자료만 근거로 고객 질문에 짧고 정중하게 답해."

PROMPT = """[자료]
{context}

[질문]
{question}

[답하는 방법]
- 답이 [자료]에 있으면 그 내용으로 한두 문장으로 답해.
- 질문한 내용이 [자료]에 나오지 않으면 된다거나 안 된다고 추측하지 말고 "자료에서 찾을 수 없습니다."라고만 답해."""

# 작은 모델은 지시만으로는 잘 안 따라서, 답하는 모습을 예시로 보여 준다 (few-shot)
EXAMPLE_CONTEXT = "[장우산 D400]\n가격은 12,000원입니다.\n길이는 90cm입니다. 어린이는 혼자 사용하지 마세요."
EXAMPLES = [
    ("7살 아이가 써도 돼요?", "어린이는 혼자 사용하지 않도록 안내하고 있습니다."),
    ("휴대폰 결제 되나요?", "자료에서 찾을 수 없습니다."),
    ("길이가 1m보다 짧아요?", "네, 길이가 90cm라 1m보다 짧습니다."),
    ("몇 개 남았어요?", "자료에서 찾을 수 없습니다."),
]


def answer(question: str, found: list) -> str:
    messages = [{"role": "system", "content": SYSTEM}]
    for q, a in EXAMPLES:
        messages.append({"role": "user", "content": PROMPT.format(context=EXAMPLE_CONTEXT, question=q)})
        messages.append({"role": "assistant", "content": a})

    context = "\n\n".join(chunk["text"] for _, chunk in found)
    messages.append({"role": "user", "content": PROMPT.format(context=context, question=question)})

    response = ollama.chat(
        model=CHAT_MODEL, messages=messages, options={"temperature": 0, "num_ctx": 8192}
    )
    return response.message.content.strip()


def main():
    pages = load_pages(sys.argv[1:])
    chunks = [c for source, text in pages.items() for c in split_chunks(source, text)]
    if not chunks:
        sys.exit("읽은 내용이 없습니다.")
    vectors = embed([c["text"] for c in chunks])
    print(f"페이지 {len(pages)}개 → 조각 {len(chunks)}개 → 벡터 {vectors.shape[0]}개 (숫자 {vectors.shape[1]}개씩)")

    print("질문하세요 (종료: q)")
    while True:
        question = input("\n나: ").strip()
        if question.lower() == "q":
            break
        if not question:
            continue
        found = search(question, chunks, vectors)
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
