"""Check unread counts, inbox badges and read-on-open/poll behavior in MySQL."""
from uuid import uuid4

from campusconnect import create_app
from campusconnect.db import one
from scripts.smoke_live import csrf


def post(client, path, **fields):
    return client.post(path, data={"csrf_token": csrf(client), **fields})


def register(client, name, email):
    response = post(client, "/auth/register", username=name, email=email,
                    password="NotificationTest123!")
    assert response.status_code == 302, response.text


def unread(client):
    response = client.get("/messages/unread-count")
    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "no-store"
    return response.json["unread"]


def main():
    app = create_app({"TESTING": True})
    seller, buyer, outsider, anonymous = (app.test_client() for _ in range(4))
    suffix = uuid4().hex[:10]
    register(seller, "Notice Seller " + suffix, f"notice-seller-{suffix}@example.test")
    register(buyer, "Notice Buyer " + suffix, f"notice-buyer-{suffix}@example.test")
    register(outsider, "Notice Other " + suffix, f"notice-other-{suffix}@example.test")
    assert anonymous.get("/messages/unread-count").status_code == 302
    created = post(seller, "/market/new", title="Notification test " + suffix,
                   category_id="1", price="10.00")
    assert created.status_code == 302
    product_id = int(created.location.rstrip("/").split("/")[-1])
    started = post(buyer, f"/messages/start/product/{product_id}")
    assert started.status_code == 302
    thread_url = started.location
    assert unread(seller) == unread(buyer) == unread(outsider) == 0

    assert post(buyer, thread_url, body="Is it still available?").status_code == 302
    assert post(buyer, thread_url, body="Can we meet at the library?").status_code == 302
    assert unread(seller) == 2
    assert unread(buyer) == unread(outsider) == 0
    inbox = seller.get("/messages/")
    assert "2 unread" in inbox.text and 'class="notification-link"' in inbox.text
    assert unread(seller) == 2  # Merely viewing the inbox does not mark a thread read.
    assert seller.get(thread_url).status_code == 200
    assert unread(seller) == 0
    conversation_id = int(thread_url.rstrip("/").split("/")[-1])
    with app.app_context():
        last_seen = one("SELECT MAX(message_id) AS n FROM conversation_messages WHERE conversation_id=%s",
                        (conversation_id,))["n"]

    assert post(buyer, thread_url, body="One more question").status_code == 302
    assert unread(seller) == 1
    polled = seller.get(thread_url + f"/poll?after={last_seen}")
    assert polled.status_code == 200 and len(polled.json) == 1
    assert unread(seller) == 0

    assert post(seller, thread_url, body="Yes, the library works.").status_code == 302
    assert unread(buyer) == 1
    assert buyer.get(thread_url).status_code == 200
    assert unread(buyer) == 0
    assert unread(outsider) == 0
    print("Unread notification, inbox badge, thread open and live-poll checks passed.")


if __name__ == "__main__":
    main()
