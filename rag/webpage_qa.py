"""
홈페이지를 읽고 답변하는 예제 (Ollama, 무료 로컬 모델)

흐름: 페이지 가져오기 → 글만 뽑기 → 글과 질문을 모델에 보내기 → 답변
      페이지를 읽는 것은 모델이 아니라 이 코드다.

준비:
    Ollama 앱을 켜 둔다
    source .venv/bin/activate
    uv pip install ollama httpx beautifulsoup4     # .venv에는 이미 설치되어 있음

실행:
    python -m rag.webpage_qa                           # 연습용 sample_page.html
    python -m rag.webpage_qa https://주소/페이지        # 실제 페이지 (운영하거나 허락받은 사이트만)
"""

import sys
from pathlib import Path

import httpx
import ollama
from bs4 import BeautifulSoup

MODEL = "gemma3:4b"
ROOT = Path(__file__).resolve().parent.parent  # 프로젝트 맨 위 폴더
SAMPLE_PAGE = ROOT / "samples" / "sample_page.html"
MAX_CHARS = 10000      # 모델에 보낼 글의 최대 길이
CONTEXT_SIZE = 16384   # 모델이 한 번에 볼 수 있는 토큰 수. 작으면 앞부분이 잘릴 수 있음


# 1. 페이지 가져오기
def load_html(url) -> bytes:
    if url is None:
        return SAMPLE_PAGE.read_bytes()
    response = httpx.get(url, follow_redirects=True, timeout=10)
    response.raise_for_status()  # 404 같은 오류면 여기서 멈춤
    return response.content


# 2. HTML에서 사람이 읽는 글만 뽑기
def extract_text(html: bytes) -> str:
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style", "noscript"]):
        tag.decompose()
    return soup.get_text("\n", strip=True)


# 3. 페이지 글과 질문을 함께 보내기
def ask(page_text: str, question: str) -> str:
    system = f"""너는 쇼핑몰 상담원이야. 아래 [페이지]에 적힌 내용만 근거로 짧고 정중하게 답해.
[페이지]에 답이 없으면 추측하지 말고 "페이지에서 찾을 수 없습니다."라고만 답해.

[페이지]
{page_text}"""
    response = ollama.chat(
        model=MODEL,
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": question},
        ],
        options={"temperature": 0, "num_ctx": CONTEXT_SIZE},
    )
    return response.message.content.strip()


def main():
    url = sys.argv[1] if len(sys.argv) > 1 else None
    try:
        text = extract_text(load_html(url))
    except (httpx.HTTPError, httpx.InvalidURL) as e:
        sys.exit(f"페이지를 읽지 못했습니다: {e}")

    print(f"읽은 페이지: {url or SAMPLE_PAGE.name} ({len(text)}자)")
    if len(text) < 100:
        print("주의: 글이 거의 없습니다. JavaScript로 그리는 페이지일 수 있습니다.")
    if len(text) > MAX_CHARS:
        print(f"주의: 글이 길어 앞의 {MAX_CHARS}자만 사용합니다. 뒷부분은 답하지 못합니다.")
        text = text[:MAX_CHARS]
    print(f"--- 모델에 보낼 글 (앞부분) ---\n{text[:200]}\n---")

    print("질문하세요 (종료: q)")
    while True:
        question = input("\n나: ").strip()
        if question.lower() == "q":
            break
        if not question:
            continue
        try:
            print(f"상담원: {ask(text, question)}")
        except ConnectionError:
            sys.exit("Ollama에 연결할 수 없습니다. Ollama 앱이 켜져 있는지 확인하세요.")
        except ollama.ResponseError as e:
            sys.exit(f"Ollama 오류: {e.error}")


if __name__ == "__main__":
    main()
