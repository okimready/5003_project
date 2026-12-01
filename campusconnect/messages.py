"""Private, subject-linked conversations for products and rides."""
from flask import Blueprint, abort, flash, jsonify, redirect, render_template, request, session, url_for

from .db import all_rows, execute, one, transaction
from .util import login_required

bp = Blueprint("messages", __name__, url_prefix="/messages")


def unread_count_for_user(user_id):
    row = one("SELECT COUNT(*) AS n FROM conversation_messages m "
              "JOIN conversations c ON c.conversation_id=m.conversation_id "
              "WHERE (c.starter_id=%s OR c.owner_id=%s) AND m.sender_id<>%s AND m.read_at IS NULL",
              (user_id, user_id, user_id))
    return row["n"]


@bp.get("/unread-count")
@login_required
def unread_count():
    response = jsonify({"unread": unread_count_for_user(session["user_id"])})
    response.headers["Cache-Control"] = "no-store"
    return response


def conversation_for_user(conversation_id):
    conversation = one(
        "SELECT c.*,starter.username AS starter_name,owner.username AS owner_name,"
        "p.title AS product_title,lo.location_name AS origin,ld.location_name AS destination "
        "FROM conversations c "
        "JOIN users starter ON starter.user_id=c.starter_id "
        "JOIN users owner ON owner.user_id=c.owner_id "
        "LEFT JOIN products p ON c.subject_type='product' AND p.product_id=c.subject_id "
        "LEFT JOIN rides r ON c.subject_type='ride' AND r.ride_id=c.subject_id "
        "LEFT JOIN locations lo ON lo.location_id=r.origin_id "
        "LEFT JOIN locations ld ON ld.location_id=r.destination_id "
        "WHERE c.conversation_id=%s", (conversation_id,)
    )
    if not conversation:
        abort(404)
    if session["user_id"] not in {conversation["starter_id"], conversation["owner_id"]}:
        abort(403)
    conversation["partner_name"] = (conversation["owner_name"] if session["user_id"] == conversation["starter_id"]
                                     else conversation["starter_name"])
    conversation["subject_name"] = (conversation["product_title"] if conversation["subject_type"] == "product"
                                    else f"{conversation['origin']} → {conversation['destination']}")
    return conversation


@bp.get("/")
@login_required
def inbox():
    rows = all_rows(
        "SELECT c.conversation_id,c.subject_type,c.subject_id,c.starter_id,c.owner_id,c.created_at,"
        "starter.username AS starter_name,owner.username AS owner_name,"
        "p.title AS product_title,lo.location_name AS origin,ld.location_name AS destination,"
        "(SELECT m.body FROM conversation_messages m WHERE m.conversation_id=c.conversation_id ORDER BY m.message_id DESC LIMIT 1) AS latest_message,"
        "(SELECT COUNT(*) FROM conversation_messages m WHERE m.conversation_id=c.conversation_id "
        "AND m.sender_id<>%s AND m.read_at IS NULL) AS unread_count,"
        "(SELECT MAX(m.message_id) FROM conversation_messages m WHERE m.conversation_id=c.conversation_id) AS last_message_id "
        "FROM conversations c "
        "JOIN users starter ON starter.user_id=c.starter_id "
        "JOIN users owner ON owner.user_id=c.owner_id "
        "LEFT JOIN products p ON c.subject_type='product' AND p.product_id=c.subject_id "
        "LEFT JOIN rides r ON c.subject_type='ride' AND r.ride_id=c.subject_id "
        "LEFT JOIN locations lo ON lo.location_id=r.origin_id "
        "LEFT JOIN locations ld ON ld.location_id=r.destination_id "
        "WHERE c.starter_id=%s OR c.owner_id=%s "
        "ORDER BY unread_count DESC,COALESCE(last_message_id,0) DESC,c.created_at DESC LIMIT 100",
        (session["user_id"], session["user_id"], session["user_id"]),
    )
    for row in rows:
        row["partner_name"] = row["owner_name"] if session["user_id"] == row["starter_id"] else row["starter_name"]
        row["subject_name"] = (row["product_title"] if row["subject_type"] == "product"
                               else f"{row['origin']} → {row['destination']}")
    return render_template("messages/inbox.html", conversations=rows)


