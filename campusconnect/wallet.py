"""Virtual course-demo credits. No real payment or withdrawal is supported."""
from decimal import Decimal

from flask import Blueprint, flash, redirect, render_template, request, session, url_for

from .db import all_rows, one, transaction
from .util import BusinessError, login_required, positive_money

bp = Blueprint("wallet", __name__, url_prefix="/wallet")
INITIAL_CREDIT = Decimal("500.00")
MAX_TOP_UP = Decimal("1000.00")


def create_wallet(cur, user_id):
    cur.execute("INSERT INTO wallet_accounts (user_id,available_balance) VALUES (%s,%s)",
                (user_id, INITIAL_CREDIT))
    cur.execute("INSERT INTO wallet_entries (user_id,event_type,bucket,amount_delta,balance_after) "
                "VALUES (%s,'initial','available',%s,%s)", (user_id, INITIAL_CREDIT, INITIAL_CREDIT))


def lock_wallets(cur, user_ids):
    """Lock in ID order to avoid cycles in buyer/seller transfers."""
    rows = {}
    for user_id in sorted(set(user_ids)):
        cur.execute("SELECT user_id,available_balance,held_balance FROM wallet_accounts "
                    "WHERE user_id=%s FOR UPDATE", (user_id,))
        row = cur.fetchone()
        if not row:
            raise BusinessError("Wallet account is missing.")
        rows[user_id] = row
    return rows


def change_balance(cur, wallets, user_id, bucket, delta, event_type, order_id=None):
    if bucket not in {"available", "held"}:
        raise ValueError("Unknown wallet bucket")
    row = wallets[user_id]
    column = "available_balance" if bucket == "available" else "held_balance"
    result = row[column] + Decimal(delta)
    if result < 0:
        raise BusinessError("Insufficient demo credits.")
    if result > Decimal("9999999999.99"):
        raise BusinessError("Demo credit balance limit reached.")
    cur.execute(f"UPDATE wallet_accounts SET {column}=%s WHERE user_id=%s", (result, user_id))
    cur.execute("INSERT INTO wallet_entries (user_id,order_id,event_type,bucket,amount_delta,balance_after) "
                "VALUES (%s,%s,%s,%s,%s,%s)", (user_id, order_id, event_type, bucket, delta, result))
    row[column] = result


@bp.get("/")
@login_required
def index():
    account = one("SELECT available_balance,held_balance FROM wallet_accounts WHERE user_id=%s",
                  (session["user_id"],))
    entries = all_rows("SELECT entry_id,order_id,event_type,bucket,amount_delta,balance_after,created_at "
                       "FROM wallet_entries WHERE user_id=%s ORDER BY entry_id DESC LIMIT 100",
                       (session["user_id"],))
    return render_template("wallet/index.html", account=account, entries=entries)


@bp.post("/top-up")
@login_required
def top_up():
    try:
        amount = positive_money(request.form.get("amount"))
        if amount > MAX_TOP_UP:
            raise BusinessError("One demo top-up cannot exceed 1000 credits.")
        with transaction() as cur:
            wallets = lock_wallets(cur, [session["user_id"]])
            change_balance(cur, wallets, session["user_id"], "available", amount, "top_up")
        flash("Demo credits added. No real payment was made.", "success")
    except BusinessError as exc:
        flash(str(exc), "danger")
    return redirect(url_for("wallet.index"))
