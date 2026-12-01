from flask import Blueprint, render_template

from .db import all_rows, one

bp = Blueprint("dashboard", __name__)


@bp.get("/")
def home():
    product_count = one("SELECT COUNT(*) AS n FROM products WHERE status='available'")["n"]
    ride_count = one("SELECT COUNT(*) AS n FROM rides WHERE status='open' AND departure_time>NOW()")["n"]
    return render_template("home.html", product_count=product_count, ride_count=ride_count)


@bp.get("/stats")
def stats():
    seller_credit = all_rows("SELECT seller_id,username,completed_sales,avg_handoff_hours,avg_rating,refunds,refund_rate "
                             "FROM v_seller_credit WHERE completed_sales>0 OR refunds>0 "
                             "ORDER BY completed_sales DESC,seller_id LIMIT 10")
    category_trend = all_rows("SELECT category_name,listings_7d,sales_7d,avg_sale_price_7d "
                              "FROM v_category_trend ORDER BY sales_7d DESC,category_id")
    categories = all_rows("SELECT c.category_name,COUNT(o.order_id) AS sales,COALESCE(SUM(o.transaction_price),0) AS amount FROM categories c LEFT JOIN products p ON p.category_id=c.category_id LEFT JOIN orders o ON o.product_id=p.product_id AND o.status='completed' GROUP BY c.category_id,c.category_name ORDER BY sales DESC")
    routes = all_rows("SELECT lo.location_name AS origin,ld.location_name AS destination,COUNT(DISTINCT r.ride_id) AS rides,COUNT(b.booking_id) AS bookings FROM rides r JOIN locations lo ON lo.location_id=r.origin_id JOIN locations ld ON ld.location_id=r.destination_id LEFT JOIN ride_bookings b ON b.ride_id=r.ride_id AND b.status='active' WHERE r.status<>'cancelled' GROUP BY r.origin_id,r.destination_id,lo.location_name,ld.location_name ORDER BY bookings DESC LIMIT 10")
    peaks = all_rows("SELECT HOUR(b.created_at) AS hour,COUNT(b.booking_id) AS bookings FROM ride_bookings b JOIN rides r ON r.ride_id=b.ride_id WHERE b.status='active' AND r.status<>'cancelled' GROUP BY HOUR(b.created_at) ORDER BY hour")
    utilization = one("SELECT COALESCE(ROUND(100*SUM(total_seats-available_seats)/NULLIF(SUM(total_seats),0),1),0) AS pct FROM rides WHERE status='completed'")
    return render_template("stats.html", categories=categories, routes=routes, peaks=peaks,
                           utilization=utilization, seller_credit=seller_credit, category_trend=category_trend)
