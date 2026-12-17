"""
홈페이지 챗봇 예제: agent.py의 상담원을 웹 브라우저에서 쓰기

흐름:  브라우저(web/shop/chat.js) → 이 서버의 /chat → run_agent → 도구 → 답변을 브라우저로
       상담원의 판단과 도구는 agent.py 그대로이고, 이 파일은 질문과 답변을 전달하는 일만 한다.

준비:
    agent.py와 같음 (Ollama 앱, qwen3:8b, bge-m3)
    source .venv/bin/activate
    uv pip install fastapi uvicorn     # .venv에는 이미 설치되어 있음

실행:
    python -m rag.crawl_site   →  처음 한 번, 그리고 홈페이지 내용이 바뀌었을 때
    python -m chatbot.web_chatbot  →  브라우저에서 http://127.0.0.1:8000 열기  (종료: Ctrl+C)

연습용이라 내 컴퓨터에서만 열린다. 실제로 공개하려면 HTTPS, 사용량 제한 등이 더 필요하다.
"""

import secrets
import threading

import ollama
import uvicorn
from fastapi import Cookie, FastAPI, HTTPException, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from chatbot.agent import SYSTEM, check_guide, create_shop_db, run_agent, user_message
from rag.crawl_site import SITE_DIR

MAX_TURNS = 5       # 모델에 다시 보낼 최근 질문 수. 대화가 길어져 한도를 넘는 것을 막는다
MAX_VISITORS = 100  # 대화를 기억할 방문자 수. 넘으면 가장 오래된 방문자부터 잊는다

WEB_SYSTEM = SYSTEM + "\n- 채팅창에 그대로 보이므로 **나 # 같은 마크다운 기호 없이 일반 글로 써."

app = FastAPI()


# ── 방문자마다 대화를 따로 기억하기 ──────────────────────
class Visitor:
    def __init__(self):
        self.messages = []             # 이 방문자의 대화 (서버를 끄면 사라진다)
        self.lock = threading.Lock()   # 같은 방문자의 질문은 한 번에 하나씩 처리


visitors = {}  # {방문자 번호: Visitor}
visitors_lock = threading.Lock()


def get_visitor(visitor_id, response: Response) -> Visitor:
    """쿠키의 방문자 번호로 대화를 찾는다. 처음 온 사람에게는 추측할 수 없는 번호를 새로 준다."""
    with visitors_lock:
        if visitor_id not in visitors:
            visitor_id = secrets.token_urlsafe(32)
            visitors[visitor_id] = Visitor()
            if len(visitors) > MAX_VISITORS:
                del visitors[next(iter(visitors))]
            response.set_cookie("visitor_id", visitor_id, httponly=True, samesite="strict")
        return visitors[visitor_id]


def recent(messages: list) -> list:
    """최근 MAX_TURNS개의 질문과, 거기에 딸린 도구 결과와 답변만 남긴다."""
    starts = [i for i, m in enumerate(messages) if m["role"] == "user"]
    return messages[starts[-MAX_TURNS]:] if len(starts) > MAX_TURNS else messages


# ── 브라우저가 부르는 주소 ───────────────────────────────
class Question(BaseModel):
    # 브라우저에서는 질문만 받는다. 지시문이나 이전 대화를 받으면 방문자가 꾸며 보낼 수 있다
    text: str = Field(min_length=1, max_length=300)


@app.post("/chat")
def chat(question: Question, response: Response, visitor_id: str | None = Cookie(default=None)):
    visitor = get_visitor(visitor_id, response)
    with visitor.lock:
        history = recent(visitor.messages + [user_message(question.text)])
        messages = [{"role": "system", "content": WEB_SYSTEM}] + history
        print(f"\n질문: {question.text}")
        try:
            answer = run_agent(messages)
        except (ConnectionError, ollama.ResponseError) as e:
            print(f"  [오류] {e}")  # 자세한 오류는 서버에만 남기고, 방문자에게는 안내만 한다
            raise HTTPException(503, "지금은 답변할 수 없습니다. 잠시 후 다시 시도해 주세요.")
        visitor.messages = messages[1:]  # 성공했을 때만 저장 (지시문은 빼고)
    return {"answer": answer}


# 나머지 주소는 web/shop 폴더의 파일을 그대로 보여 준다 (/chat보다 뒤에 있어야 한다)
app.mount("/", StaticFiles(directory=SITE_DIR, html=True))


if __name__ == "__main__":
    create_shop_db()
    check_guide()
    uvicorn.run(app, host="127.0.0.1", port=8000)  # 127.0.0.1: 내 컴퓨터에서만 접속 가능
