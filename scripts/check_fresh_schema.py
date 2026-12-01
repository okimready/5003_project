"""Build and inspect the complete schema in a disposable uniquely named database."""
from pathlib import Path
from uuid import uuid4

import pymysql
from pymysql.constants import CLIENT

ROOT = Path(__file__).resolve().parents[1]


def main():
    name = "campusconnect_schema_check_" + uuid4().hex[:10]
    password = (ROOT / ".local_mysql/admin_password.txt").read_text(encoding="utf-8").strip()
    schema = (ROOT / "database/schema.sql").read_text(encoding="utf-8").replace("campusconnect", name)
    seed = (ROOT / "database/seed.sql").read_text(encoding="utf-8").replace("campusconnect", name)
    db = pymysql.connect(host="127.0.0.1", port=3307, user="root", password=password,
                         autocommit=True, client_flag=CLIENT.MULTI_STATEMENTS)
    try:
        with db.cursor() as cur:
            cur.execute(schema)
            while cur.nextset():
                pass
            cur.execute(seed)
            while cur.nextset():
                pass
            cur.execute(f"SELECT COUNT(*) FROM {name}.v_category_trend")
            assert cur.fetchone()[0] == 4
            cur.execute(f"SELECT COUNT(*) FROM {name}.v_seller_credit")
            assert cur.fetchone()[0] == 0
            cur.execute("SELECT COUNT(*) FROM information_schema.columns WHERE table_schema=%s "
                        "AND table_name='conversation_messages' AND column_name='read_at'", (name,))
            assert cur.fetchone()[0] == 1
    finally:
        with db.cursor() as cur:
            cur.execute(f"DROP DATABASE IF EXISTS {name}")
        db.close()
    print("Fresh schema, seed data and SQL views validated.")


if __name__ == "__main__":
    main()
