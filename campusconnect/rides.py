from datetime import datetime

from flask import Blueprint, abort, flash, redirect, render_template, request, session, url_for

from .db import all_rows, execute, one, transaction
from .util import BusinessError, login_required, positive_money

bp = Blueprint("rides", __name__, url_prefix="/rides")


@bp.get("/")
def index():
    origin = request.args.get("origin", type=int)
    destination = request.args.get("destination", type=int)
    date = request.args.get("date", "")
    where = ["r.status='open'", "r.departure_time > NOW()"]
    args = []
    if origin:
        where.append("r.origin_id=%s")
        args.append(origin)
    if destination:
        where.append("r.destination_id=%s")
        args.append(destination)
    if date:
        try:
            day = datetime.strptime(date, "%Y-%m-%d")
            from datetime import timedelta
            where.append("r.departure_time >= %s AND r.departure_time < %s")
            args.extend([day, day + timedelta(days=1)])
        except ValueError:
            pass
    rides = all_rows("SELECT r.*,u.username AS initiator,lo.location_name AS origin,ld.location_name AS destination FROM rides r JOIN users u ON u.user_id=r.driver_id JOIN locations lo ON lo.location_id=r.origin_id JOIN locations ld ON ld.location_id=r.destination_id WHERE " + " AND ".join(where) + " ORDER BY r.departure_time LIMIT 100", args)
    return render_template("rides/index.html", rides=rides, locations=all_rows("SELECT * FROM locations ORDER BY location_name"))


@bp.route("/new", methods=["GET", "POST"])
@login_required
def create():
    if request.method == "POST":
        try:
            origin = request.form.get("origin_id", type=int)
            destination = request.form.get("destination_id", type=int)
            if not origin or not destination or origin == destination:
                raise BusinessError("Choose two different locations.")
            valid = one("SELECT COUNT(*) AS n FROM locations WHERE location_id IN (%s,%s)", (origin, destination))
            if valid["n"] != 2:
                raise BusinessError("Choose valid locations.")
            departure = datetime.strptime(request.form.get("departure_time", ""), "%Y-%m-%dT%H:%M")
            if departure <= datetime.now():
                raise BusinessError("Departure must be in the future.")
            seats = int(request.form.get("total_seats", ""))
            if not 1 <= seats <= 8:
                raise BusinessError("Choose 1–8 seats.")
            price = positive_money(request.form.get("price_per_seat"))
            ride_id = execute("INSERT INTO rides (driver_id,origin_id,destination_id,departure_time,total_seats,available_seats,price_per_seat) VALUES (%s,%s,%s,%s,%s,%s,%s)",
                              (session["user_id"], origin, destination, departure, seats, seats, price))
            return redirect(url_for("rides.detail", ride_id=ride_id))
        except (ValueError, TypeError) as exc:
            flash(str(exc) if isinstance(exc, BusinessError) else "Check the departure time and seat count.", "danger")
    return render_template("rides/form.html", locations=all_rows("SELECT * FROM locations ORDER BY location_name"))


@bp.get("/<int:ride_id>")
def detail(ride_id):
    ride = one("SELECT r.*,u.username AS initiator,lo.location_name AS origin,ld.location_name AS destination FROM rides r JOIN users u ON u.user_id=r.driver_id JOIN locations lo ON lo.location_id=r.origin_id JOIN locations ld ON ld.location_id=r.destination_id WHERE r.ride_id=%s", (ride_id,))
    if not ride:
        abort(404)
    passengers = all_rows("SELECT b.status,u.username FROM ride_bookings b JOIN users u ON u.user_id=b.passenger_id WHERE b.ride_id=%s AND b.status='active'", (ride_id,)) if session.get("user_id") == ride["driver_id"] else []
    booking = one("SELECT booking_id,status FROM ride_bookings WHERE ride_id=%s AND passenger_id=%s", (ride_id, session["user_id"])) if session.get("user_id") else None
    return render_template("rides/detail.html", ride=ride, passengers=passengers, booking=booking, now=datetime.now)


