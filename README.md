# LLM 공부: 쇼핑몰 상담 챗봇 만들기

LLM의 기본 개념부터 RAG, 에이전트, MCP, LoRA까지 예제를 하나씩 만들며 공부한 폴더입니다.
연습용 건강용품 쇼핑몰(상품 3개)을 주제로, 상품 Q&A 챗봇을 단계별로 키웠습니다.

모델은 **Ollama로 내 컴퓨터에서 무료로** 실행합니다. `basics/llm_basics.py`만 Claude API를 씁니다.

![챗봇의 구조](docs/images/chatbot_structure_detail.png)

## 폴더 구조

```
llm-shop-chatbot/
├── basics/          1단계  LLM 기초 (API로 질문하기)
├── rag/             2단계  자료를 읽고 답하기, 크롤링
├── chatbot/         3~4단계 고객 챗봇, 관리자 챗봇, MCP 서버
├── evaluation/      자동 채점 (질문 목록과 채점 결과)
├── lora/            LoRA 체험 (따로 쓰는 파이썬 환경)
├── web/
│   ├── shop/        연습용 쇼핑몰 홈페이지 (크롤링 대상, 고객 챗봇 화면)
│   └── admin/       관리자 챗봇 화면
├── samples/         기초 예제가 읽는 연습용 페이지
├── docs/images/     개념 정리 이미지
├── data/            실행하면 만들어지는 DB와 직원 계정 (git에 올리지 않음)
├── logs/            자동 크롤링 기록 (git에 올리지 않음)
├── requirements.txt 필요한 패키지 목록
└── .mcp.json        Claude Code에 MCP 서버를 등록하는 설정
```

## 처음 준비

