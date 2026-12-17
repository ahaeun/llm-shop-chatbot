"""
LLM 실습 예제 (Ollama, 무료 로컬 모델)

준비:
    Ollama 앱을 켜 둔다
    ollama pull gemma3:4b            # 이미 받았다면 생략
    source .venv/bin/activate
    uv pip install ollama            # .venv에는 이미 설치되어 있음

실행:
    python -m basics.llm_basics_ollama
"""

import json
import ollama

MODEL = "gemma3:4b"  # 답을 만드는 LLM. Ollama는 이 모델을 실행해 주는 프로그램


# ─────────────────────────────────────────────
# 1. 가장 기본적인 호출
# ─────────────────────────────────────────────
def ex1_basic():
    response = ollama.chat(
        model=MODEL,
        messages=[{"role": "user", "content": "딥러닝을 한 문장으로 설명해줘."}],
    )
    print(response.message.content)
    print(f"\n[사용 토큰] 입력 {response.prompt_eval_count} / 출력 {response.eval_count}")


# ─────────────────────────────────────────────
# 2. 시스템 프롬프트 + 대화 기록 유지 (챗봇)
#    LLM은 이전 대화를 기억하지 않으므로, 매번 전체 기록을 같이 보내야 함
# ─────────────────────────────────────────────
def ex2_chatbot():
    system = (
        "너는 건강용품 쇼핑몰 '올케어스토어'의 친절한 상담원이야. "
        "짧고 정중하게 답하고, 모르는 건 모른다고 말해."
    )
    # Claude는 system을 따로 받지만, Ollama는 messages의 첫 항목으로 넣는다
    history = [{"role": "system", "content": system}]
    print("상담 챗봇 시작 (종료: q)")
    while True:
        user_input = input("\n나: ")
        if user_input.strip().lower() == "q":
            break
        history.append({"role": "user", "content": user_input})

        response = ollama.chat(model=MODEL, messages=history)
        answer = response.message.content
        history.append({"role": "assistant", "content": answer})
        print(f"상담원: {answer}")


# ─────────────────────────────────────────────
# 3. 구조화된 출력: 리뷰 → JSON
#    format에 스키마(원하는 JSON 모양)를 주면 그 형식에 맞춰 답한다.
#    형식만 맞춰 줄 뿐, 내용이 정확한지는 따로 확인해야 함
# ─────────────────────────────────────────────
REVIEW_SCHEMA = {
    "type": "object",
    "properties": {
        "sentiment": {"type": "string", "enum": ["긍정", "부정", "중립"]},
        "issues": {
            "type": "array",
            "items": {
                "type": "string",
                "enum": ["배송", "포장", "품질", "사이즈", "가격", "교환/환불", "기타"],
            },
        },
        "summary": {"type": "string"},
    },
    "required": ["sentiment", "issues", "summary"],
}


def ex3_review_to_json():
    reviews = [
        "배송은 빨랐는데 포장이 찌그러져서 왔어요. 제품 자체는 만족합니다.",
        "사이즈가 생각보다 작아요. 교환하고 싶은데 절차가 너무 복잡하네요.",
        "가격 대비 최고! 재구매 의사 있어요.",
    ]
    for review in reviews:  # 작은 모델은 한 번에 하나씩 맡기는 편이 안정적
        prompt = f"""다음 고객 리뷰를 분석해서 JSON으로 답해.
- sentiment: 리뷰 전체의 감정
- issues: 고객이 불만을 말한 항목만. 칭찬한 항목은 넣지 말고, 불만이 없으면 빈 목록
- summary: 한 줄 요약

리뷰: {review}"""
        response = ollama.chat(
            model=MODEL,
            messages=[{"role": "user", "content": prompt}],
            format=REVIEW_SCHEMA,
            options={"temperature": 0},  # 분류 작업이므로 답이 덜 흔들리게
        )
        item = json.loads(response.message.content)
        print(f"[{item['sentiment']}] {item['summary']}  / 불만: {', '.join(item['issues']) or '-'}")


if __name__ == "__main__":
    menu = {
        "1": ("기본 호출", ex1_basic),
        "2": ("상담 챗봇 (대화 기록 유지)", ex2_chatbot),
        "3": ("리뷰 → JSON 분석", ex3_review_to_json),
    }
    for k, (name, _) in menu.items():
        print(f"{k}. {name}")
    choice = input("\n번호 선택: ").strip()
    if choice in menu:
        print()
        try:
            menu[choice][1]()
        except ConnectionError:
            print("Ollama에 연결할 수 없습니다. Ollama 앱이 켜져 있는지 확인하세요.")
        except ollama.ResponseError as e:
            print(f"Ollama 오류: {e.error}")
