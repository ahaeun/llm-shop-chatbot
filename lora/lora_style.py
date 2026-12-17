"""
LoRA 체험: 작은 모델에게 가게 말투 가르치기 (애플 칩 맥 전용)

RAG는 모델을 그대로 두고 자료를 읽힌다. LoRA는 예시를 반복해서 보여 주며 모델을 조금 바꾼다.
원래 모델(약 0.9GB)은 건드리지 않고, 바뀐 부분만 adapter 폴더에 작은 파일로 따로 저장한다.

가르치는 것: 모든 답변을 "튼튼몰이에요! ... 튼튼한 하루 보내세요!" 모양과 "~해요" 말투로 쓰기
가르치지 않는 것: 가격, 재고 같은 사실. 이런 것은 자료로 주어야 한다

준비 (챗봇과 다른 전용 환경을 쓴다):
    cd lora
    source .venv/bin/activate          # 만들 때: uv venv --python 3.12 && uv pip install -r requirements.txt

실행:
    python lora_style.py train         # 학습. 처음에는 모델을 내려받는다
    python lora_style.py compare       # 학습 전과 후의 답변 비교
"""

import json
import random
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).parent
MODEL = "mlx-community/Qwen2.5-1.5B-Instruct-4bit"
EXAMPLES = HERE / "examples.json"  # 사람이 쓴 예시 40개
DATA_DIR = HERE / "data"           # 학습 도구가 읽는 모양으로 바꾼 파일
ADAPTER_DIR = HERE / "adapter"     # 학습 결과
ITERS = 150                        # 예시를 몇 번 보여 주며 고칠지. 너무 많으면 예시를 외워 버린다
VALID_COUNT = 4                    # 학습에 쓰지 않고, 제대로 배우는지 확인하는 데만 쓸 예시 수

SYSTEM = "너는 쇼핑몰 상담원이야. 자료에 있는 내용만 보고 질문에 답해."
# 학습하지 않고 지시문으로만 말투를 시켜 보기 위한 것
STYLE_SYSTEM = SYSTEM + ' 답변은 "튼튼몰이에요!"로 시작하고 "튼튼한 하루 보내세요!"로 끝내. "~해요" 말투로 한두 문장만 써.'

# 학습 예시에 없는 상품과 질문
TESTS = [
    ("가정용 혈압계 C300", "가격은 59,000원입니다. 휴대폰 앱 연결 기능은 없습니다. 보증 기간은 구매일부터 2년입니다.", "휴대폰이랑 연결돼요?"),
    ("저주파 마사지기 A100", "본체 무게는 45g입니다. 하루 3번까지 사용하세요. 임산부는 사용하지 마세요.", "하루에 몇 번 써도 돼요?"),
    ("배송 안내", "배송비는 3,000원이며, 50,000원 이상 구매하면 무료입니다. 제주는 추가 배송비 4,000원이 있습니다.", "7만원어치 사면 배송비 얼마예요?"),
    ("무릎 보호대 B200", "가격은 25,000원입니다. 겉감은 나일론, 안감은 면입니다. 건조기는 사용하지 마세요.", "색상은 뭐가 있나요?"),
    ("전원 어댑터 안내", "어댑터는 별도 판매이며 9,000원입니다. 건전지는 상품에 들어 있습니다.", "건전지 따로 사야 돼요?"),
    ("회원 혜택", "가입하면 3,000원 쿠폰을 드립니다. 생일 달에는 10% 쿠폰을 드립니다.", "생일에 뭐 줘요?"),
    ("상담 안내", "상담은 평일 오전 10시부터 오후 5시까지입니다. 주말은 쉽니다.", "토요일에 전화해도 돼요?"),
    ("가정용 혈압계 C300", "가격은 59,000원입니다. 기록은 100회까지 저장합니다.", "기록 200번 저장돼요?"),
]


def prompt(title: str, material: str, question: str, system: str = SYSTEM) -> list:
    return [{"role": "system", "content": system},
            {"role": "user", "content": f"[자료]\n{title}\n{material}\n\n[질문]\n{question}"}]


# ── 학습 ──────────────────────────────────────────
def make_data() -> None:
    """예시를 '질문 → 이렇게 답해라' 모양으로 바꿔 저장한다."""
    rows = []
    for e in json.loads(EXAMPLES.read_text()):
        answer = f"튼튼몰이에요! {e['answer']} 튼튼한 하루 보내세요!"
        rows.append({"messages": prompt(e["title"], e["material"], e["question"]) + [{"role": "assistant", "content": answer}]})
    random.Random(0).shuffle(rows)

    DATA_DIR.mkdir(exist_ok=True)
    for name, part in (("train", rows[VALID_COUNT:]), ("valid", rows[:VALID_COUNT])):
        (DATA_DIR / f"{name}.jsonl").write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in part) + "\n")
    print(f"학습용 {len(rows) - VALID_COUNT}개, 확인용 {VALID_COUNT}개")


def train() -> None:
    make_data()
    subprocess.run([
        sys.executable, "-m", "mlx_lm", "lora", "--train",
        "--model", MODEL,
        "--data", str(DATA_DIR),
        "--adapter-path", str(ADAPTER_DIR),
        "--iters", str(ITERS),
        "--batch-size", "2",         # 한 번에 볼 예시 수
        "--num-layers", "8",         # 모델의 뒤쪽 8개 층만 바꾼다
        "--learning-rate", "1e-4",   # 한 번에 얼마나 크게 고칠지
        "--mask-prompt",             # 질문이 아니라 답변 부분만 배우게 한다
        "--steps-per-report", "25",
        "--steps-per-eval", "50",
        "--val-batches", "-1",
    ], check=True)
    size = (ADAPTER_DIR / "adapters.safetensors").stat().st_size / 1e6
    print(f"\n학습 결과: adapter/adapters.safetensors ({size:.0f}MB)")


# ── 비교 ──────────────────────────────────────────
def answer_all(system: str, adapter=None) -> list:
    from mlx_lm import generate, load

    model, tokenizer = load(MODEL, adapter_path=adapter)
    answers = []
    for test in TESTS:
        text = tokenizer.apply_chat_template(prompt(*test, system=system), add_generation_prompt=True)
        answers.append(generate(model, tokenizer, prompt=text, max_tokens=150).strip())
    return answers


def compare() -> None:
    if not (ADAPTER_DIR / "adapters.safetensors").exists():
        sys.exit("학습 결과가 없습니다. 먼저 python lora_style.py train을 실행하세요.")
    results = {
        "학습 전": answer_all(SYSTEM),
        "학습 전 + 말투 지시문": answer_all(STYLE_SYSTEM),
        "학습 후 (지시문 없음)": answer_all(SYSTEM, str(ADAPTER_DIR)),
    }
    for i, (title, material, question) in enumerate(TESTS):
        print(f"\n질문: {question}   (자료: {title} - {material})")
        for name, answers in results.items():
            print(f"  [{name}] {' '.join(answers[i].split())}")


if __name__ == "__main__":
    commands = {"train": train, "compare": compare}
    if len(sys.argv) != 2 or sys.argv[1] not in commands:
        sys.exit("사용법: python lora_style.py train 또는 python lora_style.py compare")
    commands[sys.argv[1]]()
