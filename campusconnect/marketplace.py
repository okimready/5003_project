from decimal import Decimal, InvalidOperation

from flask import Blueprint, abort, flash, redirect, render_template, request, session, url_for

from .db import all_rows, execute, one, transaction
from .images import cleanup_paths, prepare_images, store_images, upload_directory
from .util import BusinessError, login_required, owned_or_404, positive_money

bp = Blueprint("market", __name__, url_prefix="/market")
CONDITIONS = {"new", "like_new", "good", "fair"}


def optional_price(value):
    if not value:
        return None
    try:
        amount = Decimal(value)
        return amount if amount.is_finite() and 0 <= amount <= 99999999 else None
    except (InvalidOperation, TypeError):
        return None


def listing_fields():
    condition = request.form.get("item_condition", "good")
    pickup = request.form.get("pickup_location_id", type=int)
    if condition not in CONDITIONS:
        raise BusinessError("Choose a valid item condition.")
    if pickup and not one("SELECT location_id FROM locations WHERE location_id=%s", (pickup,)):
        raise BusinessError("Choose a valid pickup location.")
    return condition, pickup


@bp.get("/")
def index():
    category = request.args.get("category", type=int)
    maximum = optional_price(request.args.get("max_price"))
    minimum = optional_price(request.args.get("min_price"))
    condition = request.args.get("condition", "")
    pickup = request.args.get("pickup", type=int)
    sorting = request.args.get("sort", "newest")
    keyword = request.args.get("q", "").strip()[:100]
    where = ["p.status='available'"]
    args = []
    if category:
        where.append("p.category_id=%s")
        args.append(category)
    if maximum is not None:
        where.append("p.price<=%s")
        args.append(maximum)
    if minimum is not None:
        where.append("p.price>=%s")
        args.append(minimum)
    if condition in CONDITIONS:
        where.append("p.item_condition=%s")
        args.append(condition)
    if pickup:
        where.append("p.pickup_location_id=%s")
        args.append(pickup)
    if keyword:
        where.append("p.title LIKE %s")
        args.append(f"%{keyword}%")
    order_by = {"newest": "p.created_at DESC,p.product_id DESC",
                "price_asc": "p.price ASC,p.product_id DESC",
                "price_desc": "p.price DESC,p.product_id DESC"}.get(sorting, "p.created_at DESC,p.product_id DESC")
    products = all_rows("SELECT p.*,c.category_name,u.username AS seller,l.location_name AS pickup_location,"
                        "(SELECT i.filename FROM product_images i WHERE i.product_id=p.product_id ORDER BY i.position LIMIT 1) AS cover_image "
                        "FROM products p JOIN categories c ON c.category_id=p.category_id "
                        "JOIN users u ON u.user_id=p.seller_id LEFT JOIN locations l ON l.location_id=p.pickup_location_id WHERE "
                        + " AND ".join(where) + " ORDER BY " + order_by + " LIMIT 100", args)
    return render_template("market/index.html", products=products,
                           categories=all_rows("SELECT * FROM categories WHERE is_active=1 ORDER BY category_name"),
                           locations=all_rows("SELECT location_id,location_name FROM locations ORDER BY location_name"))


@bp.route("/new", methods=["GET", "POST"])
@login_required
def create():
    if request.method == "POST":
        try:
            title = request.form.get("title", "").strip()
            category = request.form.get("category_id", type=int)
            if not (3 <= len(title) <= 150) or not one("SELECT category_id FROM categories WHERE category_id=%s AND is_active=1", (category,)):
                raise BusinessError("Enter a title and choose a category.")
            price = positive_money(request.form.get("price"))
            condition, pickup = listing_fields()
            photos = prepare_images(request.files.getlist("images"))
            written = []
            try:
                with transaction() as cur:
                    cur.execute("INSERT INTO products (seller_id,category_id,title,description,price,item_condition,pickup_location_id) "
                                "VALUES (%s,%s,%s,%s,%s,%s,%s)",
                                (session["user_id"], category, title, request.form.get("description", "").strip()[:3000], price, condition, pickup))
                    product_id = cur.lastrowid
                    store_images(cur, product_id, photos, [], written)
            except Exception:
                cleanup_paths(written)
                raise
            return redirect(url_for("market.detail", product_id=product_id))
        except BusinessError as exc:
            flash(str(exc), "danger")
    return render_template("market/form.html", product=None, images=[],
                           categories=all_rows("SELECT * FROM categories WHERE is_active=1 ORDER BY category_name"),
                           locations=all_rows("SELECT location_id,location_name FROM locations ORDER BY location_name"))


@bp.get("/<int:product_id>")
def detail(product_id):
    product = one("SELECT p.*,c.category_name,u.username AS seller,l.location_name AS pickup_location,"
                  "o.buyer_id,o.order_id,o.status AS order_status "
                  "FROM products p JOIN categories c ON c.category_id=p.category_id "
                  "JOIN users u ON u.user_id=p.seller_id LEFT JOIN locations l ON l.location_id=p.pickup_location_id "
                  "LEFT JOIN orders o ON o.active_product_id=p.product_id WHERE p.product_id=%s", (product_id,))
    if not product:
        abort(404)
    images = all_rows("SELECT image_id,filename FROM product_images WHERE product_id=%s ORDER BY position", (product_id,))
    seller_credit = one("SELECT completed_sales,avg_rating,refund_rate FROM v_seller_credit WHERE seller_id=%s",
                        (product["seller_id"],))
    return render_template("market/detail.html", product=product, images=images, seller_credit=seller_credit)


