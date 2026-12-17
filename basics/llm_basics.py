"""
LLM API 실습 예제 (Claude API)

준비:
    source .venv/bin/activate                   # Python 3.10 이상 필요 (이 폴더의 .venv는 3.12)
    uv pip install anthropic                    # .venv에는 이미 설치되어 있음
    export ANTHROPIC_API_KEY="발급받은_키"      # Windows: set ANTHROPIC_API_KEY=...

실행:
    python -m basics.llm_basics
"""

import json
import anthropic

client = anthropic.Anthropic()  # 환경변수 ANTHROPIC_API_KEY를 자동으로 읽음
MODEL = "claude-sonnet-5-5"
MAX_TOKENS = 16000  # 출력 상한. 모델의 생각(thinking)도 여기에 포함되므로 넉넉하게


def get_text(response) -> str:
    """응답에서 텍스트만 꺼낸다. content에는 thinking 같은 다른 블록도 섞여 올 수 있다."""
    return "".join(block.text for block in response.content if block.type == "text")


# ─────────────────────────────────────────────
# 1. 가장 기본적인 호출
# ─────────────────────────────────────────────
def ex1_basic():
    response = client.messages.create(
        model=MODEL,
        max_tokens=MAX_TOKENS,
        messages=[{"role": "user", "content": "딥러닝을 한 문장으로 설명해줘."}],
    )
    print(get_text(response))
    print(f"\n[사용 토큰] 입력 {response.usage.input_tokens} / 출력 {response.usage.output_tokens}")


# ─────────────────────────────────────────────
# 2. 시스템 프롬프트 + 대화 기록 유지 (챗봇)
#    LLM은 이전 대화를 기억하지 않으므로, 매번 전체 기록을 같이 보내야 함
# ─────────────────────────────────────────────
def ex2_chatbot():
    system = (
        "너는 건강용품 쇼핑몰 '올케어스토어'의 친절한 상담원이야. "
        "짧고 정중하게 답하고, 모르는 건 모른다고 말해."
    )
    history = []
    print("상담 챗봇 시작 (종료: q)")
    while True:
        user_input = input("\n나: ")
        if user_input.strip().lower() == "q":
            break
        history.append({"role": "user", "content": user_input})

        response = client.messages.create(
            model=MODEL, max_tokens=MAX_TOKENS, system=system, messages=history
        )
        answer = get_text(response)
        history.append({"role": "assistant", "content": answer})
        print(f"상담원: {answer}")


# ─────────────────────────────────────────────
# 3. 구조화된 출력: 리뷰 → JSON
# ─────────────────────────────────────────────
def ex3_review_to_json():
    reviews = [
        "배송은 빨랐는데 포장이 찌그러져서 왔어요. 제품 자체는 만족합니다.",
        "사이즈가 생각보다 작아요. 교환하고 싶은데 절차가 너무 복잡하네요.",
        "가격 대비 최고! 재구매 의사 있어요.",
    ]
    prompt = f"""다음 고객 리뷰들을 분석해서 JSON 배열로만 답해. 다른 말은 하지 마.
각 항목 형식: {{"review": 원문, "sentiment": "긍정|부정|중립", "issues": [불만 유형 목록], "summary": 한 줄 요약}}
불만 유형은 배송, 포장, 품질, 사이즈, 가격, 교환/환불, 기타 중에서 골라.

리뷰:
{json.dumps(reviews, ensure_ascii=False, indent=2)}"""

    response = client.messages.create(
        model=MODEL, max_tokens=MAX_TOKENS, messages=[{"role": "user", "content": prompt}]
    )
    text = get_text(response).strip()
    # 모델이 ```json ... ``` 으로 감싸서 줄 때를 대비
    text = text.removeprefix("```json").removeprefix("```").removesuffix("```").strip()

    data = json.loads(text)
    for item in data:
        print(f"[{item['sentiment']}] {item['summary']}  / 이슈: {', '.join(item['issues']) or '-'}")


# ─────────────────────────────────────────────
# 4. Tool use (함수 호출): LLM이 직접 상품 DB를 조회
# ─────────────────────────────────────────────
# 실제로는 DB 조회 코드가 들어갈 자리 (여기선 가짜 데이터)
PRODUCTS = {
    "A100": {"name": "저주파 마사지기", "price": 89000, "stock": 12},
    "B200": {"name": "무릎 보호대", "price": 25000, "stock": 0},
    "C300": {"name": "혈압계", "price": 59000, "stock": 5},
}

def search_product(keyword: str) -> list:
    return [
        {"code": code, **info}
        for code, info in PRODUCTS.items()
        if keyword in info["name"]
    ]

TOOLS = [
    {
        "name": "search_product",
        "description": "상품명 키워드로 쇼핑몰 상품을 검색해 가격과 재고를 돌려준다.",
        "input_schema": {
            "type": "object",
            "properties": {
                "keyword": {"type": "string", "description": "검색할 상품명 키워드 (예: 마사지기)"}
            },
            "required": ["keyword"],
        },
    }
]

def ex4_tool_use():
    question = "무릎 보호대랑 혈압계 지금 살 수 있어? 가격도 알려줘."
    print(f"질문: {question}\n")
    messages = [{"role": "user", "content": question}]

    while True:
        response = client.messages.create(
            model=MODEL, max_tokens=MAX_TOKENS, tools=TOOLS, messages=messages
        )

        if response.stop_reason != "tool_use":
            # 도구를 더 안 쓰면 최종 답변
            print("답변:", get_text(response))
            break

        # 모델이 요청한 도구를 실행하고 결과를 돌려줌
        messages.append({"role": "assistant", "content": response.content})
        tool_results = []
        for block in response.content:
            if block.type == "tool_use":
                print(f"  → 도구 호출: {block.name}({block.input})")
                result = search_product(**block.input)
                tool_results.append({
                    "type": "tool_result",
                    "tool_use_id": block.id,
                    "content": json.dumps(result, ensure_ascii=False),
                })
        messages.append({"role": "user", "content": tool_results})


if __name__ == "__main__":
    menu = {
        "1": ("기본 호출", ex1_basic),
        "2": ("상담 챗봇 (대화 기록 유지)", ex2_chatbot),
        "3": ("리뷰 → JSON 분석", ex3_review_to_json),
        "4": ("Tool use: 상품 재고 조회", ex4_tool_use),
    }
    for k, (name, _) in menu.items():
        print(f"{k}. {name}")
    choice = input("\n번호 선택: ").strip()
    if choice in menu:
        print()
        menu[choice][1]()