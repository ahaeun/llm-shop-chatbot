"""
도구를 스스로 골라 쓰는 상담원: 작은 에이전트 (Ollama, 무료 로컬 모델)

앞 예제(RAG)는 코드가 정한 순서대로만 움직인다.   질문 → 검색 → 답변
에이전트는 다음에 할 일을 모델이 정한다.          질문 → [도구 선택 → 실행 → 결과 확인] 반복 → 답변

모델은 "이 도구를 이 값으로 실행해 줘"라고 요청만 하고, 실제 실행은 이 코드가 한다.

준비:
    Ollama 앱을 켜 둔다
    ollama pull qwen3:8b      # 도구 사용을 지원하는 LLM (gemma3는 지원하지 않음)
    ollama pull bge-m3        # 안내문 검색에 쓰는 임베딩 모델
    source .venv/bin/activate
    uv pip install ollama httpx beautifulsoup4 numpy chromadb     # .venv에는 이미 설치되어 있음

실행:
    python -m rag.crawl_site      # 처음 한 번, 그리고 홈페이지 내용이 바뀌었을 때
    python -m chatbot.agent
"""

import json
import re
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

import ollama

# 앞 예제의 함수를 그대로 사용
from chatbot.typo import find_typos, fix_keyboard
from rag.crawl_site import COLLECTION
from rag.webpages_rag_chroma import open_collection, search_latest

MODEL = "qwen3:8b"
THINK = True   # 답하기 전에 생각하기. False면 훨씬 빠르지만 조건을 놓치거나 지어내는 일이 늘어난다
MAX_STEPS = 6  # 모델을 최대 몇 번까지 부를지. 끝없이 반복하는 것을 막는다
ROOT = Path(__file__).resolve().parent.parent  # 프로젝트 맨 위 폴더
SHOP_DB = ROOT / "data" / "shop.db"


# ── 연습용 상품 DB 만들기 (실제 쇼핑몰이라면 이미 있는 DB) ───────
def create_shop_db() -> None:
    SHOP_DB.parent.mkdir(exist_ok=True)
    with closing(sqlite3.connect(SHOP_DB)) as db, db:
        db.execute("CREATE TABLE IF NOT EXISTS products (code TEXT PRIMARY KEY, name TEXT, price INTEGER, stock INTEGER)")
        db.executemany(
            "INSERT OR IGNORE INTO products VALUES (?, ?, ?, ?)",
            [
                ("A100", "저주파 마사지기", 89000, 12),
                ("B200", "무릎 보호대", 25000, 0),
                ("C300", "가정용 혈압계", 59000, 3),
            ],
        )


def query_db(sql: str, params: tuple = ()) -> list:
    """읽기 전용(mode=ro)으로 연다. 에이전트가 실수해도 데이터를 바꿀 수 없다."""
    with closing(sqlite3.connect(f"{SHOP_DB.as_uri()}?mode=ro", uri=True)) as db:
        db.row_factory = sqlite3.Row
        return [dict(row) for row in db.execute(sql, params)]


# ── 도구들: 함수 이름과 설명(""" """)이 모델에게 그대로 전달된다 ──
#    모델은 이 설명만 보고 언제 무엇을 쓸지 정하므로, 설명이 곧 사용 설명서다
def list_products() -> list:
    """판매 중인 모든 상품의 코드, 이름, 가격(원), 현재 재고 수량을 조회한다. 가격이나 재고를 물으면 사용한다. 교체용 패드와 어댑터는 나오지 않는다."""
    return query_db("SELECT code, name, price, stock FROM products")


def search_guide(question: str) -> list:
    """상품 설명, 사용법, 주의사항, 교체용 패드와 어댑터 가격, 배송, 교환, 환불, 결제, 상담 시간, 회원 혜택 안내문을 검색한다.

    Args:
        question: 찾고 싶은 내용을 담은 한국어 문장
    """
    return [chunk["text"] for _, chunk in search_latest(question, COLLECTION)]


def calculate_total(product_code: str, quantity: int, is_remote_area: bool) -> dict:
    """상품 금액과 배송비를 더한 총 결제 금액을 계산한다. 총액을 물으면 직접 계산하지 말고 이 도구를 사용한다.

    Args:
        product_code: list_products로 확인한 상품 코드. 예: A100
        quantity: 구매 수량
        is_remote_area: 배송지가 제주나 도서 산간이면 true, 아니면 false
    """
    rows = query_db("SELECT name, price FROM products WHERE code = ?", (product_code,))
    if not rows:
        return {"error": f"상품 코드 {product_code}가 없습니다. list_products로 코드를 확인하세요."}
    if quantity < 1:
        return {"error": "수량은 1 이상이어야 합니다."}
    subtotal = rows[0]["price"] * quantity
    shipping = 0 if subtotal >= 50000 else 3000
    extra = 4000 if is_remote_area else 0
    return {"상품": rows[0]["name"], "상품금액": subtotal, "기본배송비": shipping,
            "추가배송비": extra, "총결제금액": subtotal + shipping + extra}


TOOLS = {f.__name__: f for f in (list_products, search_guide, calculate_total)}


def run_tool(name: str, args: dict, tools: dict = TOOLS) -> str:
    """모델이 요청한 도구를 실행한다. 오류도 글로 돌려주면 모델이 보고 고쳐서 다시 시도할 수 있다."""
    if name not in tools:
        return f"오류: {name}이라는 도구는 없습니다."
    try:
        return json.dumps(tools[name](**args), ensure_ascii=False)
    except (TypeError, ValueError, sqlite3.Error) as e:
        return f"오류: {e}"


