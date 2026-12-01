"""Verify wallet atomicity, returns, seller views and item search against local MySQL."""
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from threading import Barrier
from uuid import uuid4

from campusconnect import create_app
from campusconnect.db import one
from campusconnect.orders import change_order
from campusconnect.util import BusinessError
from scripts.smoke_live import csrf


def post(client, path, **fields):
    return client.post(path, data={"csrf_token": csrf(client), **fields})


def register(client, name, email):
    response = post(client, "/auth/register", username=name, email=email,
                    password="DemoWalletTest123!")
    assert response.status_code == 302, response.text
    with client.session_transaction() as session:
        return session["user_id"]


def account(app, user_id):
    with app.app_context():
        return one("SELECT available_balance,held_balance FROM wallet_accounts WHERE user_id=%s", (user_id,))


def active_order(app, product_id):
    with app.app_context():
        return one("SELECT order_id,status FROM orders WHERE active_product_id=%s", (product_id,))


def create_product(seller, title, price):
    response = post(seller, "/market/new", title=title, category_id="1", price=price,
                    item_condition="like_new", pickup_location_id="1")
    assert response.status_code == 302, response.text
    return int(response.location.rstrip("/").split("/")[-1])


def main():
    app = create_app({"TESTING": True})
    seller, buyer, outsider = (app.test_client() for _ in range(3))
    suffix = uuid4().hex[:10]
    seller_id = register(seller, "Seller " + suffix, f"wallet-seller-{suffix}@example.test")
    buyer_id = register(buyer, "Buyer " + suffix, f"wallet-buyer-{suffix}@example.test")
    register(outsider, "Other " + suffix, f"wallet-other-{suffix}@example.test")
    assert account(app, buyer_id) == {"available_balance": Decimal("500.00"), "held_balance": Decimal("0.00")}
    title = "校园检索教材 " + suffix
    product_id = create_product(seller, title, "600.00")
    search = outsider.get(f"/market/?q={title}&condition=like_new&pickup=1&min_price=500&max_price=700&sort=price_asc")
    assert search.status_code == 200 and title in search.text
    assert f"<h2>{title}</h2>" not in outsider.get(f"/market/?q={title}&condition=fair").text
    assert post(buyer, f"/market/{product_id}/buy").status_code == 302
    first_order = active_order(app, product_id)
    assert first_order["status"] == "requested"
    order_id = first_order["order_id"]
    assert post(seller, f"/orders/{order_id}/accept").status_code == 302
    failed = post(buyer, f"/orders/{order_id}/pay")
    assert failed.status_code == 302
    assert account(app, buyer_id) == {"available_balance": Decimal("500.00"), "held_balance": Decimal("0.00")}
    assert active_order(app, product_id)["status"] == "awaiting_payment"
    assert post(buyer, "/wallet/top-up", amount="200").status_code == 302

    barrier = Barrier(2)

    def pay_once():
        with app.app_context():
            barrier.wait()
            try:
                change_order(order_id, buyer_id, "pay")
                return "paid"
            except BusinessError:
                return "rejected"

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(lambda _: pay_once(), range(2)))
    assert sorted(outcomes) == ["paid", "rejected"], outcomes
    assert account(app, buyer_id) == {"available_balance": Decimal("100.00"), "held_balance": Decimal("600.00")}
    with app.app_context():
        count = one("SELECT COUNT(*) AS n FROM wallet_entries WHERE order_id=%s AND event_type='payment_hold'", (order_id,))["n"]
        assert count == 2  # One debit and one held-credit entry, despite two attempts.
    assert post(seller, f"/orders/{order_id}/handoff").status_code == 302
    assert post(buyer, f"/orders/{order_id}/request_refund", reason="Wrong model delivered").status_code == 302
    assert active_order(app, product_id)["status"] == "refunding"
    assert post(seller, f"/orders/{order_id}/approve_refund").status_code == 302
    assert account(app, buyer_id) == {"available_balance": Decimal("700.00"), "held_balance": Decimal("0.00")}
    with app.app_context():
        assert one("SELECT status FROM products WHERE product_id=%s", (product_id,))["status"] == "available"
        assert one("SELECT status FROM orders WHERE order_id=%s", (order_id,))["status"] == "refunded"

    completed_id = create_product(seller, "Trusted textbook " + suffix, "100.00")
    assert post(buyer, f"/market/{completed_id}/buy").status_code == 302
    completed_order_id = active_order(app, completed_id)["order_id"]
    for client, action in ((seller, "accept"), (buyer, "pay"), (seller, "handoff"), (buyer, "confirm")):
        assert post(client, f"/orders/{completed_order_id}/{action}").status_code == 302
    assert account(app, buyer_id) == {"available_balance": Decimal("600.00"), "held_balance": Decimal("0.00")}
    assert account(app, seller_id) == {"available_balance": Decimal("600.00"), "held_balance": Decimal("0.00")}
    assert post(buyer, f"/orders/{completed_order_id}/review", rating="5", comment="Reliable seller").status_code == 302
    assert post(seller, f"/orders/{completed_order_id}/cancel").status_code == 302
    with app.app_context():
        assert one("SELECT status FROM products WHERE product_id=%s", (completed_id,))["status"] == "sold"
        credit = one("SELECT completed_sales,avg_rating,refunds,refund_rate FROM v_seller_credit WHERE seller_id=%s", (seller_id,))
        assert credit["completed_sales"] == 1 and credit["refunds"] == 1, credit
        assert credit["avg_rating"] == Decimal("5.00") and credit["refund_rate"] == Decimal("50.0"), credit
        trend = one("SELECT listings_7d,sales_7d FROM v_category_trend WHERE category_id=1")
        assert trend["listings_7d"] >= 2 and trend["sales_7d"] >= 1
        events = one("SELECT COUNT(*) AS n FROM order_events WHERE order_id=%s", (completed_order_id,))["n"]
        assert events == 5  # Request plus four transitions.
    assert buyer.get(f"/orders/{completed_order_id}").status_code == 200
    assert outsider.get(f"/orders/{completed_order_id}").status_code == 403
    assert buyer.get("/wallet/").status_code == 200
    assert outsider.get("/stats").status_code == 200
    returned_product = create_product(seller, "Post-completion return " + suffix, "80.00")
    assert post(buyer, f"/market/{returned_product}/buy").status_code == 302
    returned_order = active_order(app, returned_product)["order_id"]
    for client, action in ((seller, "accept"), (buyer, "pay"), (seller, "handoff"), (buyer, "confirm")):
        assert post(client, f"/orders/{returned_order}/{action}").status_code == 302
    assert post(buyer, f"/orders/{returned_order}/request_refund", reason="Returned after completion").status_code == 302
    with app.app_context():
        assert one("SELECT status FROM products WHERE product_id=%s", (returned_product,))["status"] == "sold"
    assert post(seller, f"/orders/{returned_order}/approve_refund").status_code == 302
    assert account(app, buyer_id) == {"available_balance": Decimal("600.00"), "held_balance": Decimal("0.00")}
    assert account(app, seller_id) == {"available_balance": Decimal("600.00"), "held_balance": Decimal("0.00")}
    with app.app_context():
        assert one("SELECT status FROM products WHERE product_id=%s", (returned_product,))["status"] == "available"
    cancel_product = create_product(seller, "Paid cancellation " + suffix, "50.00")
    assert post(buyer, f"/market/{cancel_product}/buy").status_code == 302
    cancel_order = active_order(app, cancel_product)["order_id"]
    assert post(seller, f"/orders/{cancel_order}/accept").status_code == 302
    assert post(buyer, f"/orders/{cancel_order}/pay").status_code == 302
    assert post(buyer, f"/orders/{cancel_order}/cancel").status_code == 302
    assert account(app, buyer_id) == {"available_balance": Decimal("600.00"), "held_balance": Decimal("0.00")}
    with app.app_context():
        assert one("SELECT status FROM products WHERE product_id=%s", (cancel_product,))["status"] == "available"
        mismatch = one("SELECT a.user_id FROM wallet_accounts a LEFT JOIN wallet_entries e ON e.user_id=a.user_id "
                       "GROUP BY a.user_id,a.available_balance,a.held_balance "
                       "HAVING a.available_balance<>COALESCE(SUM(CASE WHEN e.bucket='available' THEN e.amount_delta ELSE 0 END),0) "
                       "OR a.held_balance<>COALESCE(SUM(CASE WHEN e.bucket='held' THEN e.amount_delta ELSE 0 END),0) LIMIT 1")
        assert mismatch is None, mismatch
    print("Wallet atomicity, refund, search, review, SQL views and access checks passed.")


if __name__ == "__main__":
    main()
