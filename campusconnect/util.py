from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from functools import wraps

from flask import abort, flash, redirect, session, url_for


class BusinessError(ValueError):
    pass


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get("user_id"):
            flash("Please log in first.", "warning")
            return redirect(url_for("auth.login"))
        return view(*args, **kwargs)
    return wrapped


def role_required(*allowed_roles):
    """Read the current role from MySQL so demotions take effect immediately."""
    def decorate(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            if not session.get("user_id"):
                return redirect(url_for("auth.login"))
            from .db import one
            user = one("SELECT role FROM users WHERE user_id=%s", (session["user_id"],))
            if not user or user["role"] not in allowed_roles:
                abort(403)
            return view(*args, **kwargs)
        return wrapped
    return decorate


def positive_money(value):
    try:
        number = Decimal(str(value))
        if not number.is_finite() or number <= 0 or number > Decimal("99999999.99"):
            raise ValueError
        number = number.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        if number <= 0:
            raise ValueError
        return number
    except (InvalidOperation, ValueError, TypeError):
        raise BusinessError("Enter a valid positive price.")


def owned_or_404(row, owner_field):
    if row is None:
        abort(404)
    if row[owner_field] != session["user_id"]:
        abort(403)
