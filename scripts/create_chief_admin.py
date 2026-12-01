"""Create the sole initial chief administrator outside the public web UI."""
import argparse
import getpass
import secrets
from pathlib import Path

from werkzeug.security import generate_password_hash

from campusconnect import create_app
from campusconnect.db import one, transaction
from campusconnect.wallet import create_wallet


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--email", default="chief@campusconnect.local")
    parser.add_argument("--name", default="Chief Admin")
    parser.add_argument("--generate-file", type=Path, help="Write a generated password to a local ignored file")
    args = parser.parse_args()
    app = create_app()
    with app.app_context():
        if one("SELECT user_id FROM users WHERE role='admin' LIMIT 1"):
            raise SystemExit("A chief administrator already exists; no account was changed.")
        if one("SELECT user_id FROM users WHERE email=%s", (args.email.lower(),)):
            raise SystemExit("This email is already used; choose another email.")
        if args.generate_file:
            password = secrets.token_urlsafe(24)
        else:
            password = getpass.getpass("Choose a chief administrator password (12+ characters): ")
            if password != getpass.getpass("Repeat password: "):
                raise SystemExit("Passwords do not match.")
        if len(password) < 12:
            raise SystemExit("Password must have at least 12 characters.")
        with transaction() as cur:
            cur.execute("INSERT INTO users (username,email,password_hash,role) VALUES (%s,%s,%s,'admin')",
                        (args.name, args.email.lower(), generate_password_hash(password)))
            create_wallet(cur, cur.lastrowid)
    if args.generate_file:
        args.generate_file.parent.mkdir(parents=True, exist_ok=True)
        args.generate_file.write_text(f"Email: {args.email.lower()}\nPassword: {password}\n", encoding="utf-8")
        print(f"Chief administrator created. Credentials saved to {args.generate_file}.")
    else:
        print("Chief administrator created.")


if __name__ == "__main__":
    main()