@bp.post("/start/<subject_type>/<int:subject_id>")
@login_required
def start(subject_type, subject_id):
    with transaction() as cur:
        if subject_type == "product":
            cur.execute("SELECT seller_id AS owner_id,status FROM products WHERE product_id=%s FOR UPDATE", (subject_id,))
            subject = cur.fetchone()
            if not subject:
                abort(404)
            if subject["status"] == "available":
                if subject["owner_id"] == session["user_id"]:
                    abort(403)
                starter_id = session["user_id"]
            elif subject["status"] in {"reserved", "sold"}:
                cur.execute("SELECT buyer_id FROM orders WHERE active_product_id=%s", (subject_id,))
                order = cur.fetchone()
                if not order or session["user_id"] not in {subject["owner_id"], order["buyer_id"]}:
                    abort(403)
                starter_id = order["buyer_id"]
            else:
                abort(409)
        elif subject_type == "ride":
            cur.execute("SELECT driver_id AS owner_id,status,departure_time FROM rides WHERE ride_id=%s FOR UPDATE", (subject_id,))
            subject = cur.fetchone()
            from datetime import datetime
            if not subject:
                abort(404)
            if subject["status"] != "open" or subject["departure_time"] <= datetime.now():
                abort(409)
            if subject["owner_id"] == session["user_id"]:
                abort(403)
            starter_id = session["user_id"]
        else:
            abort(404)
        cur.execute(
            "INSERT INTO conversations (subject_type,subject_id,starter_id,owner_id) VALUES (%s,%s,%s,%s) "
            "ON DUPLICATE KEY UPDATE conversation_id=LAST_INSERT_ID(conversation_id)",
            (subject_type, subject_id, starter_id, subject["owner_id"]),
        )
        conversation_id = cur.lastrowid
    return redirect(url_for("messages.thread", conversation_id=conversation_id))


@bp.route("/<int:conversation_id>", methods=["GET", "POST"])
@login_required
def thread(conversation_id):
    conversation = conversation_for_user(conversation_id)
    if request.method == "POST":
        body = request.form.get("body", "").strip()
        if not 1 <= len(body) <= 2000:
            flash("Write a message of 1–2000 characters.", "danger")
        else:
            execute("INSERT INTO conversation_messages (conversation_id,sender_id,body) VALUES (%s,%s,%s)",
                    (conversation_id, session["user_id"], body))
            return redirect(url_for("messages.thread", conversation_id=conversation_id))
    recent = list(all_rows(
        "SELECT m.message_id,m.sender_id,m.body,m.created_at,u.username AS sender_name "
        "FROM conversation_messages m JOIN users u ON u.user_id=m.sender_id "
        "WHERE m.conversation_id=%s ORDER BY m.message_id DESC LIMIT 200", (conversation_id,)
    ))
    recent.reverse()
    execute("UPDATE conversation_messages SET read_at=NOW() "
            "WHERE conversation_id=%s AND sender_id<>%s AND read_at IS NULL",
            (conversation_id, session["user_id"]))
    return render_template("messages/thread.html", conversation=conversation, messages=recent,
                           last_id=recent[-1]["message_id"] if recent else 0)


@bp.get("/<int:conversation_id>/poll")
@login_required
def poll(conversation_id):
    conversation_for_user(conversation_id)
    after = max(0, request.args.get("after", 0, type=int))
    rows = all_rows(
        "SELECT m.message_id,m.sender_id,m.body,m.created_at,u.username AS sender_name "
        "FROM conversation_messages m JOIN users u ON u.user_id=m.sender_id "
        "WHERE m.conversation_id=%s AND m.message_id>%s ORDER BY m.message_id LIMIT 100",
        (conversation_id, after),
    )
    if rows and any(row["sender_id"] != session["user_id"] for row in rows):
        execute("UPDATE conversation_messages SET read_at=NOW() "
                "WHERE conversation_id=%s AND sender_id<>%s AND read_at IS NULL AND message_id<=%s",
                (conversation_id, session["user_id"], rows[-1]["message_id"]))
    return jsonify([{"id": row["message_id"], "sender_id": row["sender_id"],
                     "sender": row["sender_name"], "body": row["body"],
                     "time": row["created_at"].strftime("%Y-%m-%d %H:%M")} for row in rows])
