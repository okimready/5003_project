"""Exercise the real Flask/MySQL flows using the generated demo users."""
from datetime import datetime, timedelta

from campusconnect import create_app
from campusconnect.db import one


def csrf(client):
    with client.session_transaction() as session:
        token = session.get("csrf_token")
    if token is None:
        client.get("/")
        with client.session_transaction() as session:
            token = session["csrf_token"]
    return token


def login(client, email):
    client.get("/auth/login")
    response = client.post("/auth/login", data={"csrf_token": csrf(client), "email": email,
                                                "password": "DemoPass123!"})
    assert response.status_code == 302, response.data


def main():
    app = create_app({"TESTING": True})
    seller = app.test_client()
    buyer = app.test_client()
    other = app.test_client()
    seller.get("/")
    changed = seller.post("/language", data={"csrf_token": csrf(seller), "lang": "zh", "next": "/rides/?origin=1"})
    assert changed.location.endswith("/rides/?origin=1")
    assert "即将出发的行程" in seller.get(changed.location).text
    login(seller, "student0@example.test")
    assert "选择平台" in seller.get("/").text
    login(buyer, "student1@example.test")
    login(other, "student2@example.test")
    for path in ("/", "/market/", "/rides/", "/stats", "/auth/profile"):
        assert seller.get(path).status_code == 200, path

    response = seller.post("/market/new", data={"csrf_token": csrf(seller), "title": "Smoke test textbook",
                                                "category_id": "1", "price": "19.99", "description": "Test item"})
    assert response.status_code == 302
    product_id = int(response.location.rstrip("/").split("/")[-1])
    assert buyer.post(f"/market/{product_id}/buy", data={"csrf_token": csrf(buyer)}).status_code == 302
    assert other.post(f"/market/{product_id}/buy", data={"csrf_token": csrf(other)}).status_code == 302
    with app.app_context():
        item = one("SELECT p.status,o.order_id,o.status AS order_status FROM products p JOIN orders o ON o.active_product_id=p.product_id WHERE p.product_id=%s", (product_id,))
        assert item["status"] == "reserved" and item["order_status"] == "requested", item
    assert seller.post(f"/orders/{item['order_id']}/accept", data={"csrf_token": csrf(seller)}).status_code == 302
    assert buyer.post(f"/orders/{item['order_id']}/pay", data={"csrf_token": csrf(buyer)}).status_code == 302
    assert seller.post(f"/orders/{item['order_id']}/handoff", data={"csrf_token": csrf(seller)}).status_code == 302
    assert buyer.post(f"/orders/{item['order_id']}/confirm", data={"csrf_token": csrf(buyer)}).status_code == 302
    with app.app_context():
        item = one("SELECT p.status,o.status AS order_status FROM products p JOIN orders o ON o.active_product_id=p.product_id WHERE p.product_id=%s", (product_id,))
        assert item == {"status": "sold", "order_status": "completed"}, item

    response = seller.post("/rides/new", data={"csrf_token": csrf(seller), "origin_id": "1",
                                               "destination_id": "3", "departure_time": (datetime.now() + timedelta(days=2)).strftime("%Y-%m-%dT%H:%M"),
                                               "total_seats": "1", "price_per_seat": "5.00"})
    assert response.status_code == 302
    ride_id = int(response.location.rstrip("/").split("/")[-1])
    assert buyer.post(f"/rides/{ride_id}/book", data={"csrf_token": csrf(buyer)}).status_code == 302
    assert buyer.post(f"/rides/{ride_id}/cancel-booking", data={"csrf_token": csrf(buyer)}).status_code == 302
    assert buyer.post(f"/rides/{ride_id}/book", data={"csrf_token": csrf(buyer)}).status_code == 302
    assert other.post(f"/rides/{ride_id}/book", data={"csrf_token": csrf(other)}).status_code == 302
    with app.app_context():
        ride = one("SELECT r.available_seats,r.total_seats,COUNT(b.booking_id) AS active_bookings FROM rides r LEFT JOIN ride_bookings b ON b.ride_id=r.ride_id AND b.status='active' WHERE r.ride_id=%s GROUP BY r.ride_id,r.available_seats,r.total_seats", (ride_id,))
        assert ride == {"available_seats": 0, "total_seats": 1, "active_bookings": 1}, ride
    assert seller.post(f"/rides/{ride_id}/cancel-ride", data={"csrf_token": csrf(seller)}).status_code == 302
    with app.app_context():
        ride = one("SELECT r.status,r.available_seats,COUNT(b.booking_id) AS active_bookings FROM rides r LEFT JOIN ride_bookings b ON b.ride_id=r.ride_id AND b.status='active' WHERE r.ride_id=%s GROUP BY r.ride_id,r.status,r.available_seats", (ride_id,))
        assert ride == {"status": "cancelled", "available_seats": 1, "active_bookings": 0}, ride
    print(f"Live smoke passed: product {product_id}, ride {ride_id}, pages, purchase, booking, cancellation and capacity.")


if __name__ == "__main__":
    main()
