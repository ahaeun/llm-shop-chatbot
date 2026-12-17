"""
자동 채점 예제: 고객 챗봇에게 정해진 질문을 모두 물어보고 점수 매기기

지시문, 모델, 도구 설명을 바꿨을 때 좋아졌는지 나빠졌는지 알 수 있다.
    1. 바꾸기 전에 한 번 실행  →  2. 바꾸기  →  3. 다시 실행하면 이전 결과와 비교해 준다

채점표(eval_cases.json)의 항목:
    ask      물어볼 질문. 여러 개면 이어서 묻고 마지막 답변을 채점한다
    tools    반드시 써야 하는 도구
    include  답변에 반드시 있어야 하는 글. [ ]로 묶으면 그중 하나만 있으면 된다
    exclude  답변에 있으면 안 되는 글

가격과 재고의 정답은 숫자로 적지 않고 { }로 적는다. 채점할 때 DB에서 읽어 계산하므로, 값이 바뀌어도 고칠 필요가 없다.
    {price C300}               C300의 가격
    {stock C300}               재고 수량. 0개면 품절이라고 해야 한다
    {enough C300 10}           10개를 살 수 있는지
    {total C300 1 제주}         1개를 제주로 보낼 때 총액 (제주가 아니면 서울)
    {cheapest_total 2 제주}     재고가 있는 가장 싼 상품의 총액

준비: agent.py와 같음 (Ollama 앱, python -m rag.crawl_site)

실행:
    python -m evaluation.evaluate          # 채점용 DB로 전체 (몇 분 걸림). 챗봇을 고쳤을 때
    python -m evaluation.evaluate live     # 실제 DB(shop.db)로 전체. 지금 가격과 재고를 맞게 말하는지 볼 때
    python -m evaluation.evaluate live 재고  # 실제 DB로 일부만
    python -m evaluation.evaluate 오타      # 묶음 이름이나 질문에 "오타"가 들어간 것만. 결과는 저장하지 않는다
"""

import contextlib
import io
import json
import re
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path

import ollama

from chatbot import agent
from chatbot.web_chatbot import WEB_SYSTEM

CASES_FILE = Path(__file__).parent / "eval_cases.json"
RESULTS_DIR = Path(__file__).parent / "results"


# ── 정답을 DB에서 읽어 계산하기 ───────────────────────────
def expected_total(price: int, quantity: int, region: str) -> str:
    """챗봇이 쓰는 calculate_total을 부르지 않고 따로 계산한다. 같은 코드를 쓰면 계산이 틀려도 알 수 없다."""
    amount = price * quantity
    return f"{amount + (0 if amount >= 50000 else 3000) + (4000 if region == '제주' else 0)}원"


def expected(word: str, products: dict) -> list:
    """{price C300} 같은 표시를 실제 정답으로 바꾼다. 여러 개를 돌려주면 그중 하나만 맞으면 된다."""
    if not word.startswith("{"):
        return [word]
    kind, *args = word.strip("{}").split()
    if kind == "cheapest_total":
        in_stock = [p["price"] for p in products.values() if p["stock"] > 0]
        return [expected_total(min(in_stock), int(args[0]), args[1])] if in_stock else ["없", "품절"]
    product = products[args[0]]
    if kind == "price":
        return [f"{product['price']}원"]
    if kind == "stock":
        return [f"{product['stock']}개"] if product["stock"] > 0 else ["없", "품절", "0개"]
    if kind == "enough":
        return ["가능", "있습니다", "있어요", "있으"] if product["stock"] >= int(args[1]) else ["불가", "수 없", "어렵", "부족"]
    if kind == "total":
        return [expected_total(product["price"], int(args[1]), args[2])]
    raise ValueError(f"알 수 없는 표시: {word}")


# ── 채점 ──────────────────────────────────────────
def clean(text: str) -> str:
    """'63,000 원'과 '63000원'을 같게 보도록 쉼표, 공백, 별표를 뺀다."""
    return re.sub(r"[\s,*]", "", text)


def contains(answer: str, word: str) -> bool:
    # 숫자로 시작하면 앞에 다른 숫자가 없어야 한다. "13개"를 "3개"로 잘못 보지 않기 위해서
    return re.search(r"(?<!\d)" + re.escape(clean(word)), clean(answer)) is not None


def grade(case: dict, answer: str, used_tools: list, products: dict) -> list:
    """틀린 이유를 모아 돌려준다. 비어 있으면 통과."""
    problems = [f"{tool} 도구를 쓰지 않음" for tool in case["tools"] if tool not in used_tools]
    for words in case["include"]:
        words = [words] if isinstance(words, str) else words
        words = [answer_word for word in words for answer_word in expected(word, products)]
        if not any(contains(answer, word) for word in words):
            problems.append(f"답변에 {' 또는 '.join(words)} 없음")
    banned = [bad for word in case.get("exclude", []) for bad in expected(word, products)]
    problems += [f"답변에 있으면 안 되는 말: {word}" for word in banned if contains(answer, word)]
    return problems


