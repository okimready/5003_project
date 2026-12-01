"""Apply the one-time transaction, wallet, search and view migration."""
from pathlib import Path

import pymysql
from pymysql.constants import CLIENT

ROOT = Path(__file__).resolve().parents[1]


def main():
    password = (ROOT / ".local_mysql" / "admin_password.txt").read_text(encoding="utf-8").strip()
    sql = (ROOT / "database/migrations/004_transactions_wallet_views.sql").read_text(encoding="utf-8")
    db = pymysql.connect(host="127.0.0.1", port=3307, user="root", password=password,
                         autocommit=True, client_flag=CLIENT.MULTI_STATEMENTS)
    try:
        with db.cursor() as cur:
            cur.execute("SELECT COUNT(*) FROM information_schema.tables WHERE table_schema='campusconnect' "
                        "AND table_name='wallet_accounts'")
            has_wallet = bool(cur.fetchone()[0])
            if has_wallet:
                cur.execute("SELECT COUNT(*) FROM information_schema.views WHERE table_schema='campusconnect' "
                            "AND table_name='v_category_trend'")
                if not cur.fetchone()[0]:
                    raise SystemExit("Migration 004 is incomplete. Restore the pre-migration backup before retrying.")
                print("Advanced migration already applied.")
                return
            cur.execute(sql)
            while cur.nextset():
                pass
    finally:
        db.close()
    print("Advanced transaction and analytics migration applied.")


if __name__ == "__main__":
    main()
