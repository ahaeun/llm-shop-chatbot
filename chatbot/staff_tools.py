"""
직원 전용 도구. mcp_server.py와 admin_chatbot.py(직원용)에만 등록하고, agent.py(고객 챗봇)에서는 절대 불러오지 않는다.

주문 데이터는 상품 DB(shop.db)와 다른 파일(orders.db)에 둔다. 고객 챗봇의 코드는 이 파일을 열지 않는다.
MySQL 같은 실제 DB라면 파일을 나누는 대신, 고객 챗봇용 DB 계정에 주문 테이블 권한을 주지 않으면 된다.
"""

import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Literal, get_args

from chatbot.agent import ROOT, SHOP_DB

ORDERS_DB = ROOT / "data" / "orders.db"
Status = Literal["전체", "결제완료", "배송중", "배송완료"]


def create_orders_db() -> None:
    """연습용 가짜 주문을 만든다."""
    ORDERS_DB.parent.mkdir(exist_ok=True)
    with closing(sqlite3.connect(ORDERS_DB)) as db, db:
        db.execute(
            "CREATE TABLE IF NOT EXISTS orders (order_no INTEGER PRIMARY KEY, ordered_at TEXT, "
            "customer TEXT, product_code TEXT, quantity INTEGER, total INTEGER, status TEXT)"
        )
        db.executemany(
            "INSERT OR IGNORE INTO orders VALUES (?, ?, ?, ?, ?, ?, ?)",
            [
                (1001, "2026-12-11", "가짜고객1", "A100", 1, 89000, "배송완료"),
                (1002, "2026-12-12", "가짜고객2", "B200", 2, 50000, "배송완료"),
                (1003, "2026-12-14", "가짜고객3", "C300", 1, 63000, "배송중"),
                (1004, "2026-12-15", "가짜고객1", "B200", 1, 28000, "배송중"),
                (1005, "2026-12-16", "가짜고객4", "A100", 2, 178000, "결제완료"),
            ],
        )


def query_orders(sql: str, params: tuple = ()) -> list:
    """읽기 전용으로 연다. 상품 이름을 함께 보여 주려고 상품 DB도 읽기 전용으로 붙인다."""
    with closing(sqlite3.connect(f"{ORDERS_DB.as_uri()}?mode=ro", uri=True)) as db:
        db.execute("ATTACH ? AS shop", (f"{SHOP_DB.as_uri()}?mode=ro",))
        db.row_factory = sqlite3.Row
        return [dict(row) for row in db.execute(sql, params)]


def list_orders(status: Status = "전체", customer: str = "") -> list:
    """주문 내역을 최근 순으로 최대 50건 조회한다. 상태나 고객 이름으로 골라 볼 수 있다. 직원 전용.

    Args:
        status: 주문 상태. 전체, 결제완료, 배송중, 배송완료 중 하나
        customer: 고객 이름. 모든 고객을 보려면 빈 글자
    """
    if status not in get_args(Status):  # 모델이 없는 상태를 넣으면 알려줘서 고치게 한다
        raise ValueError(f"status는 {', '.join(get_args(Status))} 중 하나여야 합니다.")
    return query_orders(
        "SELECT order_no, ordered_at, customer, p.name AS product, quantity, total, status "
        "FROM orders JOIN shop.products p ON p.code = product_code "
        "WHERE ? IN ('전체', status) AND ? IN ('', customer) ORDER BY order_no DESC LIMIT 50",
        (status, customer),
    )


def sales_summary() -> dict:
    """상품별 판매 수량과 결제 금액, 전체 합계를 계산한다. 직원 전용. 판매량이나 매출을 물으면 직접 더하지 말고 이 도구를 사용한다."""
    rows = query_orders(
        "SELECT p.name AS 상품, COUNT(*) AS 주문건수, SUM(quantity) AS 판매수량, SUM(total) AS 결제금액 "
        "FROM orders JOIN shop.products p ON p.code = product_code GROUP BY p.code ORDER BY 결제금액 DESC"
    )
    total = {key: sum(row[key] for row in rows) for key in ("주문건수", "판매수량", "결제금액")}
    return {"상품별": rows, "합계": total, "참고": "결제금액에는 배송비가 포함됨"}


STAFF_TOOLS = [list_orders, sales_summary]