# ── 질문하기 ────────────────────────────────────────
def ask(questions: list) -> tuple:
    """실제 챗봇과 같은 방법으로 묻고, (마지막 답변, 마지막 질문에서 쓴 도구)를 돌려준다."""
    messages = [{"role": "system", "content": WEB_SYSTEM}]
    for question in questions:
        messages.append(agent.user_message(question))
        before = len(messages)
        with contextlib.redirect_stdout(io.StringIO()):  # [도구] 출력은 숨긴다
            answer = agent.run_agent(messages)
    return answer, [m["tool_name"] for m in messages[before:] if m["role"] == "tool"]


# ── 이전 결과와 비교 ──────────────────────────────────
def compare(results: list, folder: Path) -> None:
    files = sorted(folder.glob("*.json"))
    if not files:
        print("\n첫 결과입니다. 다음에 실행하면 이 결과와 비교합니다.")
        return
    before = {r["question"]: r["passed"] for r in json.loads(files[-1].read_text())["results"]}
    print(f"\n이전 결과({files[-1].stem})와 비교")
    changed = [r for r in results if before.get(r["question"], r["passed"]) != r["passed"]]
    for r in changed:
        print(f"  {'좋아짐' if r['passed'] else '나빠짐'}: {r['question']}")
    if not changed:
        print("  달라진 것 없음")


def main():
    args = sys.argv[1:]
    live = args[:1] == ["live"]
    word = " ".join(args[1:] if live else args)
    cases = [c for c in json.loads(CASES_FILE.read_text()) if word in c["group"] + " ".join(c["ask"])]
    if not cases:
        sys.exit(f"'{word}'에 맞는 질문이 없습니다.")
    agent.check_guide()
    if live and not agent.SHOP_DB.exists():
        sys.exit("shop.db가 없습니다. 챗봇을 한 번 실행하면 만들어집니다.")

    results = []
    with tempfile.TemporaryDirectory() as folder:
        if not live:
            # 품절, 재고 부족 같은 상황을 항상 시험할 수 있게, 값을 고정한 채점용 DB로 바꿔 끼운다
            agent.SHOP_DB = Path(folder) / "shop.db"
            agent.create_shop_db()
        print(f"{'실제 DB(shop.db)' if live else '채점용 DB'}로 채점합니다.")

        for i, case in enumerate(cases, 1):
            start = time.perf_counter()
            answer, used_tools = ask(case["ask"])
            seconds = time.perf_counter() - start
            products = {p["code"]: p for p in agent.list_products()}  # 답변한 직후의 DB 값을 정답으로 쓴다
            problems = grade(case, answer, used_tools, products)
            question = " → ".join(case["ask"])
            results.append({"group": case["group"], "question": question, "passed": not problems,
                            "problems": problems, "answer": answer, "tools": used_tools, "seconds": round(seconds, 1)})
            print(f"[{i}/{len(cases)}] {'통과' if not problems else '실패'}  {question}  ({seconds:.0f}초)", flush=True)
            if problems:
                print(f"         이유: {', '.join(problems)}\n         답변: {' '.join(answer.split())}")

    print("\n묶음별 점수")
    for group in dict.fromkeys(r["group"] for r in results):
        passed = [r["passed"] for r in results if r["group"] == group]
        print(f"  {group}: {sum(passed)}/{len(passed)}")
    total = sum(r["passed"] for r in results)
    average = sum(r["seconds"] for r in results) / len(results)
    print(f"전체: {total}/{len(results)}  (평균 {average:.0f}초)")

    if word:
        return  # 일부만 실행한 결과는 저장하지 않는다
    folder = RESULTS_DIR / "live" if live else RESULTS_DIR  # 두 채점은 조건이 달라 따로 비교한다
    compare(results, folder)
    folder.mkdir(parents=True, exist_ok=True)
    file = folder / f"{datetime.now():%Y-%m-%d_%H%M%S}.json"
    settings = {"model": agent.MODEL, "think": agent.THINK, "system": WEB_SYSTEM}  # 무엇으로 시험했는지 함께 남긴다
    file.write_text(json.dumps({"settings": settings, "results": results}, ensure_ascii=False, indent=2))
    print(f"저장: {file.relative_to(agent.ROOT)}")


if __name__ == "__main__":
    try:
        main()
    except ConnectionError:
        sys.exit("Ollama에 연결할 수 없습니다. Ollama 앱이 켜져 있는지 확인하세요.")
    except ollama.ResponseError as e:
        sys.exit(f"Ollama 오류: {e.error}")
