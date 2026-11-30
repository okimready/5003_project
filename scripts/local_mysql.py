"""Start the project's private MySQL instance on 127.0.0.1:3307 (Windows)."""
import socket
import subprocess
import sys
import time
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
LOCAL = ROOT / ".local_mysql"
SERVER = Path(r"C:\Program Files\MySQL\MySQL Server 8.0\bin\mysqld.exe")


def listening():
    try:
        with socket.create_connection(("127.0.0.1", 3307), timeout=1):
            return True
    except OSError:
        return False


def main():
    if len(sys.argv) != 2 or sys.argv[1] not in {"start", "status"}:
        raise SystemExit("Usage: python -m scripts.local_mysql start|status")
    if sys.argv[1] == "status":
        print("Private MySQL: running" if listening() else "Private MySQL: stopped")
        return
    if listening():
        print("Private MySQL is already running on port 3307.")
        return
    if not (LOCAL / "data").exists():
        raise SystemExit("Private data directory is missing; initialization is required.")
    if not SERVER.exists():
        raise SystemExit("MySQL Server 8.0 executable was not found.")
    LOCAL.mkdir(exist_ok=True)
    log = (LOCAL / "server.log").open("a", encoding="utf-8")
    process = subprocess.Popen(
        [str(SERVER), "--no-defaults", f"--basedir={SERVER.parents[1]}",
         f"--datadir={LOCAL / 'data'}", "--port=3307", "--bind-address=127.0.0.1",
         "--mysqlx=0", f"--log-error={LOCAL / 'mysql.err'}"],
        stdin=subprocess.DEVNULL, stdout=log, stderr=log,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )
    log.close()
    for _ in range(60):
        if listening():
            print(f"Private MySQL running on port 3307 (process {process.pid}).")
            return
        if process.poll() is not None:
            raise SystemExit(f"MySQL exited with code {process.returncode}; see {LOCAL / 'mysql.err'}")
        time.sleep(1)
    raise SystemExit(f"MySQL did not become ready; see {LOCAL / 'mysql.err'}")


if __name__ == "__main__":
    main()
