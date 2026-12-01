from campusconnect import create_app, messages


def test_new_empty_conversation_renders(monkeypatch):
    monkeypatch.setattr(messages, "conversation_for_user", lambda conversation_id: {
        "conversation_id": conversation_id,
        "subject_type": "product",
        "subject_id": 1,
        "product_title": "Test item",
        "partner_name": "Another student",
    })
    monkeypatch.setattr(messages, "all_rows", lambda sql, params=(): ())
    monkeypatch.setattr(messages, "execute", lambda sql, params=(): 0)
    app = create_app({"TESTING": True, "SECRET_KEY": "test-secret"})
    client = app.test_client()
    with client.session_transaction() as session:
        session["user_id"] = 1
        session["username"] = "Student"
    page = client.get("/messages/1")
    assert page.status_code == 200
    assert "No messages yet. Say hello!" in page.text
