"""
링크를 따라가며 사이트의 페이지를 모아 Chroma에 저장하는 예제 (크롤링)

흐름:  첫 페이지 → 링크 찾기 → 링크한 페이지 읽기 → 그 안의 링크 찾기 → ... → 조각내기 → 임베딩 → 저장
       webpages_rag_chroma.py는 적어 준 주소만 읽지만, 이 예제는 상세 페이지 주소를 스스로 찾는다.

준비:
    Ollama 앱을 켜 둔다 (임베딩 모델 bge-m3 사용)
    source .venv/bin/activate

실행:
    python -m rag.crawl_site                  # 연습용 web/shop 폴더
    python -m rag.crawl_site https://주소/     # 실제 사이트 (운영하거나 허락받은 사이트만)

여기서 모은 내용으로 agent.py와 web_chatbot.py가 답한다. 켜져 있는 챗봇도 다음 질문부터 새 내용을 쓴다.
매일 자동으로 실행하려면 daily_crawl.py를 본다.
"""

import sys
import threading
import time
from collections import deque
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urldefrag, urljoin, urlsplit
from urllib.robotparser import RobotFileParser

import httpx
import ollama
from bs4 import BeautifulSoup

# 앞 예제의 함수를 그대로 사용
from rag.webpage_qa import extract_text
from rag.webpages_rag_chroma import open_collection, sync

ROOT = Path(__file__).resolve().parent.parent  # 프로젝트 맨 위 폴더
SITE_DIR = ROOT / "web" / "shop"
SAMPLE_PORT = 8001
COLLECTION = "site"    # 모은 내용을 저장할 이름. agent.py도 이 이름으로 찾는다
MAX_PAGES = 50         # 최대 몇 페이지까지 읽을지. 끝없이 도는 것을 막는다
BOT_NAME = "llm-study-crawler"
# 주소에 이 글자가 있으면 읽지 않는다: 개인 화면, 순서만 다른 같은 목록
SKIP = ("/cart", "/login", "/mypage", "/order", "sort=")


def origin(url: str) -> tuple:
    """같은 사이트인지 비교할 때 쓰는 부분. 예: ('https', 'example.com')"""
    parts = urlsplit(url)
    return parts.scheme, parts.netloc


# ── 페이지 하나에서 링크와 본문 뽑기 ──────────────────────
def find_links(soup: BeautifulSoup, page_url: str) -> list:
    """같은 사이트의 링크만 전체 주소로 바꿔 돌려준다."""
    links = []
    for a in soup.find_all("a", href=True):
        url = urldefrag(urljoin(page_url, a["href"])).url  # 상대 주소를 전체 주소로, #위치는 제거
        if origin(url) == origin(page_url) and not any(word in url for word in SKIP):
            links.append(url)
    return links


def main_text(soup: BeautifulSoup) -> str:
    """메뉴와 하단 정보는 모든 페이지에 반복되어 검색을 방해하므로 본문만 뽑는다."""
    if soup.main:
        return extract_text(str(soup.main).encode())
    for tag in soup(["header", "nav", "footer"]):
        tag.decompose()
    return extract_text(str(soup).encode())


# ── 첫 페이지부터 링크를 따라가며 모으기 ────────────────────
def load_robots(client: httpx.Client, start: str) -> RobotFileParser:
    """robots.txt: 사이트가 '로봇은 여기를 읽지 마세요'라고 적어 둔 파일"""
    robots = RobotFileParser()
    response = client.get(urljoin(start, "/robots.txt"))
    if response.status_code >= 500:
        response.raise_for_status()  # 규칙을 확인할 수 없으면 읽지 않는다
    robots.parse(response.text.splitlines() if response.is_success else [])
    return robots


