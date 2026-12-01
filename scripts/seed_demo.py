"""Idempotently add small, named edge-case fixtures without resetting existing data."""
from werkzeug.security import generate_password_hash

from campusconnect import create_app
from campusconnect.db import execute, one, transaction
from campusconnect.marketplace import request_purchase
from campusconnect.orders import change_order
from campusconnect.wallet import create_wallet

DEMO_PASSWORD = "DemoSeed123!"


def user(name, email):
    existing = one("SELECT user_id FROM users WHERE email=%s", (email,))
    if existing:
        return existing["user_id"]
    with transaction() as cur:
        cur.execute("INSERT INTO users (username,email,password_hash) VALUES (%s,%s,%s)",
                    (name, email, generate_password_hash(DEMO_PASSWORD)))
        user_id = cur.lastrowid
        create_wallet(cur, user_id)
    return user_id


def product(seller_id, title, price, condition="good"):
    existing = one("SELECT product_id FROM products WHERE seller_id=%s AND title=%s ORDER BY product_id LIMIT 1",
                   (seller_id, title))
    if existing:
        return existing["product_id"]
    return execute("INSERT INTO products (seller_id,category_id,title,price,item_condition,pickup_location_id,description) "
                   "VALUES (%s,1,%s,%s,%s,1,'Deterministic course demonstration listing')",
                   (seller_id, title, price, condition))


def advance(product_id, buyer_id, seller_id, target):
    order = one("SELECT order_id,status FROM orders WHERE product_id=%s AND buyer_id=%s ORDER BY order_id LIMIT 1",
                (product_id, buyer_id))
    if not order:
        request_purchase(product_id, buyer_id)
        order = one("SELECT order_id,status FROM orders WHERE active_product_id=%s", (product_id,))
    order_id = order["order_id"]
    for _ in range(6):
        state = one("SELECT status FROM orders WHERE order_id=%s", (order_id,))["status"]
        if state == target:
            return order_id
        steps = {"requested": (seller_id, "accept", ""),
                 "awaiting_payment": (buyer_id, "pay", ""),
                 "awaiting_handoff": (seller_id, "handoff", ""),
                 "awaiting_confirmation": (buyer_id, "confirm", "") if target == "completed"
                                          else (buyer_id, "request_refund", "Item did not match the description"),
                 "refunding": (seller_id, "approve_refund", "")}
        if state not in steps:
            raise RuntimeError(f"Demo order {order_id} is in unexpected state {state!r}.")
        actor, action, note = steps[state]
        change_order(order_id, actor, action, note)
    raise RuntimeError(f"Demo order {order_id} could not reach {target!r}.")


def main():
    app = create_app()
    with app.app_context():
        newcomer = user("Demo New Student", "seed-new@campusconnect.test")
        seller = user("Demo Trusted Seller", "seed-seller@campusconnect.test")
        buyer = user("Demo Buyer", "seed-buyer@campusconnect.test")
        product(newcomer, "一元二手教材演示", "1.00", "like_new")
        completed_product = product(seller, "Demo completed textbook", "45.00", "good")
        refunded_product = product(seller, "Demo returned headphones", "25.00", "like_new")
        awaiting_product = product(seller, "Demo awaiting payment laptop", "30.00", "fair")
        completed_order = advance(completed_product, buyer, seller, "completed")
        advance(refunded_product, buyer, seller, "refunded")
        advance(awaiting_product, buyer, seller, "awaiting_payment")
        if not one("SELECT order_id FROM order_reviews WHERE order_id=%s", (completed_order,)):
            execute("INSERT INTO order_reviews (order_id,rating,comment) VALUES (%s,5,'Reliable campus handover')",
                    (completed_order,))
        credit = one("SELECT completed_sales,avg_rating,refunds,refund_rate FROM v_seller_credit WHERE seller_id=%s",
                     (seller,))
        assert credit["completed_sales"] == 1 and credit["refunds"] == 1 and credit["avg_rating"] == 5
    print("Named demo fixtures ready: a new student, one-unit listing, 5-star seller, refunded order and unpaid order.")
    print("Demo login emails: seed-new@campusconnect.test, seed-seller@campusconnect.test, seed-buyer@campusconnect.test")


if __name__ == "__main__":
    main()