def book_ride(ride_id, passenger_id):
    with transaction() as cur:
        cur.execute("SELECT driver_id,available_seats,price_per_seat,status,departure_time FROM rides WHERE ride_id=%s FOR UPDATE", (ride_id,))
        ride = cur.fetchone()
        if not ride or ride["status"] != "open" or ride["departure_time"] <= datetime.now():
            raise BusinessError("This ride cannot be booked.")
        if ride["driver_id"] == passenger_id:
            raise BusinessError("Initiators cannot book their own ride.")
        cur.execute("SELECT booking_id,status FROM ride_bookings WHERE ride_id=%s AND passenger_id=%s FOR UPDATE", (ride_id, passenger_id))
        booking = cur.fetchone()
        if booking and booking["status"] == "active":
            raise BusinessError("You already booked this ride.")
        if ride["available_seats"] < 1:
            raise BusinessError("No seats are available.")
        if booking:
            cur.execute("UPDATE ride_bookings SET status='active',booking_price=%s WHERE booking_id=%s", (ride["price_per_seat"], booking["booking_id"]))
        else:
            cur.execute("INSERT INTO ride_bookings (ride_id,passenger_id,booking_price) VALUES (%s,%s,%s)", (ride_id, passenger_id, ride["price_per_seat"]))
        cur.execute("UPDATE rides SET available_seats=available_seats-1 WHERE ride_id=%s", (ride_id,))


def cancel_booking(ride_id, passenger_id):
    with transaction() as cur:
        cur.execute("SELECT status,departure_time FROM rides WHERE ride_id=%s FOR UPDATE", (ride_id,))
        ride = cur.fetchone()
        if not ride or ride["status"] != "open" or ride["departure_time"] <= datetime.now():
            raise BusinessError("This booking can no longer be cancelled.")
        cur.execute("SELECT booking_id,status FROM ride_bookings WHERE ride_id=%s AND passenger_id=%s FOR UPDATE", (ride_id, passenger_id))
        booking = cur.fetchone()
        if not booking or booking["status"] != "active":
            raise BusinessError("No active booking found.")
        cur.execute("UPDATE ride_bookings SET status='cancelled' WHERE booking_id=%s", (booking["booking_id"],))
        cur.execute("UPDATE rides SET available_seats=available_seats+1 WHERE ride_id=%s", (ride_id,))


@bp.post("/<int:ride_id>/book")
@login_required
def book(ride_id):
    try:
        book_ride(ride_id, session["user_id"])
        flash("Seat booked.", "success")
    except BusinessError as exc:
        flash(str(exc), "danger")
    return redirect(url_for("rides.detail", ride_id=ride_id))


@bp.post("/<int:ride_id>/cancel-booking")
@login_required
def cancel(ride_id):
    try:
        cancel_booking(ride_id, session["user_id"])
        flash("Booking cancelled.", "success")
    except BusinessError as exc:
        flash(str(exc), "danger")
    return redirect(url_for("rides.detail", ride_id=ride_id))


@bp.post("/<int:ride_id>/cancel-ride")
@login_required
def cancel_ride(ride_id):
    try:
        with transaction() as cur:
            cur.execute("SELECT driver_id,status,total_seats FROM rides WHERE ride_id=%s FOR UPDATE", (ride_id,))
            ride = cur.fetchone()
            if not ride:
                abort(404)
            if ride["driver_id"] != session["user_id"]:
                abort(403)
            if ride["status"] != "open":
                raise BusinessError("Only open rides can be cancelled.")
            cur.execute("UPDATE ride_bookings SET status='cancelled' WHERE ride_id=%s AND status='active'", (ride_id,))
            cur.execute("UPDATE rides SET status='cancelled',available_seats=total_seats WHERE ride_id=%s", (ride_id,))
            flash("Ride cancelled.", "success")
    except BusinessError as exc:
        flash(str(exc), "danger")
    return redirect(url_for("rides.detail", ride_id=ride_id))


@bp.post("/<int:ride_id>/complete")
@login_required
def complete(ride_id):
    try:
        with transaction() as cur:
            cur.execute("SELECT driver_id,status,departure_time FROM rides WHERE ride_id=%s FOR UPDATE", (ride_id,))
            ride = cur.fetchone()
            if not ride:
                abort(404)
            if ride["driver_id"] != session["user_id"]:
                abort(403)
            if ride["status"] != "open" or ride["departure_time"] > datetime.now():
                raise BusinessError("A ride can be completed only after departure.")
            cur.execute("UPDATE rides SET status='completed' WHERE ride_id=%s", (ride_id,))
    except BusinessError as exc:
        flash(str(exc), "danger")
    return redirect(url_for("rides.detail", ride_id=ride_id))