@bp.route("/<int:product_id>/edit", methods=["GET", "POST"])
@login_required
def edit(product_id):
    product = one("SELECT * FROM products WHERE product_id=%s", (product_id,))
    owned_or_404(product, "seller_id")
    if product["status"] != "available":
        abort(409)
    if request.method == "POST":
        try:
            title = request.form.get("title", "").strip()
            category = request.form.get("category_id", type=int)
            if not (3 <= len(title) <= 150) or not one("SELECT category_id FROM categories WHERE category_id=%s AND (is_active=1 OR category_id=%s)", (category, product["category_id"])):
                raise BusinessError("Enter a title and choose a category.")
            price = positive_money(request.form.get("price"))
            condition, pickup = listing_fields()
            photos = prepare_images(request.files.getlist("images"))
            written = []
            try:
                with transaction() as cur:
                    cur.execute("SELECT seller_id,status FROM products WHERE product_id=%s FOR UPDATE", (product_id,))
                    locked = cur.fetchone()
                    owned_or_404(locked, "seller_id")
                    if locked["status"] != "available":
                        raise BusinessError("This item is no longer available.")
                    cur.execute("SELECT position FROM product_images WHERE product_id=%s ORDER BY position", (product_id,))
                    positions = [row["position"] for row in cur.fetchall()]
                    cur.execute("UPDATE products SET title=%s,category_id=%s,description=%s,price=%s,item_condition=%s,pickup_location_id=%s WHERE product_id=%s",
                                (title, category, request.form.get("description", "").strip()[:3000], price, condition, pickup, product_id))
                    store_images(cur, product_id, photos, positions, written)
            except Exception:
                cleanup_paths(written)
                raise
            return redirect(url_for("market.detail", product_id=product_id))
        except BusinessError as exc:
            flash(str(exc), "danger")
    images = all_rows("SELECT image_id,filename FROM product_images WHERE product_id=%s ORDER BY position", (product_id,))
    return render_template("market/form.html", product=product, images=images,
                           categories=all_rows("SELECT * FROM categories WHERE is_active=1 OR category_id=%s ORDER BY category_name", (product["category_id"],)),
                           locations=all_rows("SELECT location_id,location_name FROM locations ORDER BY location_name"))


@bp.post("/<int:product_id>/images/<int:image_id>/delete")
@login_required
def delete_image(product_id, image_id):
    with transaction() as cur:
        cur.execute("SELECT i.filename,p.seller_id,p.status FROM product_images i JOIN products p ON p.product_id=i.product_id WHERE i.image_id=%s AND i.product_id=%s FOR UPDATE", (image_id, product_id))
        image = cur.fetchone()
        owned_or_404(image, "seller_id")
        if image["status"] != "available":
            abort(409)
        cur.execute("DELETE FROM product_images WHERE image_id=%s", (image_id,))
    folder = upload_directory().resolve()
    path = (folder / image["filename"]).resolve()
    if path.parent == folder:
        path.unlink(missing_ok=True)
    return redirect(url_for("market.edit", product_id=product_id))


@bp.post("/<int:product_id>/remove")
@login_required
def remove(product_id):
    product = one("SELECT seller_id FROM products WHERE product_id=%s", (product_id,))
    owned_or_404(product, "seller_id")
    execute("UPDATE products SET status='removed' WHERE product_id=%s AND seller_id=%s AND status='available'", (product_id, session["user_id"]))
    return redirect(url_for("auth.profile"))


def request_purchase(product_id, buyer_id):
    with transaction() as cur:
        cur.execute("SELECT seller_id,price,status FROM products WHERE product_id=%s FOR UPDATE", (product_id,))
        product = cur.fetchone()
        if not product or product["status"] != "available":
            raise BusinessError("This item is no longer available.")
        if product["seller_id"] == buyer_id:
            raise BusinessError("You cannot buy your own item.")
        cur.execute("INSERT INTO orders (product_id,buyer_id,transaction_price,status) VALUES (%s,%s,%s,'requested')",
                    (product_id, buyer_id, product["price"]))
        order_id = cur.lastrowid
        cur.execute("UPDATE products SET status='reserved' WHERE product_id=%s", (product_id,))
        cur.execute("INSERT INTO order_events (order_id,actor_id,action,from_status,to_status) "
                    "VALUES (%s,%s,'request',NULL,'requested')", (order_id, buyer_id))


@bp.post("/<int:product_id>/buy")
@login_required
def buy(product_id):
    try:
        request_purchase(product_id, session["user_id"])
        flash("Purchase request sent to the seller.", "success")
    except BusinessError as exc:
        flash(str(exc), "danger")
    return redirect(url_for("market.detail", product_id=product_id))