# ── 모델이 자주 틀리는 것을 코드로 돕기 ─────────────────────
# 처리해 달라는 요청만 찾는다. "주문하면 언제 와요?", "환불하려면 어떻게 해요?"처럼 방법을 묻는 질문은 빼고,
# 안내문을 검색해서 답하게 둔다
PROCESS_REQUEST = re.compile(r"(?:주문|구매|결제|취소|환불|반품|교환)\s*(?:해|할|하고|좀|부탁|처리|신청)")
ASKING_HOW = re.compile(r"어떻게|방법|려면|언제|기간|며칠|가능한가|되나요|돼요\?")
PROCESS_NOTE = ("(참고: 주문, 취소, 환불 같은 처리 요청이다. 채팅으로는 처리할 수 없다고 먼저 말하고, "
                "홈페이지에서 직접 진행하도록 안내한다. 배송지나 상품 코드를 되묻지 않는다. "
                "상품 정보를 덧붙인다면 도구로 확인한 값만 쓴다.)")


def user_message(question: str) -> dict:
    """질문에 참고 메모를 붙인다: 한/영 오타, 상품 이름의 오타, 채팅으로 할 수 없는 처리 요청.
    지시문에 적는 것보다, 해당하는 질문에만 붙이는 편이 모델이 잘 따르고 다른 질문에 영향도 없다."""
    names = [row["name"] for row in query_db("SELECT name FROM products")]
    notes = []
    fixed = fix_keyboard(question, names)  # gufdkqrP djfakdpdy? → 혈압계 얼마에요?
    if fixed:
        notes.append(f'(참고: 한/영 키를 잘못 눌러 영어로 쓴 질문이다. 한글로 바꾸면 "{fixed}"이다.)')
    text = fixed or question  # 아래 확인은 한글로 바꾼 질문으로 한다
    typos = find_typos(text, names)
    notes += [f'(참고: "{word}"는 상품 "{name}"를 잘못 쓴 것이다. 답변에는 정확한 이름을 쓴다.)' for word, name in typos.items()]
    if PROCESS_REQUEST.search(text) and not ASKING_HOW.search(text):
        notes.append(PROCESS_NOTE)
    return {"role": "user", "content": "\n".join([question, *notes])}


# 문장 하나를 통째로 찾는다. 예: "먼저 확인하시고, 주문하시겠어요?"
ORDER_OFFER = re.compile(r"[^.!?\n]*(?:주문|구매|결제)하시겠(?:어요|습니까|나요)[.!?]*")


def remove_order_offer(answer: str) -> str:
    """주문은 받을 수 없으므로, 주문하겠냐고 묻는 문장을 뺀다. 지시문만으로는 모델이 가끔 어긴다."""
    return ORDER_OFFER.sub("", answer).strip() or "주문은 채팅으로 처리할 수 없습니다. 상품 정보는 안내해 드릴 수 있습니다."


# ── 에이전트의 핵심: 모델이 도구를 그만 찾을 때까지 반복 ─────────
SYSTEM = """너는 쇼핑몰 상담원이야. 한국어로 짧고 정중하게 답해.
- 상품, 가격, 재고, 배송, 혜택에 관한 사실은 반드시 도구로 확인하고, 도구 결과에 있는 내용만 말해.
- 모른다고 답하기 전에 반드시 search_guide로 먼저 검색해. 검색해도 답이 없을 때만 "확인할 수 없습니다."라고 답해.
- 주문, 취소, 환불 처리는 할 수 없어. 고객이 요청하면 채팅으로는 처리할 수 없다고 먼저 말하고, "주문하시겠어요?"처럼 해 줄 수 있는 것처럼 묻지 마."""


def run_agent(messages: list, tools: dict = TOOLS) -> str:
    """tools에 넣은 도구만 쓸 수 있다. 따로 정하지 않으면 고객용 도구만 쓴다."""
    for _ in range(MAX_STEPS):
        response = ollama.chat(
            model=MODEL,
            messages=messages,
            tools=list(tools.values()),
            think=THINK,
            options={"temperature": 0, "num_ctx": 8192},
        )
        messages.append(response.message)

        if not response.message.tool_calls:      # 도구 요청이 없으면 최종 답변
            response.message.content = remove_order_offer(response.message.content)
            return response.message.content

        for call in response.message.tool_calls:  # 요청한 도구를 실행하고 결과를 대화에 추가
            name, args = call.function.name, dict(call.function.arguments)
            result = run_tool(name, args, tools)
            print(f"  [도구] {name}({args})\n         → {result[:150]}")
            messages.append({"role": "tool", "tool_name": name, "content": result})

    return "확인할 일이 많아 답변을 마치지 못했습니다. 질문을 나누어 다시 물어봐 주세요."


def check_guide() -> None:
    if open_collection(COLLECTION).count() == 0:
        sys.exit("저장된 안내문이 없습니다. 먼저 python -m rag.crawl_site를 실행하세요.")


def main():
    create_shop_db()
    check_guide()

    messages = [{"role": "system", "content": SYSTEM}]
    print("질문하세요 (종료: q)")
    while True:
        question = input("\n나: ").strip()
        if question.lower() == "q":
            break
        if not question:
            continue
        messages.append(user_message(question))
        print(f"상담원: {run_agent(messages)}")


if __name__ == "__main__":
    try:
        main()
    except ConnectionError:
        sys.exit("Ollama에 연결할 수 없습니다. Ollama 앱이 켜져 있는지 확인하세요.")
    except ollama.ResponseError as e:
        sys.exit(f"Ollama 오류: {e.error}")
