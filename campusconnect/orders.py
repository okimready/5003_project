"""Marketplace order state machine and atomic virtual-credit transfers."""
from flask import Blueprint, abort, flash, redirect, render_template, request, session, url_for
from pymysql.err import IntegrityError

from .db import all_rows, one, transaction
from .util import BusinessError, login_required
from .wallet import change_balance, lock_wallets

bp = Blueprint("orders", __name__, url_prefix="/orders")


def event(cur, order_id, actor_id, action, old_status, new_status, note=""):
    cur.execute("INSERT INTO order_events (order_id,actor_id,action,from_status,to_status,note) "
                "VALUES (%s,%s,%s,%s,%s,%s)",
                (order_id, actor_id, action, old_status, new_status, note or None))


def change_order(order_id, actor_id, action, note=""):
    if action not in {"accept", "reject", "pay", "handoff", "confirm", "cancel",
                      "request_refund", "approve_refund"}:
        abort(404)
    reference = one("SELECT product_id FROM orders WHERE order_id=%s", (order_id,))
    if not reference:
        abort(404)
    product_id = reference["product_id"]
    with transaction() as cur:
        # Every order transition uses product -> order -> wallets (ascending user ID).
        cur.execute("SELECT seller_id,status FROM products WHERE product_id=%s FOR UPDATE", (product_id,))
        product = cur.fetchone()
        cur.execute("SELECT buyer_id,status,transaction_price,paid_at,completed_at FROM orders WHERE order_id=%s FOR UPDATE", (order_id,))
        order = cur.fetchone()
        if not product or not order:
            abort(404)
        buyer_id, seller_id = order["buyer_id"], product["seller_id"]
        buyer, seller = actor_id == buyer_id, actor_id == seller_id
        if not (buyer or seller):
            abort(403)
        old = order["status"]
        amount = order["transaction_price"]
        if action == "accept":
            if not seller or old != "requested" or product["status"] != "reserved":
                raise BusinessError("This request cannot be accepted.")
            new = "awaiting_payment"
            cur.execute("UPDATE orders SET status=%s,accepted_at=NOW() WHERE order_id=%s", (new, order_id))
        elif action == "reject":
            if not seller or old != "requested" or product["status"] != "reserved":
                raise BusinessError("This request cannot be declined.")
            new = "rejected"
            cur.execute("UPDATE orders SET status=%s,cancelled_at=NOW() WHERE order_id=%s", (new, order_id))
            cur.execute("UPDATE products SET status='available' WHERE product_id=%s", (product_id,))
        elif action == "pay":
            if not buyer or old != "awaiting_payment" or product["status"] != "reserved":
                raise BusinessError("This order is not ready for payment.")
            wallets = lock_wallets(cur, [buyer_id])
            change_balance(cur, wallets, buyer_id, "available", -amount, "payment_hold", order_id)
            change_balance(cur, wallets, buyer_id, "held", amount, "payment_hold", order_id)
            new = "awaiting_handoff"
            cur.execute("UPDATE orders SET status=%s,paid_at=NOW() WHERE order_id=%s", (new, order_id))
        elif action == "handoff":
            if not seller or old != "awaiting_handoff" or product["status"] != "reserved":
                raise BusinessError("This item cannot be marked as handed over.")
            new = "awaiting_confirmation"
            cur.execute("UPDATE orders SET status=%s,handed_off_at=NOW() WHERE order_id=%s", (new, order_id))
        elif action == "confirm":
            if not buyer or old != "awaiting_confirmation" or product["status"] != "reserved":
                raise BusinessError("This order cannot be confirmed yet.")
            wallets = lock_wallets(cur, [buyer_id, seller_id])
            change_balance(cur, wallets, buyer_id, "held", -amount, "settlement", order_id)
            change_balance(cur, wallets, seller_id, "available", amount, "settlement", order_id)
            new = "completed"
            cur.execute("UPDATE orders SET status=%s,completed_at=NOW() WHERE order_id=%s", (new, order_id))
            cur.execute("UPDATE products SET status='sold' WHERE product_id=%s", (product_id,))
        elif action == "cancel":
            if old not in {"requested", "awaiting_payment", "awaiting_handoff"} or product["status"] != "reserved":
                raise BusinessError("After handover, use the return and refund process.")
            if old == "awaiting_handoff":
                wallets = lock_wallets(cur, [buyer_id])
                change_balance(cur, wallets, buyer_id, "held", -amount, "hold_release", order_id)
                change_balance(cur, wallets, buyer_id, "available", amount, "hold_release", order_id)
                new = "refunded"
                cur.execute("UPDATE orders SET status=%s,cancelled_at=NOW(),refunded_at=NOW() WHERE order_id=%s",
                            (new, order_id))
            else:
                new = "cancelled"
                cur.execute("UPDATE orders SET status=%s,cancelled_at=NOW() WHERE order_id=%s", (new, order_id))
            cur.execute("UPDATE products SET status='available' WHERE product_id=%s", (product_id,))
        elif action == "request_refund":
            if not ((old == "awaiting_confirmation" and product["status"] == "reserved") or
                    (old == "completed" and product["status"] == "sold" and order["paid_at"] is not None)):
                raise BusinessError("A return can be requested only after handover on a wallet-backed order.")
            if not 3 <= len(note.strip()) <= 500:
                raise BusinessError("Give a return reason of 3 to 500 characters.")
            new = "refunding"
            cur.execute("UPDATE orders SET status=%s,refund_requested_at=NOW() WHERE order_id=%s", (new, order_id))
        else:
            if not seller or old != "refunding" or product["status"] not in {"reserved", "sold"}:
                raise BusinessError("This return cannot be confirmed.")
            if order["completed_at"] is not None:
                if product["status"] != "sold":
                    raise BusinessError("This return cannot be confirmed.")
                wallets = lock_wallets(cur, [buyer_id, seller_id])
                change_balance(cur, wallets, seller_id, "available", -amount, "refund", order_id)
                change_balance(cur, wallets, buyer_id, "available", amount, "refund", order_id)
            else:
                if product["status"] != "reserved":
                    raise BusinessError("This return cannot be confirmed.")
                wallets = lock_wallets(cur, [buyer_id])
                change_balance(cur, wallets, buyer_id, "held", -amount, "refund", order_id)
                change_balance(cur, wallets, buyer_id, "available", amount, "refund", order_id)
            new = "refunded"
            cur.execute("UPDATE orders SET status=%s,refunded_at=NOW() WHERE order_id=%s", (new, order_id))
            cur.execute("UPDATE products SET status='available' WHERE product_id=%s", (product_id,))
        event(cur, order_id, actor_id, action, old, new, note.strip()[:500])
    return product_id


