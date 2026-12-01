"""Save a private logical backup before applying a schema migration."""
from datetime import datetime
from pathlib import Path
import argparse
import re
import subprocess

ROOT = Path(__file__).resolve().parents[1]
LOCAL = ROOT / ".local_mysql"
DUMP = Path(r"C:\Program Files\MySQL\MySQL Server 8.0\bin\mysqldump.exe")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--label", default="manual", help="Short filename label, e.g. before-005")
    args = parser.parse_args()
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,40}", args.label):
        parser.error("--label must use 1-40 letters, digits, underscores or hyphens")
    if not DUMP.exists():
        raise SystemExit("mysqldump.exe was not found.")
    password = (LOCAL / "admin_password.txt").read_text(encoding="utf-8").strip()
    settings = LOCAL / "dump-client.cnf"
    backup = LOCAL / f"backup-{args.label}-{datetime.now():%Y%m%d-%H%M%S}.sql"
    settings.write_text(f"[client]\nhost=127.0.0.1\nport=3307\nuser=root\npassword={password}\n", encoding="utf-8")
    try:
        with backup.open("wb") as output:
            subprocess.run([str(DUMP), f"--defaults-extra-file={settings}", "--single-transaction",
                            "--set-gtid-purged=OFF", "--default-character-set=utf8mb4", "campusconnect"],
                           stdout=output, check=True)
    except Exception:
        backup.unlink(missing_ok=True)
        raise
    finally:
        settings.unlink(missing_ok=True)
    print(f"Private database backup saved: {backup.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
