"""Chief-administrator account management and listing moderation."""
from flask import Blueprint, abort, flash, redirect, render_template, request, session, url_for
from pymysql.err import IntegrityError
from werkzeug.security import generate_password_hash

from .db import all_rows, execute, one, transaction
from .util import BusinessError, role_required

bp = Blueprint("admin", __name__, url_prefix="/admin")


@bp.get("/")
@role_required("moderator", "admin")
def home():
    counts = one("SELECT (SELECT COUNT(*) FROM users) AS users_count,"
                 "(SELECT COUNT(*) FROM products WHERE status='available') AS product_count,"
                 "(SELECT COUNT(*) FROM rides WHERE status='open' AND departure_time>NOW()) AS ride_count")
    recent = all_rows("SELECT a.*,u.username AS moderator FROM moderation_actions a JOIN users u ON u.user_id=a.moderator_id ORDER BY a.action_id DESC LIMIT 20")
    return render_template("admin/home.html", counts=counts, recent=recent)


@bp.get("/users")
@role_required("admin")
def users():
    query = request.args.get("q", "").strip()[:100]
    page = max(1, request.args.get("page", 1, type=int) or 1)
    page_size = 50
    if query:
        pattern = f"%{query}%"
        total = one("SELECT COUNT(*) AS n FROM users WHERE username LIKE %s OR email LIKE %s", (pattern, pattern))["n"]
        pages = max(1, (total + page_size - 1) // page_size)
        page = min(page, pages)
        rows = all_rows("SELECT u.user_id,u.username,u.email,u.role,u.created_at,l.location_name AS dormitory "
                        "FROM users u LEFT JOIN locations l ON l.location_id=u.dormitory_id "
                        "WHERE u.username LIKE %s OR u.email LIKE %s ORDER BY u.user_id DESC LIMIT %s OFFSET %s",
                        (pattern, pattern, page_size, (page - 1) * page_size))
    else:
        total = one("SELECT COUNT(*) AS n FROM users")["n"]
        pages = max(1, (total + page_size - 1) // page_size)
        page = min(page, pages)
        rows = all_rows("SELECT u.user_id,u.username,u.email,u.role,u.created_at,l.location_name AS dormitory "
                        "FROM users u LEFT JOIN locations l ON l.location_id=u.dormitory_id "
                        "ORDER BY u.user_id DESC LIMIT %s OFFSET %s", (page_size, (page - 1) * page_size))
    return render_template("admin/users.html", users=rows, query=query, page=page, pages=pages, total=total)


@bp.route("/users/<int:user_id>/edit", methods=["GET", "POST"])
@role_required("admin")
def edit_user(user_id):
    target = one("SELECT user_id,username,email,role,dormitory_id FROM users WHERE user_id=%s", (user_id,))
    if not target:
        abort(404)
    if target["role"] == "admin" and target["user_id"] != session["user_id"]:
        abort(403)
    if request.method == "POST":
        name = request.form.get("username", "").strip()
        email = request.form.get("email", "").strip().lower()
        dorm = request.form.get("dormitory_id") or None
        new_role = request.form.get("role", "user")
        password = request.form.get("new_password", "")
        try:
            if not 2 <= len(name) <= 60 or "@" not in email or len(email) > 255:
                raise BusinessError("Enter a valid name and email.")
            if target["user_id"] == session["user_id"]:
                new_role = "admin"  # The chief cannot demote themselves through the UI.
            elif new_role not in {"user", "moderator"}:
                raise BusinessError("Choose a valid account role.")
            if dorm and not one("SELECT location_id FROM locations WHERE location_id=%s AND location_type='dormitory'", (dorm,)):
                raise BusinessError("Choose a valid dormitory.")
            if password and len(password) < 12:
                raise BusinessError("New password must have at least 12 characters.")
            with transaction() as cur:
                cur.execute("SELECT role FROM users WHERE user_id=%s FOR UPDATE", (user_id,))
                current = cur.fetchone()
                if not current:
                    abort(404)
                if current["role"] == "admin" and user_id != session["user_id"]:
                    abort(403)
                if password:
                    cur.execute("UPDATE users SET username=%s,email=%s,dormitory_id=%s,role=%s,password_hash=%s WHERE user_id=%s",
                                (name, email, dorm, new_role, generate_password_hash(password), user_id))
                else:
                    cur.execute("UPDATE users SET username=%s,email=%s,dormitory_id=%s,role=%s WHERE user_id=%s",
                                (name, email, dorm, new_role, user_id))
            if user_id == session["user_id"]:
                session["username"] = name
            flash("Account updated.", "success")
            return redirect(url_for("admin.users"))
        except BusinessError as exc:
            flash(str(exc), "danger")
        except IntegrityError:
            flash("This email is already registered.", "danger")
    dorms = all_rows("SELECT location_id,location_name FROM locations WHERE location_type='dormitory' ORDER BY location_name")
    return render_template("admin/edit_user.html", target=target, dorms=dorms)


@bp.get("/categories")
@role_required("admin")
def categories():
    rows = all_rows("SELECT c.category_id,c.category_name,c.is_active,COUNT(p.product_id) AS product_count "
                    "FROM categories c LEFT JOIN products p ON p.category_id=c.category_id "
                    "GROUP BY c.category_id,c.category_name,c.is_active ORDER BY c.category_id")
    return render_template("admin/categories.html", categories=rows)


@bp.post("/categories/add")
@role_required("admin")
def add_category():
    name = request.form.get("name", "").strip()
    if not 1 <= len(name) <= 80:
        flash("Category name must be 1 to 80 characters.", "danger")
    else:
        try:
            execute("INSERT INTO categories (category_name) VALUES (%s)", (name,))
            flash("Category added.", "success")
        except IntegrityError:
            flash("This category already exists.", "danger")
    return redirect(url_for("admin.categories"))


@bp.post("/categories/<int:category_id>/rename")
@role_required("admin")
def rename_category(category_id):
    name = request.form.get("name", "").strip()
    if not 1 <= len(name) <= 80:
        flash("Category name must be 1 to 80 characters.", "danger")
    else:
        try:
            with transaction() as cur:
                cur.execute("UPDATE categories SET category_name=%s WHERE category_id=%s", (name, category_id))
                if cur.rowcount == 0:
                    abort(404)
            flash("Category renamed.", "success")
        except IntegrityError:
            flash("This category already exists.", "danger")
    return redirect(url_for("admin.categories"))


@bp.post("/categories/<int:category_id>/toggle")
@role_required("admin")
def toggle_category(category_id):
    with transaction() as cur:
        cur.execute("SELECT is_active FROM categories WHERE category_id=%s FOR UPDATE", (category_id,))
        row = cur.fetchone()
        if not row:
            abort(404)
        cur.execute("UPDATE categories SET is_active=%s WHERE category_id=%s", (0 if row["is_active"] else 1, category_id))
    flash("Category availability updated.", "success")
    return redirect(url_for("admin.categories"))


@bp.get("/listings")
@role_required("moderator", "admin")
def listings():
    query = request.args.get("q", "").strip()[:100]
    product_sql = ("SELECT p.product_id,p.title,p.status,u.username AS owner,"
                   "(SELECT a.action FROM moderation_actions a WHERE a.target_type='product' "
                   "AND a.target_id=p.product_id ORDER BY a.action_id DESC LIMIT 1) AS last_action "
                   "FROM products p JOIN users u ON u.user_id=p.seller_id")
    ride_sql = ("SELECT r.ride_id,r.status,r.departure_time,u.username AS owner,"
                "(SELECT a.action FROM moderation_actions a WHERE a.target_type='ride' "
                "AND a.target_id=r.ride_id ORDER BY a.action_id DESC LIMIT 1) AS last_action "
                "FROM rides r JOIN users u ON u.user_id=r.driver_id")
    if query.isdigit():
        products = all_rows(product_sql + " WHERE p.product_id=%s", (int(query),))
        rides = all_rows(ride_sql + " WHERE r.ride_id=%s", (int(query),))
    elif query:
        products = all_rows(product_sql + " WHERE p.title LIKE %s ORDER BY p.product_id DESC LIMIT 100", (f"%{query}%",))
        rides = []
    else:
        products = all_rows(product_sql + " ORDER BY p.product_id DESC LIMIT 100")
        rides = all_rows(ride_sql + " ORDER BY r.ride_id DESC LIMIT 100")
    return render_template("admin/listings.html", products=products, rides=rides, query=query)


def valid_reason():
    reason = request.form.get("reason", "").strip()
    if not 3 <= len(reason) <= 500:
        raise BusinessError("Give a reason of 3 to 500 characters.")
    return reason


@bp.post("/products/<int:product_id>/remove")
@role_required("moderator", "admin")
def remove_product(product_id):
    try:
        reason = valid_reason()
        with transaction() as cur:
            cur.execute("SELECT status FROM products WHERE product_id=%s FOR UPDATE", (product_id,))
            product = cur.fetchone()
            if not product:
                abort(404)
            if product["status"] not in {"available", "reserved"}:
                raise BusinessError("Only available or reserved products can be taken down.")
            if product["status"] == "reserved":
                cur.execute("SELECT order_id,status FROM orders WHERE active_product_id=%s FOR UPDATE", (product_id,))
                active = cur.fetchone()
                if not active or active["status"] not in {"requested", "awaiting_payment"}:
                    raise BusinessError("Paid orders must be resolved before takedown.")
                cur.execute("UPDATE orders SET status='cancelled',cancelled_at=NOW() WHERE order_id=%s", (active["order_id"],))
                cur.execute("INSERT INTO order_events (order_id,actor_id,action,from_status,to_status,note) "
                            "VALUES (%s,%s,'moderation_cancel',%s,'cancelled',%s)",
                            (active["order_id"], session["user_id"], active["status"], reason))
            cur.execute("UPDATE products SET status='removed' WHERE product_id=%s", (product_id,))
            cur.execute("INSERT INTO moderation_actions (moderator_id,target_type,target_id,action,reason) VALUES (%s,'product',%s,'take_down',%s)",
                        (session["user_id"], product_id, reason))
        flash("Product listing removed.", "success")
    except BusinessError as exc:
        flash(str(exc), "danger")
    return redirect(url_for("admin.listings"))


@bp.post("/rides/<int:ride_id>/remove")
@role_required("moderator", "admin")
def remove_ride(ride_id):
    try:
        reason = valid_reason()
        with transaction() as cur:
            cur.execute("SELECT status FROM rides WHERE ride_id=%s FOR UPDATE", (ride_id,))
            ride = cur.fetchone()
            if not ride:
                abort(404)
            if ride["status"] != "open":
                raise BusinessError("Only open rides can be removed.")
            cur.execute("UPDATE ride_bookings SET status='cancelled' WHERE ride_id=%s AND status='active'", (ride_id,))
            cur.execute("UPDATE rides SET status='cancelled',available_seats=total_seats WHERE ride_id=%s", (ride_id,))
            cur.execute("INSERT INTO moderation_actions (moderator_id,target_type,target_id,action,reason) VALUES (%s,'ride',%s,'take_down',%s)",
                        (session["user_id"], ride_id, reason))
        flash("Ride listing removed.", "success")
    except BusinessError as exc:
        flash(str(exc), "danger")
    return redirect(url_for("admin.listings"))


@bp.post("/products/<int:product_id>/restore")
@role_required("moderator", "admin")
def restore_product(product_id):
    try:
        reason = valid_reason()
        with transaction() as cur:
            cur.execute("SELECT status FROM products WHERE product_id=%s FOR UPDATE", (product_id,))
            product = cur.fetchone()
            if not product:
                abort(404)
            cur.execute("SELECT action FROM moderation_actions WHERE target_type='product' AND target_id=%s "
                        "ORDER BY action_id DESC LIMIT 1", (product_id,))
            latest = cur.fetchone()
            if product["status"] != "removed" or not latest or latest["action"] != "take_down":
                raise BusinessError("This product cannot be restored by a moderator.")
            cur.execute("UPDATE products SET status='available' WHERE product_id=%s", (product_id,))
            cur.execute("INSERT INTO moderation_actions (moderator_id,target_type,target_id,action,reason) "
                        "VALUES (%s,'product',%s,'restore',%s)", (session["user_id"], product_id, reason))
        flash("Product listing restored.", "success")
    except BusinessError as exc:
        flash(str(exc), "danger")
    return redirect(url_for("admin.listings"))


@bp.post("/rides/<int:ride_id>/restore")
@role_required("moderator", "admin")
def restore_ride(ride_id):
    try:
        reason = valid_reason()
        with transaction() as cur:
            cur.execute("SELECT status,departure_time FROM rides WHERE ride_id=%s FOR UPDATE", (ride_id,))
            ride = cur.fetchone()
            if not ride:
                abort(404)
            cur.execute("SELECT action FROM moderation_actions WHERE target_type='ride' AND target_id=%s "
                        "ORDER BY action_id DESC LIMIT 1", (ride_id,))
            latest = cur.fetchone()
            if ride["status"] != "cancelled" or not latest or latest["action"] != "take_down":
                raise BusinessError("This ride cannot be restored by a moderator.")
            cur.execute("SELECT departure_time>NOW() AS future FROM rides WHERE ride_id=%s", (ride_id,))
            if not cur.fetchone()["future"]:
                raise BusinessError("Past rides cannot be restored.")
            cur.execute("UPDATE rides SET status='open',available_seats=total_seats WHERE ride_id=%s", (ride_id,))
            cur.execute("INSERT INTO moderation_actions (moderator_id,target_type,target_id,action,reason) "
                        "VALUES (%s,'ride',%s,'restore',%s)", (session["user_id"], ride_id, reason))
        flash("Ride listing restored. Previous bookings remain cancelled.", "success")
    except BusinessError as exc:
        flash(str(exc), "danger")
    return redirect(url_for("admin.listings"))