@bp.get("/<int:order_id>")
@login_required
def detail(order_id):
    order = one("SELECT o.*,p.title,p.seller_id,b.username AS buyer,s.username AS seller "
                "FROM orders o JOIN products p ON p.product_id=o.product_id "
                "JOIN users b ON b.user_id=o.buyer_id JOIN users s ON s.user_id=p.seller_id "
                "WHERE o.order_id=%s", (order_id,))
    if not order:
        abort(404)
    if session["user_id"] not in {order["buyer_id"], order["seller_id"]}:
        abort(403)
    events = all_rows("SELECT e.*,u.username AS actor FROM order_events e "
                      "LEFT JOIN users u ON u.user_id=e.actor_id WHERE e.order_id=%s ORDER BY e.event_id",
                      (order_id,))
    review = one("SELECT rating,comment FROM order_reviews WHERE order_id=%s", (order_id,))
    wallet = one("SELECT available_balance,held_balance FROM wallet_accounts WHERE user_id=%s",
                 (session["user_id"],)) if session["user_id"] == order["buyer_id"] else None
    return render_template("orders/detail.html", order=order, events=events, review=review, wallet=wallet)


@bp.post("/<int:order_id>/<action>")
@login_required
def update(order_id, action):
    try:
        change_order(order_id, session["user_id"], action, request.form.get("reason", ""))
        flash({"accept": "Order accepted. Buyer can pay with demo credits.",
               "reject": "Request declined. Item is available again.",
               "pay": "Demo credits held. Awaiting handover.",
               "handoff": "Handover recorded. Awaiting buyer confirmation.",
               "confirm": "Order completed. Seller received demo credits.",
               "cancel": "Order cancelled and item relisted; held credits were returned if needed.",
               "request_refund": "Return requested. Seller must confirm the item is back.",
               "approve_refund": "Return confirmed. Demo credits refunded and item relisted."}[action], "success")
    except BusinessError as exc:
        flash(str(exc), "danger")
    return redirect(url_for("orders.detail", order_id=order_id))


@bp.post("/<int:order_id>/review")
@login_required
def review(order_id):
    try:
        rating = int(request.form.get("rating", ""))
        comment = request.form.get("comment", "").strip()
        if rating not in range(1, 6) or len(comment) > 500:
            raise BusinessError("Choose 1 to 5 stars and a comment up to 500 characters.")
        with transaction() as cur:
            cur.execute("SELECT buyer_id,status FROM orders WHERE order_id=%s FOR UPDATE", (order_id,))
            order = cur.fetchone()
            if not order:
                abort(404)
            if order["buyer_id"] != session["user_id"]:
                abort(403)
            if order["status"] != "completed":
                raise BusinessError("Only completed orders can be reviewed.")
            cur.execute("INSERT INTO order_reviews (order_id,rating,comment) VALUES (%s,%s,%s)",
                        (order_id, rating, comment))
        flash("Review saved.", "success")
    except ValueError:
        flash("Choose a rating from 1 to 5.", "danger")
    except IntegrityError:
        flash("This order has already been reviewed.", "danger")
    except BusinessError as exc:
        flash(str(exc), "danger")
    return redirect(url_for("orders.detail", order_id=order_id))
