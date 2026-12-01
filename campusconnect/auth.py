from flask import Blueprint, flash, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

from .db import all_rows, execute, one, transaction
from .util import login_required
from .wallet import create_wallet

bp = Blueprint("auth", __name__, url_prefix="/auth")


@bp.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name = request.form.get("username", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        dorm = request.form.get("dormitory_id") or None
        if not (2 <= len(name) <= 60 and "@" in email and len(email) <= 255 and len(password) >= 8):
            flash("Use a name of 2–60 characters, valid email and password of at least 8 characters.", "danger")
        elif one("SELECT user_id FROM users WHERE email=%s", (email,)):
            flash("This email is already registered.", "danger")
        elif dorm and not one("SELECT location_id FROM locations WHERE location_id=%s AND location_type='dormitory'", (dorm,)):
            flash("Choose a valid dormitory.", "danger")
        else:
            with transaction() as cur:
                cur.execute("INSERT INTO users (username,email,password_hash,dormitory_id) VALUES (%s,%s,%s,%s)",
                            (name, email, generate_password_hash(password), dorm))
                user_id = cur.lastrowid
                create_wallet(cur, user_id)
            lang = session.get("lang", "en")
            session.clear()
            session["lang"] = lang
            session["user_id"] = user_id
            session["username"] = name
            session["role"] = "user"
            return redirect(url_for("dashboard.home"))
    dorms = all_rows("SELECT location_id,location_name FROM locations WHERE location_type='dormitory' ORDER BY location_name")
    return render_template("auth/register.html", dorms=dorms)


@bp.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        user = one("SELECT user_id,username,password_hash,role FROM users WHERE email=%s", (email,))
        if not user or not check_password_hash(user["password_hash"], request.form.get("password", "")):
            flash("Email or password is incorrect.", "danger")
        else:
            lang = session.get("lang", "en")
            session.clear()
            session["lang"] = lang
            session["user_id"] = user["user_id"]
            session["username"] = user["username"]
            session["role"] = user["role"]
            return redirect(url_for("dashboard.home"))
    return render_template("auth/login.html")


@bp.post("/logout")
@login_required
def logout():
    lang = session.get("lang", "en")
    session.clear()
    session["lang"] = lang
    return redirect(url_for("dashboard.home"))


@bp.route("/profile", methods=["GET", "POST"])
@login_required
def profile():
    user_id = session["user_id"]
    if request.method == "POST":
        name = request.form.get("username", "").strip()
        dorm = request.form.get("dormitory_id") or None
        if not 2 <= len(name) <= 60:
            flash("Name must be 2–60 characters.", "danger")
        elif dorm and not one("SELECT location_id FROM locations WHERE location_id=%s AND location_type='dormitory'", (dorm,)):
            flash("Choose a valid dormitory.", "danger")
        else:
            execute("UPDATE users SET username=%s,dormitory_id=%s WHERE user_id=%s", (name, dorm, user_id))
            session["username"] = name
            flash("Profile updated.", "success")
    user = one("SELECT u.*,l.location_name AS dormitory FROM users u LEFT JOIN locations l ON l.location_id=u.dormitory_id WHERE u.user_id=%s", (user_id,))
    session["role"] = user["role"]
    dorms = all_rows("SELECT location_id,location_name FROM locations WHERE location_type='dormitory' ORDER BY location_name")
    products = all_rows("SELECT product_id,title,status FROM products WHERE seller_id=%s ORDER BY created_at DESC", (user_id,))
    purchases = all_rows("SELECT o.order_id,o.status,o.transaction_price,o.created_at,p.product_id,p.title,s.username AS seller_name FROM orders o JOIN products p ON p.product_id=o.product_id JOIN users s ON s.user_id=p.seller_id WHERE o.buyer_id=%s ORDER BY o.created_at DESC,o.order_id DESC", (user_id,))
    sales = all_rows("SELECT o.order_id,o.status,o.transaction_price,o.created_at,p.product_id,p.title,b.username AS buyer_name FROM orders o JOIN products p ON p.product_id=o.product_id JOIN users b ON b.user_id=o.buyer_id WHERE p.seller_id=%s ORDER BY o.created_at DESC,o.order_id DESC", (user_id,))
    bookings = all_rows("SELECT b.booking_id,b.status,b.booking_price,r.departure_time,lo.location_name AS origin,ld.location_name AS destination FROM ride_bookings b JOIN rides r ON r.ride_id=b.ride_id JOIN locations lo ON lo.location_id=r.origin_id JOIN locations ld ON ld.location_id=r.destination_id WHERE b.passenger_id=%s ORDER BY r.departure_time DESC", (user_id,))
    offered = all_rows("SELECT r.ride_id,r.status,r.departure_time,lo.location_name AS origin,ld.location_name AS destination FROM rides r JOIN locations lo ON lo.location_id=r.origin_id JOIN locations ld ON ld.location_id=r.destination_id WHERE r.driver_id=%s ORDER BY r.departure_time DESC", (user_id,))
    conversations = one("SELECT COUNT(*) AS n FROM conversations WHERE starter_id=%s OR owner_id=%s", (user_id, user_id))["n"]
    return render_template("auth/profile.html", user=user, dorms=dorms, products=products, purchases=purchases, sales=sales, bookings=bookings, offered=offered, conversations=conversations)
