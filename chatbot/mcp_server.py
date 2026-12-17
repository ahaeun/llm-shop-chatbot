"""
직원용 MCP 서버 예제: 도구를 Claude Code 같은 다른 AI 프로그램에 빌려주기

고객 챗봇과 같은 도구(agent.py) + 직원 전용 도구(staff_tools.py)를 제공한다.

흐름:  나 → Claude Code → (MCP) → 이 서버 → 도구 → DB, 안내문
       대화와 판단은 Claude가 하고, 이 서버는 도구를 알려주고 실행만 한다. qwen3는 쓰지 않는다.

준비:
    Ollama 앱을 켜 둔다 (안내문 검색에 임베딩 모델 bge-m3 사용)
    source .venv/bin/activate
    uv pip install mcp        # .venv에는 이미 설치되어 있음 (2.x 버전)
    python -m rag.crawl_site      # 처음 한 번, 그리고 홈페이지 내용이 바뀌었을 때

실행:
    직접 실행하지 않는다. .mcp.json에 적어 두면 Claude Code가 필요할 때 켜고 끈다.

주의: 이 서버는 표준 출력(stdout)으로 Claude Code와 통신한다. print()를 쓰면 통신이 깨질 수 있다.
"""

from mcp.server import MCPServer
from mcp.types import ToolAnnotations

from chatbot.agent import TOOLS, check_guide, create_shop_db
from chatbot.staff_tools import STAFF_TOOLS, create_orders_db

server = MCPServer(
    "shop",
    instructions="연습용 건강용품 쇼핑몰의 상품, 재고, 안내문, 주문을 조회하는 직원용 도구. 조회만 할 수 있고 주문이나 수정은 할 수 없다.",
)

# 함수를 그대로 등록한다. 이름, 설명(""" """), 값의 종류가 Claude에게 전달된다
for tool in [*TOOLS.values(), *STAFF_TOOLS]:
    server.add_tool(tool, annotations=ToolAnnotations(read_only_hint=True))  # 읽기만 하는 도구라는 표시

if __name__ == "__main__":
    create_shop_db()
    create_orders_db()
    check_guide()
    server.run()  # 기본값 stdio: 내 컴퓨터 안에서만 통신하고, 인터넷에 열리지 않는다