def crawl(start: str, delay: float) -> tuple:
    """({주소: 글}, 끝까지 다 읽었는지)를 돌려준다."""
    pages, complete = {}, True
    waiting, seen = deque([start]), {start}  # 읽을 주소 줄, 이미 줄을 세운 주소

    with httpx.Client(headers={"User-Agent": BOT_NAME}, follow_redirects=True, timeout=10) as client:
        robots = load_robots(client, start)
        while waiting:
            if len(pages) >= MAX_PAGES:
                print(f"최대 {MAX_PAGES}페이지까지만 읽고 멈춥니다. (남은 주소 {len(waiting)}개)")
                return pages, False
            url = waiting.popleft()
            if not robots.can_fetch(BOT_NAME, url):
                print(f"  건너뜀 (robots.txt): {url}")
                continue

            time.sleep(delay)  # 서버에 부담을 주지 않도록 쉬어 가며 읽기
            try:
                response = client.get(url)
                response.raise_for_status()
            except httpx.HTTPError as e:
                status = e.response.status_code if isinstance(e, httpx.HTTPStatusError) else type(e).__name__
                print(f"  건너뜀 ({status}): {url}")
                if status not in (404, 410):  # 404, 410은 없어진 페이지. 나머지는 잠깐의 오류일 수 있다
                    complete = False
                continue

            final = urldefrag(str(response.url)).url  # 다른 주소로 옮겨졌다면 옮겨진 주소
            is_html = "text/html" in response.headers.get("content-type", "")
            if origin(final) != origin(start) or final in pages or not is_html:
                continue
            seen.add(final)

            soup = BeautifulSoup(response.content, "html.parser")
            links = [link for link in dict.fromkeys(find_links(soup, final)) if link not in seen]
            waiting.extend(links)
            seen.update(links)

            pages[final] = text = main_text(soup)
            warning = "  ← 글이 거의 없음 (이미지나 자바스크립트 페이지일 수 있음)" if len(text) < 30 else ""
            print(f"  읽음: {final}  글 {len(text)}자, 새 링크 {len(links)}개{warning}")
    return pages, complete


# ── 모은 페이지를 Chroma에 저장하기 ───────────────────────
def save(start: str, pages: dict, complete: bool) -> None:
    collection = open_collection(COLLECTION)
    sources = set(pages)
    if not complete:
        # 다 읽지 못했으면 못 본 페이지가 있을 수 있으므로, 이 사이트의 예전 내용을 지우지 않는다
        saved = {m["source"] for m in collection.get(include=["metadatas"])["metadatas"]}
        sources |= {url for url in saved if origin(url) == origin(start)}
    sync(collection, pages, sources)


# ── 연습용 사이트를 잠깐 띄우기 ───────────────────────────
class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def main():
    if len(sys.argv) > 1:
        start, delay = sys.argv[1], 1.0
    else:
        handler = partial(QuietHandler, directory=str(SITE_DIR))
        try:
            server = ThreadingHTTPServer(("127.0.0.1", SAMPLE_PORT), handler)
        except OSError as e:
            sys.exit(f"연습용 사이트를 띄우지 못했습니다 (포트 {SAMPLE_PORT}): {e}")
        threading.Thread(target=server.serve_forever, daemon=True).start()
        start, delay = f"http://127.0.0.1:{SAMPLE_PORT}/", 0.0

    print(f"\n[{time.strftime('%Y-%m-%d %H:%M:%S')}] {start} 부터 링크를 따라갑니다.")
    try:
        pages, complete = crawl(start, delay)
    except (httpx.HTTPError, httpx.InvalidURL) as e:
        sys.exit(f"사이트에 접속하지 못했습니다: {e}")
    if not pages:
        sys.exit("읽은 페이지가 없어 저장하지 않았습니다.")
    print(f"페이지 {len(pages)}개를 모았습니다.")
    save(start, pages, complete)


if __name__ == "__main__":
    try:
        main()
    except ConnectionError:
        sys.exit("Ollama에 연결할 수 없습니다. Ollama 앱이 켜져 있는지 확인하세요.")
    except ollama.ResponseError as e:
        sys.exit(f"Ollama 오류: {e.error}")
