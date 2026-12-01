"""Generate reproducible synthetic records; run only on a development database."""
import argparse
import random
from datetime import datetime, timedelta
from decimal import Decimal

from faker import Faker
from werkzeug.security import generate_password_hash

from campusconnect import create_app
from campusconnect.db import get_db


def chunks(items, size=500):
    for start in range(0, len(items), size):
        yield items[start:start + size]


def insert_many(cur, sql, rows):
    for batch in chunks(rows):
        cur.executemany(sql, batch)


def another_user(user_ids, excluded):
    choice = random.choice(user_ids)
    while choice == excluded:
        choice = random.choice(user_ids)
    return choice


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--size", type=int, choices=[1000, 10000, 100000], default=1000)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    fake = Faker()
    Faker.seed(args.seed)
    random.seed(args.seed)
    app = create_app()
    with app.app_context():
        db = get_db()
        with db.cursor() as cur:
            cur.execute("SELECT category_id FROM categories")
            categories = [r["category_id"] for r in cur.fetchall()]
            cur.execute("SELECT location_id FROM locations")
            locations = [r["location_id"] for r in cur.fetchall()]
            if not categories or len(locations) < 2:
                raise RuntimeError("Run database/seed.sql first.")
            cur.execute("SELECT COUNT(*) AS n FROM users")
            if cur.fetchone()["n"]:
                raise RuntimeError("Synthetic generator requires an empty users table to keep sizes reproducible.")
            users_n = max(30, args.size // 20)
            password_hash = generate_password_hash("DemoPass123!")
            users = [(f"Student {i}", f"student{i}@example.test", password_hash) for i in range(users_n)]
            insert_many(cur, "INSERT INTO users (username,email,password_hash) VALUES (%s,%s,%s)", users)
            cur.execute("SELECT user_id FROM users ORDER BY user_id")
            user_ids = [r["user_id"] for r in cur.fetchall()]
            insert_many(cur, "INSERT INTO wallet_accounts (user_id,available_balance) VALUES (%s,500)", [(uid,) for uid in user_ids])
            insert_many(cur, "INSERT INTO wallet_entries (user_id,event_type,bucket,amount_delta,balance_after) VALUES (%s,'initial','available',500,500)", [(uid,) for uid in user_ids])
            products = [(random.choice(user_ids), random.choice(categories), fake.word().title() + " " + random.choice(["Textbook", "Lamp", "Laptop", "Chair"]), Decimal(random.randint(100, 20000)) / 100)
                        for _ in range(args.size)]
            insert_many(cur, "INSERT INTO products (seller_id,category_id,title,price) VALUES (%s,%s,%s,%s)", products)
            cur.execute("SELECT product_id,seller_id,price FROM products ORDER BY product_id")
            sold = random.sample(cur.fetchall(), args.size // 5)
            orders = [(p["product_id"], another_user(user_ids, p["seller_id"]), p["price"]) for p in sold]
            insert_many(cur, "INSERT INTO orders (product_id,buyer_id,transaction_price,status,completed_at) VALUES (%s,%s,%s,'completed',NOW())", orders)
            cur.execute("INSERT INTO order_events (order_id,actor_id,action,from_status,to_status,created_at) "
                        "SELECT order_id,buyer_id,'legacy_import',NULL,'completed',created_at FROM orders")
            for batch in chunks([p["product_id"] for p in sold]):
                placeholders = ",".join(["%s"] * len(batch))
                cur.execute(f"UPDATE products SET status='sold' WHERE product_id IN ({placeholders})", batch)
            rides = []
            for _ in range(args.size):
                origin, destination = random.sample(locations, 2)
                seats = random.randint(1, 4)
                past = random.random() < 0.1
                departure = datetime.now() + timedelta(days=random.randint(-30, -1) if past else random.randint(1, 45))
                rides.append((random.choice(user_ids), origin, destination, departure, seats, seats, Decimal(random.randint(200, 5000)) / 100, "completed" if past else "open"))
            insert_many(cur, "INSERT INTO rides (driver_id,origin_id,destination_id,departure_time,total_seats,available_seats,price_per_seat,status) VALUES (%s,%s,%s,%s,%s,%s,%s,%s)", rides)
            cur.execute("SELECT ride_id,driver_id,price_per_seat,departure_time FROM rides ORDER BY ride_id")
            booked = random.sample(cur.fetchall(), args.size * 3 // 10)
            bookings = [(r["ride_id"], another_user(user_ids, r["driver_id"]), r["price_per_seat"],
                         min(datetime.now() - timedelta(hours=random.randint(1, 240)),
                             r["departure_time"] - timedelta(hours=random.randint(1, 240)))) for r in booked]
            insert_many(cur, "INSERT INTO ride_bookings (ride_id,passenger_id,booking_price,created_at) VALUES (%s,%s,%s,%s)", bookings)
            for batch in chunks([r["ride_id"] for r in booked]):
                placeholders = ",".join(["%s"] * len(batch))
                cur.execute(f"UPDATE rides SET available_seats=available_seats-1 WHERE ride_id IN ({placeholders})", batch)
        print(f"Generated {users_n} users, {args.size} products, {len(orders)} orders, {args.size} rides and {len(bookings)} bookings. Demo password: DemoPass123!")


if __name__ == "__main__":
    main()
