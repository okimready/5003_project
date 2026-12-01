"""Exercise chief/moderator boundaries and the staged transaction on local MySQL."""
from datetime import datetime, timedelta
from pathlib import Path
from uuid import uuid4

from campusconnect import create_app
from campusconnect.db import one
from scripts.smoke_live import csrf


def post(client, path, **fields):
    return client.post(path, data={"csrf_token": csrf(client), **fields})


def register(client, name, email):
    response = post(client, "/auth/register", username=name, email=email,
                    password="LocalTestPassword123!", role="admin")
    assert response.status_code == 302, response.text


def main():
    app = create_app({"TESTING": True})
    chief, moderator, seller, buyer, outsider = (app.test_client() for _ in range(5))
    credentials = dict(line.strip().split(": ", 1) for line in
                       Path(".local_mysql/chief_admin_login.txt").read_text(encoding="utf-8").splitlines())
    assert post(chief, "/auth/login", email=credentials["Email"],
                password=credentials["Password"]).status_code == 302
    suffix = uuid4().hex[:10]
    register(moderator, "Mod " + suffix, f"mod-{suffix}@example.test")
    register(seller, "Seller " + suffix, f"seller-{suffix}@example.test")
    register(buyer, "Buyer " + suffix, f"buyer-{suffix}@example.test")
    register(outsider, "Other " + suffix, f"other-{suffix}@example.test")
    with app.app_context():
        mod_id = one("SELECT user_id,role FROM users WHERE email=%s", (f"mod-{suffix}@example.test",))
        assert mod_id["role"] == "user"  # Public registration cannot choose a privileged role.
        mod_id = mod_id["user_id"]
    assert moderator.get("/admin/").status_code == 403
    assert chief.get("/admin/").status_code == 200
    assert chief.get("/admin/users").status_code == 200
    promoted = post(chief, f"/admin/users/{mod_id}/edit", username="Mod " + suffix,
                    email=f"mod-{suffix}@example.test", role="moderator")
    assert promoted.status_code == 302
    assert "Open administration" in moderator.get("/auth/profile").text
    assert chief.get(f"/admin/users/{mod_id}/edit").status_code == 200
    assert chief.get("/admin/categories").status_code == 200
    assert moderator.get("/admin/listings").status_code == 200
    assert moderator.get("/admin/users").status_code == 403
    assert moderator.get("/admin/categories").status_code == 403

    category = "Audit " + suffix
    assert post(chief, "/admin/categories/add", name=category).status_code == 302
    with app.app_context():
        category_id = one("SELECT category_id FROM categories WHERE category_name=%s", (category,))["category_id"]
    assert post(chief, f"/admin/categories/{category_id}/rename", name=category + " renamed").status_code == 302
    assert post(chief, f"/admin/categories/{category_id}/toggle").status_code == 302
    with app.app_context():
        assert one("SELECT is_active FROM categories WHERE category_id=%s", (category_id,))["is_active"] == 0

    created = post(seller, "/market/new", title="Order test " + suffix,
                   category_id="1", price="23.50", description="Local integration check")
    product_id = int(created.location.rstrip("/").split("/")[-1])
    assert post(buyer, f"/market/{product_id}/buy").status_code == 302
    with app.app_context():
        order_id = one("SELECT order_id,status FROM orders WHERE active_product_id=%s", (product_id,))
        assert order_id["status"] == "requested"
        order_id = order_id["order_id"]
    assert post(outsider, f"/orders/{order_id}/accept").status_code == 403
    assert post(seller, f"/orders/{order_id}/accept").status_code == 302
    assert post(seller, f"/orders/{order_id}/confirm").status_code == 302
    with app.app_context():
        assert one("SELECT status FROM products WHERE product_id=%s", (product_id,))["status"] == "reserved"
    assert post(buyer, f"/orders/{order_id}/pay").status_code == 302
    assert post(moderator, f"/admin/products/{product_id}/remove", reason="Needs review").status_code == 302
    with app.app_context():
        assert one("SELECT status FROM products WHERE product_id=%s", (product_id,))["status"] == "reserved"
    assert post(seller, f"/orders/{order_id}/handoff").status_code == 302
    assert post(buyer, f"/orders/{order_id}/confirm").status_code == 302
    with app.app_context():
        assert one("SELECT status FROM products WHERE product_id=%s", (product_id,))["status"] == "sold"
    assert post(seller, f"/orders/{order_id}/cancel").status_code == 302
    with app.app_context():
        assert one("SELECT status FROM products WHERE product_id=%s", (product_id,))["status"] == "sold"
    created = post(seller, "/market/new", title="Moderation test " + suffix,
                   category_id="1", price="23.50", description="Local integration check")
    product_id = int(created.location.rstrip("/").split("/")[-1])
    assert post(buyer, f"/market/{product_id}/buy").status_code == 302
    with app.app_context():
        new_order = one("SELECT order_id FROM orders WHERE active_product_id=%s", (product_id,))["order_id"]
    assert post(buyer, f"/orders/{new_order}/cancel").status_code == 302
    with app.app_context():
        assert one("SELECT status FROM products WHERE product_id=%s", (product_id,))["status"] == "available"
    assert post(outsider, f"/market/{product_id}/buy").status_code == 302
    assert post(moderator, f"/admin/products/{product_id}/remove", reason="Integration audit").status_code == 302
    with app.app_context():
        product = one("SELECT status FROM products WHERE product_id=%s", (product_id,))
        pending = one("SELECT status FROM orders WHERE product_id=%s ORDER BY order_id DESC LIMIT 1", (product_id,))
        assert product["status"] == "removed" and pending["status"] == "cancelled"
    assert post(moderator, f"/admin/products/{product_id}/restore", reason="Audit resolved").status_code == 302
    with app.app_context():
        assert one("SELECT status FROM products WHERE product_id=%s", (product_id,))["status"] == "available"
    assert post(moderator, f"/admin/products/{product_id}/remove", reason="Further audit").status_code == 302
    assert post(outsider, f"/market/{product_id}/buy").status_code == 302
    with app.app_context():
        assert one("SELECT status FROM products WHERE product_id=%s", (product_id,))["status"] == "removed"

    ride = post(seller, "/rides/new", origin_id="1", destination_id="3",
                departure_time=(datetime.now() + timedelta(days=3)).strftime("%Y-%m-%dT%H:%M"),
                total_seats="2", price_per_seat="5")
    ride_id = int(ride.location.rstrip("/").split("/")[-1])
    assert post(buyer, f"/rides/{ride_id}/book").status_code == 302
    assert post(moderator, f"/admin/rides/{ride_id}/remove", reason="Integration audit").status_code == 302
    with app.app_context():
        ride_row = one("SELECT status,available_seats FROM rides WHERE ride_id=%s", (ride_id,))
        booking = one("SELECT status FROM ride_bookings WHERE ride_id=%s", (ride_id,))
        assert ride_row == {"status": "cancelled", "available_seats": 2}
        assert booking["status"] == "cancelled"
    assert post(moderator, f"/admin/rides/{ride_id}/restore", reason="Audit resolved").status_code == 302
    with app.app_context():
        assert one("SELECT status FROM rides WHERE ride_id=%s", (ride_id,))["status"] == "open"
        assert one("SELECT status FROM ride_bookings WHERE ride_id=%s", (ride_id,))["status"] == "cancelled"
    assert post(moderator, f"/admin/rides/{ride_id}/remove", reason="Further audit").status_code == 302
    assert post(chief, f"/admin/users/{mod_id}/edit", username="Mod " + suffix,
                email=f"mod-{suffix}@example.test", role="user").status_code == 302
    assert moderator.get("/admin/listings").status_code == 403
    print("Chief, moderator, category, staged order, relisting and takedown checks passed.")


if __name__ == "__main__":
    main()
