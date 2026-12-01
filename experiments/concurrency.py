"""Test simultaneous attempts with independent database connections."""
import argparse
from concurrent.futures import ThreadPoolExecutor

from campusconnect import create_app
from campusconnect.db import one
from campusconnect.marketplace import request_purchase
from campusconnect.rides import book_ride


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("kind", choices=["product", "ride"])
    parser.add_argument("record_id", type=int)
    parser.add_argument("user_ids", nargs="+", type=int)
    args = parser.parse_args()
    app = create_app()

    def attempt(user_id):
        with app.app_context():
            try:
                if args.kind == "product":
                    request_purchase(args.record_id, user_id)
                else:
                    book_ride(args.record_id, user_id)
                return (user_id, "success")
            except Exception as exc:
                return (user_id, type(exc).__name__ + ": " + str(exc))

    with ThreadPoolExecutor(max_workers=len(args.user_ids)) as pool:
        results = list(pool.map(attempt, args.user_ids))
    with app.app_context():
        if args.kind == "product":
            state = one("SELECT p.status,COUNT(o.order_id) AS active_orders FROM products p LEFT JOIN orders o ON o.active_product_id=p.product_id WHERE p.product_id=%s GROUP BY p.product_id,p.status", (args.record_id,))
        else:
            state = one("SELECT r.total_seats,r.available_seats,COUNT(b.booking_id) AS active_bookings FROM rides r LEFT JOIN ride_bookings b ON b.ride_id=r.ride_id AND b.status='active' WHERE r.ride_id=%s GROUP BY r.ride_id,r.total_seats,r.available_seats", (args.record_id,))
    print("Attempts:", results)
    print("Final state:", state)


if __name__ == "__main__":
    main()
