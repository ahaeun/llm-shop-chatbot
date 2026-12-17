"""
관리자 채팅 예제: 로그인한 직원만 주문과 판매 현황을 물어볼 수 있는 챗봇

흐름:  로그인 → 서버가 입장권(세션)을 쿠키로 줌 → 질문할 때마다 입장권 확인 → run_agent(직원용 도구 포함)

고객 챗봇(web_chatbot.py, 8000번)과 서버를 따로 둔다. 고객 쪽 코드는 직원용 도구를 아예 불러오지 않는다.

준비:
    web_chatbot.py와 같음 (Ollama 앱, python -m rag.crawl_site)
    python -m chatbot.admin_chatbot add 아이디     # 직원 계정 만들기. 비밀번호는 실행하면 물어본다 (다시 하면 변경)

실행:
    python -m chatbot.admin_chatbot  →  브라우저에서 http://127.0.0.1:8010 열기  (종료: Ctrl+C)

연습용이라 내 컴퓨터에서만 열린다. 실제로 쓰려면 HTTPS, 2단계 인증, 기록 보관 등이 더 필요하다.
"""

import getpass
import hashlib
import hmac
import json
import secrets
import sys
import threading
import time
from pathlib import Path

import ollama
import uvicorn
from fastapi import Cookie, Depends, FastAPI, HTTPException, Response
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from chatbot.agent import TOOLS, check_guide, create_shop_db, run_agent, user_message
from chatbot.staff_tools import STAFF_TOOLS, create_orders_db
from chatbot.web_chatbot import recent

ROOT = Path(__file__).resolve().parent.parent  # 프로젝트 맨 위 폴더
PAGE = ROOT / "web" / "admin" / "index.html"
USERS_FILE = ROOT / "data" / "admin_users.json"
SESSION_HOURS = 8
MAX_FAILURES = 5       # 비밀번호를 이만큼 연속으로 틀리면
LOCK_SECONDS = 300     # 이 시간 동안 로그인을 막는다

ADMIN_TOOLS = TOOLS | {f.__name__: f for f in STAFF_TOOLS}  # 고객용 도구 + 직원 전용 도구

ADMIN_SYSTEM = """너는 쇼핑몰 직원을 돕는 업무 도우미야. 한국어로 짧고 정확하게 답해.
- 상품, 재고, 주문, 판매 현황은 반드시 도구로 확인하고, 도구 결과에 있는 내용만 말해.
- 배송, 교환, 혜택 같은 안내 내용은 search_guide로 검색해.
- 확인해도 답이 없으면 추측하지 말고 "확인할 수 없습니다."라고 답해.
- 조회만 할 수 있어. 주문 변경, 취소, 환불은 할 수 없다고 안내해.
- 표나 **, # 같은 마크다운 없이 써. 여러 건이면 한 줄에 하나씩 써."""

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)  # 자동으로 생기는 API 설명 페이지는 끈다


# ── 직원 계정: 비밀번호는 저장하지 않고, 되돌릴 수 없게 바꾼 값(해시)만 저장 ──
def hash_password(password: str, salt: bytes) -> str:
    return hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=5).hex()


def load_users() -> dict:
    return json.loads(USERS_FILE.read_text()) if USERS_FILE.exists() else {}


def add_user(username: str) -> None:
    password = getpass.getpass("비밀번호 (8자 이상, 입력해도 화면에 안 보임): ")
    if len(password) < 8:
        sys.exit("비밀번호는 8자 이상이어야 합니다.")
    if password != getpass.getpass("한 번 더: "):
        sys.exit("두 비밀번호가 다릅니다.")
    salt = secrets.token_bytes(16)  # 사람마다 다른 값을 섞어, 같은 비밀번호라도 저장되는 값이 다르게 한다
    users = load_users() | {username: {"salt": salt.hex(), "hash": hash_password(password, salt)}}
    USERS_FILE.parent.mkdir(exist_ok=True)
    USERS_FILE.touch(mode=0o600)    # 나만 읽을 수 있는 파일
    USERS_FILE.write_text(json.dumps(users, ensure_ascii=False, indent=2))
    print(f"{username} 계정을 저장했습니다. 관리자 채팅이 켜져 있다면 다시 켜세요.")


