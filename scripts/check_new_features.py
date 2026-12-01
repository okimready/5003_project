"""Live integration check for photos, transaction histories and private chat."""
from datetime import datetime, timedelta
from io import BytesIO
from pathlib import Path
from uuid import uuid4

from PIL import Image

from campusconnect import create_app
from campusconnect.db import one
from scripts.smoke_live import csrf, login


def photo_bytes():
    image = Image.new("RGB", (320, 240), (53, 183, 170))
    output = BytesIO()
    image.save(output, format="PNG")
    output.seek(0)
    return output


def main():
    app = create_app({"TESTING": True})
    seller, buyer, outsider = (app.test_client() for _ in range(3))
    login(seller, "student0@example.test")
    login(buyer, "student1@example.test")
    login(outsider, "student2@example.test")
    unique_title = "Photo and chat test " + uuid4().hex[:8]

    invalid = seller.post("/market/new", data={"csrf_token": csrf(seller), "title": "Invalid image test " + uuid4().hex[:8],
                                               "category_id": "1", "price": "10", "images": (BytesIO(b"not an image"), "bad.jpg")},
                          content_type="multipart/form-data")
    assert invalid.status_code == 200
    assert "not a valid photo" in invalid.text

    created = seller.post("/market/new", data={"csrf_token": csrf(seller), "title": unique_title,
                                               "category_id": "1", "price": "125.43", "description": "2024 model",
                                               "images": (photo_bytes(), "item.png")}, content_type="multipart/form-data")
    assert created.status_code == 302, created.text
    product_id = int(created.location.rstrip("/").split("/")[-1])
    with app.app_context():
        image = one("SELECT image_id,filename FROM product_images WHERE product_id=%s", (product_id,))
        assert image
        path = Path(app.static_folder) / "uploads" / image["filename"]
        assert path.exists()
        with Image.open(path) as saved:
            assert saved.format == "JPEG"
    assert f"<h2>{unique_title}</h2>" in buyer.get("/market/?q=" + unique_title.replace(" ", "+")).text
    assert image["filename"] in buyer.get(f"/market/{product_id}").text

    # The seller can replace a photo before the item is sold.
    deleted = seller.post(f"/market/{product_id}/images/{image['image_id']}/delete", data={"csrf_token": csrf(seller)})
    assert deleted.status_code == 302
    assert not path.exists()
    edited = seller.post(f"/market/{product_id}/edit", data={"csrf_token": csrf(seller), "title": unique_title,
                                                        "category_id": "1", "price": "125.43", "description": "2024 model",
                                                        "images": (photo_bytes(), "replacement.png")}, content_type="multipart/form-data")
    assert edited.status_code == 302
    with app.app_context():
        replacement = one("SELECT filename FROM product_images WHERE product_id=%s", (product_id,))
        assert replacement and replacement["filename"] != image["filename"]

    started = buyer.post(f"/messages/start/product/{product_id}", data={"csrf_token": csrf(buyer)})
    assert started.status_code == 302
    thread_id = int(started.location.rstrip("/").split("/")[-1])
    repeated = buyer.post(f"/messages/start/product/{product_id}", data={"csrf_token": csrf(buyer)})
    assert repeated.location == started.location
    assert seller.post(f"/messages/start/product/{product_id}", data={"csrf_token": csrf(seller)}).status_code == 403
    assert buyer.post(f"/messages/{thread_id}", data={"csrf_token": csrf(buyer), "body": "Is this the 2024 model?"}).status_code == 302
    seller_inbox = seller.get("/messages/")
    assert unique_title in seller_inbox.text and "Student 1" in seller_inbox.text
    assert unique_title in buyer.get("/messages/").text and "Student 0" in buyer.get("/messages/").text
    assert seller.post(f"/messages/{thread_id}", data={"csrf_token": csrf(seller), "body": "Yes, ¥125.43."}).status_code == 302
    assert "Yes, ¥125.43." in buyer.get(f"/messages/{thread_id}").text
    assert outsider.get(f"/messages/{thread_id}").status_code == 403
    assert outsider.get(f"/messages/{thread_id}/poll?after=0").status_code == 403
    polled = buyer.get(f"/messages/{thread_id}/poll?after=0")
    assert polled.status_code == 200 and len(polled.json) == 2

    bought = buyer.post(f"/market/{product_id}/buy", data={"csrf_token": csrf(buyer)})
    assert bought.status_code == 302
    with app.app_context():
        state = one("SELECT p.status,o.order_id,o.status AS order_status FROM products p JOIN orders o ON o.active_product_id=p.product_id WHERE p.product_id=%s", (product_id,))
        assert state["status"] == "reserved" and state["order_status"] == "requested", state
    assert seller.post(f"/orders/{state['order_id']}/accept", data={"csrf_token": csrf(seller)}).status_code == 302
    assert buyer.post(f"/orders/{state['order_id']}/pay", data={"csrf_token": csrf(buyer)}).status_code == 302
    assert seller.post(f"/orders/{state['order_id']}/handoff", data={"csrf_token": csrf(seller)}).status_code == 302
    assert buyer.post(f"/orders/{state['order_id']}/confirm", data={"csrf_token": csrf(buyer)}).status_code == 302
    with app.app_context():
        state = one("SELECT p.status,o.status AS order_status FROM products p JOIN orders o ON o.active_product_id=p.product_id WHERE p.product_id=%s", (product_id,))
        assert state == {"status": "sold", "order_status": "completed"}, state
    assert f"<h2>{unique_title}</h2>" not in buyer.get("/market/?q=" + unique_title.replace(" ", "+")).text
    buyer_profile = buyer.get("/auth/profile").text
    seller_profile = seller.get("/auth/profile").text
    assert unique_title in buyer_profile and "Student 0" in buyer_profile
    assert unique_title in seller_profile and "Student 1" in seller_profile and "sold" in seller_profile
    assert outsider.post(f"/messages/start/product/{product_id}", data={"csrf_token": csrf(outsider)}).status_code == 403
    seller_reopened = seller.post(f"/messages/start/product/{product_id}", data={"csrf_token": csrf(seller)})
    assert seller_reopened.location == started.location
    assert buyer.post(f"/messages/{thread_id}", data={"csrf_token": csrf(buyer), "body": "Thanks!"}).status_code == 302
    assert "Thanks!" in seller.get(f"/messages/{thread_id}").text
    assert outsider.post(f"/market/{product_id}/images/1/delete", data={"csrf_token": csrf(outsider)}).status_code == 404

    # Even when a buyer purchases without chatting first, either party can begin a private handoff chat.
    direct = seller.post("/market/new", data={"csrf_token": csrf(seller), "title": "Direct purchase " + uuid4().hex[:8],
                                             "category_id": "1", "price": "20.00"})
    direct_id = int(direct.location.rstrip("/").split("/")[-1])
    assert buyer.post(f"/market/{direct_id}/buy", data={"csrf_token": csrf(buyer)}).status_code == 302
    handoff = seller.post(f"/messages/start/product/{direct_id}", data={"csrf_token": csrf(seller)})
    assert handoff.status_code == 302
    assert "Student 1" in seller.get(handoff.location).text

    ride = seller.post("/rides/new", data={"csrf_token": csrf(seller), "origin_id": "1", "destination_id": "3",
                                           "departure_time": (datetime.now() + timedelta(days=3)).strftime("%Y-%m-%dT%H:%M"),
                                           "total_seats": "2", "price_per_seat": "6.50"})
    assert ride.status_code == 302
    ride_id = int(ride.location.rstrip("/").split("/")[-1])
    ride_page = buyer.get(f"/rides/{ride_id}").text
    assert "Initiator: Student 0" in ride_page and "Driver:" not in ride_page
    ride_chat = buyer.post(f"/messages/start/ride/{ride_id}", data={"csrf_token": csrf(buyer)})
    assert ride_chat.status_code == 302
    assert buyer.post(ride_chat.location, data={"csrf_token": csrf(buyer), "body": "Can I bring a suitcase?"}).status_code == 302
    assert "Can I bring a suitcase?" in seller.get(ride_chat.location).text
    print(f"Photo, buyer/seller histories, sold delisting, ride initiator and private chat passed (product {product_id}, ride {ride_id}).")


if __name__ == "__main__":
    main()
