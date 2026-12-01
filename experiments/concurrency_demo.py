"""Create fresh records, race two independent connections, and save evidence."""
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from pathlib import Path
from threading import Barrier

from campusconnect import create_app
from campusconnect.db import all_rows, execute, one
from campusconnect.marketplace import request_purchase
from campusconnect.rides import book_ride


def main():
    app = create_app()
    with app.app_context():
        users = [r["user_id"] for r in all_rows("SELECT user_id FROM users ORDER BY user_id LIMIT 3")]
        if len(users) < 3:
            raise RuntimeError("Generate at least three demo users first.")
        seller, buyer_a, buyer_b = users
        product_id = execute("INSERT INTO products (seller_id,category_id,title,price) VALUES (%s,1,%s,10)",
                             (seller, "Concurrent purchase test"))
        ride_id = execute("INSERT INTO rides (driver_id,origin_id,destination_id,departure_time,total_seats,available_seats,price_per_seat) VALUES (%s,1,3,%s,1,1,5)",
                          (seller, datetime.now() + timedelta(days=2)))

    def race(operation):
        barrier = Barrier(2)

        def attempt(user_id):
            with app.app_context():
                barrier.wait()
                try:
                    operation(user_id)
                    return {"user_id": user_id, "outcome": "success"}
                except Exception as exc:
                    return {"user_id": user_id, "outcome": type(exc).__name__, "detail": str(exc)}

        with ThreadPoolExecutor(max_workers=2) as pool:
            return list(pool.map(attempt, (buyer_a, buyer_b)))

    purchases = race(lambda user_id: request_purchase(product_id, user_id))
    bookings = race(lambda user_id: book_ride(ride_id, user_id))
    with app.app_context():
        product = one("SELECT p.status,COUNT(o.order_id) AS orders FROM products p LEFT JOIN orders o ON o.product_id=p.product_id WHERE p.product_id=%s GROUP BY p.product_id,p.status", (product_id,))
        ride = one("SELECT r.available_seats,r.total_seats,COUNT(b.booking_id) AS active_bookings FROM rides r LEFT JOIN ride_bookings b ON b.ride_id=r.ride_id AND b.status='active' WHERE r.ride_id=%s GROUP BY r.ride_id,r.available_seats,r.total_seats", (ride_id,))
    assert sum(p["outcome"] == "success" for p in purchases) == 1, purchases
    assert product == {"status": "reserved", "orders": 1}, product
    assert sum(b["outcome"] == "success" for b in bookings) == 1, bookings
    assert ride == {"available_seats": 0, "total_seats": 1, "active_bookings": 1}, ride
    result = {"product_id": product_id, "purchase_attempts": purchases, "product_final": product,
              "ride_id": ride_id, "booking_attempts": bookings, "ride_final": ride}
    path = Path("experiments/results/concurrency.json")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(result, indent=2, default=str), encoding="utf-8")
    print(f"Concurrency checks passed; evidence saved to {path}.")


if __name__ == "__main__":
    main()