# ── 로그인과 세션 ────────────────────────────────────
class Session:
    def __init__(self, username: str):
        self.username = username
        self.expires = time.time() + SESSION_HOURS * 3600
        self.messages = []
        self.lock = threading.Lock()


users = {}     # 서버를 켤 때 읽어 온 직원 계정
sessions = {}  # {입장권: Session}. 서버를 끄면 모두 로그아웃된다
failures = {}  # {아이디: (연속으로 틀린 횟수, 마지막으로 틀린 시각)}
login_lock = threading.Lock()


def check_password(username: str, password: str) -> bool:
    user = users.get(username)
    # 없는 아이디여도 똑같이 계산해서, 걸린 시간으로 아이디가 있는지 알아낼 수 없게 한다
    salt = bytes.fromhex(user["salt"]) if user else b"0" * 16
    matched = hmac.compare_digest(hash_password(password, salt), user["hash"] if user else "0" * 128)
    if not user:
        return False
    count, last = failures.get(username, (0, 0))
    if time.time() - last > LOCK_SECONDS:
        count = 0
    if count >= MAX_FAILURES:
        return False  # 잠긴 동안에는 맞는 비밀번호도 받지 않는다
    if not matched:
        failures[username] = (count + 1, time.time())
        return False
    failures.pop(username, None)
    return True


def current_session(admin_session: str | None = Cookie(default=None)) -> Session:
    """주소마다 이 함수를 거치게 해서, 로그인하지 않은 요청을 막는다."""
    session = sessions.get(admin_session)
    if session is None or session.expires < time.time():
        sessions.pop(admin_session, None)
        raise HTTPException(401, "로그인이 필요합니다.")
    return session


# ── 브라우저가 부르는 주소 ───────────────────────────────
class Login(BaseModel):
    username: str = Field(max_length=50)
    password: str = Field(max_length=200)


class Question(BaseModel):
    text: str = Field(min_length=1, max_length=300)


@app.get("/")
def page():
    return FileResponse(PAGE)  # 화면에는 비밀 정보가 없다. 데이터는 로그인해야 받을 수 있다


@app.post("/login")
def login(form: Login, response: Response):
    with login_lock:
        ok = check_password(form.username, form.password)
    if not ok:
        raise HTTPException(401, f"아이디나 비밀번호가 맞지 않습니다. {MAX_FAILURES}번 틀리면 {LOCK_SECONDS // 60}분 동안 로그인할 수 없습니다.")
    token = secrets.token_urlsafe(32)
    sessions[token] = Session(form.username)
    # httponly: 화면의 자바스크립트가 입장권을 읽을 수 없다. HTTPS로 공개할 때는 secure=True도 넣는다
    response.set_cookie("admin_session", token, httponly=True, samesite="strict", max_age=SESSION_HOURS * 3600)
    return {"username": form.username}


@app.post("/logout")
def logout(response: Response, admin_session: str | None = Cookie(default=None)):
    sessions.pop(admin_session, None)
    response.delete_cookie("admin_session")
    return {}


@app.get("/me")
def me(session: Session = Depends(current_session)):
    return {"username": session.username}


@app.post("/chat")
def chat(question: Question, session: Session = Depends(current_session)):
    with session.lock:
        history = recent(session.messages + [user_message(question.text)])
        messages = [{"role": "system", "content": ADMIN_SYSTEM}] + history
        print(f"\n[{session.username}] 질문: {question.text}")  # 누가 무엇을 조회했는지 남긴다
        try:
            answer = run_agent(messages, ADMIN_TOOLS)
        except (ConnectionError, ollama.ResponseError) as e:
            print(f"  [오류] {e}")
            raise HTTPException(503, "지금은 답변할 수 없습니다. 잠시 후 다시 시도해 주세요.")
        session.messages = messages[1:]
    return {"answer": answer}


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "add":
        add_user(sys.argv[2])
        sys.exit()
    users.update(load_users())
    if not users:
        sys.exit("직원 계정이 없습니다. 먼저 python -m chatbot.admin_chatbot add 아이디 를 실행하세요.")
    create_shop_db()
    create_orders_db()
    check_guide()
    uvicorn.run(app, host="127.0.0.1", port=8010)
