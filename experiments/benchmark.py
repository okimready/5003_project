"""Record real query timings. Run on the same data before and after creating indexes."""
import argparse
import csv
import json
import math
import statistics
import time
from pathlib import Path

from campusconnect import create_app
from campusconnect.db import get_db


QUERIES = {
    "product_filter": ("SELECT product_id,title,price FROM products WHERE category_id=%s AND status='available' AND price BETWEEN %s AND %s ORDER BY price LIMIT 50", (1, 10, 200)),
    "ride_route": ("SELECT ride_id,departure_time FROM rides WHERE origin_id=%s AND destination_id=%s AND status='open' AND departure_time >= NOW() ORDER BY departure_time LIMIT 50", (1, 3)),
    "buyer_history": ("SELECT order_id,transaction_price FROM orders WHERE buyer_id=%s ORDER BY created_at DESC LIMIT 50", (1,)),
    "category_sales": ("SELECT category_id,COUNT(*) FROM products GROUP BY category_id", ()),
    "compound_item_search": ("SELECT product_id,title,price FROM products WHERE status='available' AND category_id=%s AND item_condition=%s AND pickup_location_id=%s AND price BETWEEN %s AND %s ORDER BY price LIMIT 50", (1, "like_new", 1, 0, 200)),
    "seller_credit_view": ("SELECT seller_id,completed_sales,avg_rating,refund_rate FROM v_seller_credit WHERE seller_id=%s", (1,)),
    "category_trend_view": ("SELECT category_name,listings_7d,sales_7d FROM v_category_trend ORDER BY sales_7d DESC LIMIT 10", ()),
}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--label", required=True, help="e.g. 10k-before or 10k-after")
    parser.add_argument("--repeats", type=int, default=20)
    args = parser.parse_args()
    if args.repeats < 2:
        parser.error("--repeats must be at least 2")
    output = Path("experiments/results")
    output.mkdir(parents=True, exist_ok=True)
    rows = []
    app = create_app()
    with app.app_context():
        db = get_db()
        with db.cursor() as cur:
            for name, (sql, params) in QUERIES.items():
                cur.execute("EXPLAIN " + sql, params)
                plan = cur.fetchall()
                timings = []
                for _ in range(args.repeats + 1):
                    start = time.perf_counter_ns()
                    cur.execute(sql, params)
                    cur.fetchall()
                    timings.append((time.perf_counter_ns() - start) / 1e6)
                timings = timings[1:]  # first execution is warm-up
                ordered = sorted(timings)
                rows.append({"label": args.label, "query": name, "median_ms": round(statistics.median(timings), 3),
                             "p95_ms": round(ordered[math.ceil(0.95 * len(ordered)) - 1], 3),
                             "rows_examined_estimate": sum(p["rows"] or 0 for p in plan),
                             "plan": json.dumps(plan, default=str)})
    path = output / f"{args.label}.csv"
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    print(path)


if __name__ == "__main__":
    main()