1. [Ollama](https://ollama.com) 앱을 설치하고 켭니다.
2. 모델을 내려받습니다.
   ```bash
   ollama pull qwen3:8b    # 챗봇이 쓰는 LLM (도구 사용 가능)
   ollama pull bge-m3      # 글을 벡터로 바꾸는 임베딩 모델
   ollama pull gemma3:4b   # 앞쪽 기초 예제용 LLM
   ```
3. 파이썬 환경을 만들고 패키지를 설치합니다. (이 컴퓨터에는 이미 되어 있음)
   ```bash
   uv venv --python 3.12
   uv pip install -r requirements.txt
   ```
4. 터미널을 열 때마다 **프로젝트 맨 위 폴더에서** 파이썬 환경을 켭니다.
   ```bash
   cd /Users/yanghaeun/Documents/study/llm
   source .venv/bin/activate
   ```

### 실행 방법: `python -m 폴더.파일`
모든 예제는 **프로젝트 맨 위 폴더에서** `python -m 폴더.파일이름` 형식으로 실행합니다. 파일이 다른 폴더의 파일을 불러오기 때문입니다.

```bash
python -m chatbot.web_chatbot     # O  chatbot/web_chatbot.py 실행
python chatbot/web_chatbot.py     # X  다른 폴더의 파일을 찾지 못해 오류
```

## 빠르게 써 보기

```bash
python -m rag.crawl_site          # 홈페이지를 읽어 안내문 저장 (처음 한 번)
python -m chatbot.web_chatbot     # 고객용 챗봇 → 브라우저에서 http://127.0.0.1:8000
```

`localhost`가 아니라 `127.0.0.1`로 열어야 합니다. 종료는 `Ctrl+C`입니다.

## 실행 명령어 모음

모두 **프로젝트 맨 위 폴더에서**, 파이썬 환경을 켠 뒤(`source .venv/bin/activate`) 실행합니다.
환경을 켜지 않았다면 `python` 대신 `.venv/bin/python`이라고 쓰면 됩니다.

| 종료 방법 | 해당하는 것 |
|---|---|
| `q` 입력 | 터미널에서 질문하는 예제 (`나:`가 나오는 것) |
| `Ctrl+C` | 브라우저로 쓰는 챗봇 서버 |
| 저절로 끝남 | 크롤링, 채점, 예약 설정 |

### 1. LLM 기초
```bash
python -m basics.llm_basics_ollama      # Ollama로 기초 예제 (번호를 골라 실행)
python -m basics.llm_basics             # Claude API로 기초 예제 (먼저 export ANTHROPIC_API_KEY="키")
```

### 2. RAG와 크롤링
```bash
python -m rag.webpage_qa                         # 연습용 페이지 하나를 읽고 질문
python -m rag.webpage_qa https://주소/페이지       # 실제 페이지 하나
python -m rag.webpages_rag                       # 연습용 페이지 여러 개 (임베딩은 메모리에만)
python -m rag.webpages_rag_chroma                # 같은 내용, 임베딩을 data/chroma_db에 저장
python -m rag.crawl_site                         # 연습용 쇼핑몰(web/shop) 전체를 크롤링해 저장
python -m rag.crawl_site https://주소/            # 실제 사이트 크롤링 (운영하거나 허락받은 곳만)
```

### 3. 챗봇
```bash
python -m chatbot.agent                          # 터미널에서 상담원과 대화
python -m chatbot.web_chatbot                    # 고객 챗봇  → http://127.0.0.1:8000
python -m chatbot.admin_chatbot add 아이디        # 직원 계정 만들기 (같은 아이디면 비밀번호 변경)
python -m chatbot.admin_chatbot                  # 관리자 챗봇 → http://127.0.0.1:8010
```
MCP 서버(`chatbot.mcp_server`)는 직접 실행하지 않습니다. Claude Code가 `.mcp.json`을 보고 알아서 켭니다.

### 4. 자동 크롤링 예약
```bash
python -m rag.daily_crawl on                     # 매일 06:00에 크롤링하도록 예약
python -m rag.daily_crawl on 21:30               # 시각을 정해서 예약
python -m rag.daily_crawl run                    # 예약한 방식 그대로 지금 한 번 실행
python -m rag.daily_crawl status                 # 예약 상태와 마지막 기록 보기
python -m rag.daily_crawl off                    # 예약 끄기
```

### 5. 자동 채점
```bash
python -m evaluation.evaluate                    # 채점용 DB로 전체 채점 (몇 분 걸림)
python -m evaluation.evaluate live               # 실제 data/shop.db로 전체 채점
python -m evaluation.evaluate 오타                # 일부만 채점 (결과는 저장하지 않음)
python -m evaluation.evaluate live 재고           # 실제 DB로 일부만
```

### 6. LoRA (다른 파이썬 환경)
```bash
deactivate                                       # 챗봇 환경이 켜져 있다면 먼저 끄기
cd lora
source .venv/bin/activate
python lora_style.py train                       # 학습 (약 1분)
python lora_style.py compare                     # 학습 전후 답변 비교
cd ..                                            # 끝나면 맨 위 폴더로 돌아오기
```

### 자주 만나는 오류
| 오류 메시지 | 해결 |
|---|---|
| `ModuleNotFoundError: No module named 'rag'` 등 | 프로젝트 맨 위 폴더에서 `python -m 폴더.파일`로 실행했는지 확인 |
| `ModuleNotFoundError: No module named 'ollama'` 등 | 파이썬 환경을 켰는지 확인 (`source .venv/bin/activate`) |
| `Ollama에 연결할 수 없습니다` | Ollama 앱 켜기 |
| `저장된 안내문이 없습니다` | `python -m rag.crawl_site` 먼저 실행 |
| `직원 계정이 없습니다` | `python -m chatbot.admin_chatbot add 아이디` 먼저 실행 |
| `address already in use` | 같은 챗봇이 이미 켜져 있음. 켜진 터미널에서 `Ctrl+C` |

## 파일 안내

### 1. LLM 기초 (`basics/`)
| 파일 | 하는 일 |
|---|---|
| `basics.llm_basics` | Claude API로 질문하기 (API 키 필요) |
| `basics.llm_basics_ollama` | 같은 내용을 Ollama로 무료 실행 |

### 2. 자료를 읽고 답하기: RAG (`rag/`)
| 파일 | 하는 일 |
|---|---|
| `rag.webpage_qa` | 페이지 하나를 읽고 답변 (`samples/sample_page.html`) |
| `rag.webpages_rag` | 여러 페이지를 조각내고 임베딩해서, 질문과 가까운 조각을 찾아 답변 (`samples/sample_pages/`) |
| `rag.webpages_rag_chroma` | 위와 같고, 임베딩을 `data/chroma_db/`에 저장해 바뀐 조각만 다시 임베딩 |
| `rag.crawl_site` | 링크를 따라가며 `web/shop/`의 모든 페이지를 모아 저장 |
| `rag.daily_crawl` | 크롤링을 매일 자동 실행 ([아래](#매일-자동-크롤링) 참고) |

### 3. 도구를 쓰는 챗봇: 에이전트 (`chatbot/`)
| 파일 | 하는 일 |
|---|---|
| `chatbot.agent` | LLM이 도구(상품 조회, 안내문 검색, 총액 계산)를 골라 쓰는 상담원. 터미널에서 대화 |
| `chatbot.typo` | 상품 이름 오타를 소리로 비교해 찾기 (혀랍계 → 혈압계) |
| `chatbot.web_chatbot` | 고객용 홈페이지 챗봇 (http://127.0.0.1:8000) |

### 4. 직원용: 권한 분리 (`chatbot/`)
| 파일 | 하는 일 |
|---|---|
| `chatbot.staff_tools` | 직원 전용 도구 (주문 조회, 판매 요약). 고객 챗봇은 이 파일을 불러오지 않음 |
| `chatbot.admin_chatbot` | 로그인한 직원만 쓰는 관리자 챗봇 (http://127.0.0.1:8010) |
| `chatbot.mcp_server` | 도구를 Claude Code에 빌려주는 MCP 서버. `.mcp.json`에 등록되어 있어 직접 실행하지 않음 |

관리자 챗봇의 직원 계정은 `python -m chatbot.admin_chatbot add 아이디`로 만듭니다. 계정은 `data/admin_users.json`에 저장됩니다.

### 5. 채점과 LoRA
| 파일 | 하는 일 |
|---|---|
| `evaluation.evaluate` | 정해 둔 질문(`evaluation/eval_cases.json`)을 챗봇에게 묻고 자동 채점 |
| `lora/lora_style.py` | 작은 모델에게 가게 말투를 학습시키고 전후 비교 |

## 데이터는 어디에 있나

| 데이터 | 위치 | 챗봇에 반영되는 때 |
|---|---|---|
| 상품 가격, 재고 | `data/shop.db` | 바로 반영 (챗봇이 질문마다 DB를 조회) |
| 주문 (직원용) | `data/orders.db` | 바로 반영 |
| 홈페이지 글 (설명, 배송, 혜택) | `web/shop/` → 크롤링 → `data/chroma_db/` | **다시 크롤링해야 반영** |

총액 계산은 항상 DB 가격으로 합니다. 상품 페이지의 가격과 DB 가격이 다르면 다시 크롤링하세요.

## 매일 자동 크롤링

페이지 글이 바뀌면 다시 크롤링해야 챗봇에 반영됩니다. `rag/daily_crawl.py`는 macOS의 예약 실행 기능(launchd)으로 이 일을 매일 자동으로 합니다. **현재 매일 06:00으로 예약되어 있습니다.**

```bash
python -m rag.daily_crawl status      # 예약 상태와 마지막 기록 보기
python -m rag.daily_crawl run         # 지금 한 번 실행해 보기 (페이지를 고친 직후 등)
python -m rag.daily_crawl on 21:30    # 예약 시각 바꾸기 (시각 없이 on만 쓰면 06:00)
python -m rag.daily_crawl off         # 예약 끄기
```

### 동작 방식
1. 예약한 시각이 되면 macOS가 `python -m rag.crawl_site`를 실행합니다.
2. 바뀐 조각만 다시 임베딩합니다. 바뀐 것이 없으면 몇 초 만에 끝납니다.
3. 내용이 바뀌었으면 `data/chroma_db/updated.txt`에 시각을 적습니다.
4. 켜져 있는 챗봇은 검색할 때마다 이 시각을 확인하고, 바뀌었으면 저장소를 다시 엽니다. **챗봇을 재시작하지 않아도** 다음 질문부터 새 내용으로 답합니다.

4번이 필요한 이유는 Chroma가 검색 목록을 처음 열 때 메모리에 올려 두고 다시 읽지 않기 때문입니다. 이 처리가 없으면 켜져 있는 챗봇은 크롤링 전의 내용으로 계속 검색합니다. 코드는 `rag/webpages_rag_chroma.py`의 `search_latest`에 있습니다.

### 알아 둘 점
- **예약 시각에 Ollama가 켜져 있어야 합니다.** 꺼져 있으면 그날은 크롤링하지 못하고, 기록에 "Ollama에 연결할 수 없습니다"가 남습니다.
- 그 시각에 맥이 잠자기 중이었다면 깨어날 때 실행하고, 완전히 꺼져 있었다면 그날은 건너뜁니다.
- 실행 기록은 `logs/crawl.log`에 쌓입니다.
- 예약 설정 파일은 `~/Library/LaunchAgents/com.llm-study.daily-crawl.plist`입니다. `off`로 끄면 이 파일도 지워집니다.
- 프로젝트 폴더를 옮겼다면 `on`을 다시 실행해야 새 위치로 예약됩니다.
- 지금은 연습용 `web/shop`만 크롤링합니다. 실제 사이트는 운영하거나 허락받은 곳만 크롤링하세요.

## 자동 채점

챗봇의 지시문, 모델, 도구 설명을 바꿨을 때 좋아졌는지 나빠졌는지 확인합니다.

```bash
python -m evaluation.evaluate           # 채점용 DB(고정값)로 전체 채점. 몇 분 걸림
python -m evaluation.evaluate live      # 실제 data/shop.db로 채점
python -m evaluation.evaluate 오타       # 이름에 "오타"가 들어간 질문만 (결과는 저장하지 않음)
```

- 가격과 재고 정답은 숫자 대신 `{price C300}`처럼 적어 두면, 채점할 때 DB에서 계산합니다.
- 결과는 `evaluation/results/`에 저장되고, 다음 채점 때 이전 결과와 비교해 줍니다.
- 최근 결과: 24문제 중 24개 통과 (2026-12-17, 채점용 DB).

**채점은 바꾸기 전에 한 번, 바꾼 뒤에 한 번** 돌립니다. 한 번에 하나만 바꿔야 무엇이 효과가 있었는지 알 수 있습니다.

## LoRA 체험

챗봇과 다른 파이썬 환경을 씁니다. 같은 환경에 설치하면 Chroma가 쓰는 패키지 버전이 바뀌기 때문입니다.

```bash
cd lora
uv venv --python 3.12 && uv pip install -r requirements.txt   # 처음 한 번 (이 컴퓨터에는 되어 있음)
source .venv/bin/activate
python lora_style.py train      # 학습 (약 1분)
python lora_style.py compare    # 학습 전후 답변 비교
```

결과 요약 (예시에 없던 질문 8개):

| | 정해진 인사와 끝인사 | 내용이 맞음 |
|---|---|---|
| 학습 전 | 0/8 | 4/8 |
| 학습 후 | 8/8 | 4/8 |

**LoRA는 말투와 형식을 가르치는 데 쓰고, 가격이나 재고 같은 사실은 DB와 RAG로 줍니다.** 지금 챗봇에는 넣지 않았습니다.

## 개념 정리 이미지

| 이미지 | 내용 |
|---|---|
| [llm_how_it_works.png](docs/images/llm_how_it_works.png) | 토큰, 임베딩, LLM이 글을 만드는 방식 |
| [chatbot_structure.png](docs/images/chatbot_structure.png) | 챗봇 안에서 LLM, RAG, DB, LoRA의 자리 |
| [chatbot_structure_detail.png](docs/images/chatbot_structure_detail.png) | 위 그림에 LLM 동작 방식을 더한 것 |
| [evaluate_flow.png](docs/images/evaluate_flow.png) | 자동 채점 흐름 |

## 알려진 한계

- "혈압계 하나 주문할게요"에 상품명을 "혈압계 A100"으로 잘못 말할 때가 있습니다 (실제는 C300).
- 한/영 키를 잘못 눌러 생긴 오타(예: `gufdkqrP`)는 알아보지 못합니다.
- 모든 서버는 내 컴퓨터에서만 열립니다. 실제로 공개하려면 HTTPS, 사용량 제한 등이 더 필요합니다.
- `data/admin_users.json`에는 직원 계정의 비밀번호 해시가 들어 있습니다. `data/`는 git에 올라가지 않게 되어 있습니다.
- `.mcp.json`에는 이 컴퓨터의 폴더 경로가 적혀 있어, 다른 컴퓨터에서는 경로를 고쳐야 합니다.
