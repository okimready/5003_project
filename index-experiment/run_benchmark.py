"""Rerun on macOS/Linux with MySQL 8 server binaries and the project requirements.

Usage: python run_benchmark.py --mysql-home /path/to/mysql --repo /path/to/5003_project --out /path/to/new-results
"""
import argparse
import csv
import hashlib
import importlib.metadata
import json
import math
import platform
import statistics
import subprocess
import sys
import tempfile
import time
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import pymysql

SOURCE_COMMIT = "99caa37216a2833d5b682d49cf9e86691da48cb1"
BLOB_IDS = {
    "database/schema.sql": "aa302cc89a6b44383e06def94095138e816ceade",
    "database/seed.sql": "1a699e02f725118bd73e4c234b205d766208dcb7",
    "database/indexes.sql": "d39e93f637076050cf021e4bdd7b387789002b63",
    "scripts/generate_data.py": "d20131c5f370308961dc619582e1a8e2d382756b",
    "experiments/benchmark.py": "066cdf39ac5e1f62f47334a19c7b3946c3169131",
}
NAMES = ("product_filter", "ride_route")
SORT_FIELD = {"product_filter": "price", "ride_route": "departure_time"}
SEED = 42
ROUNDS = 6
REPEATS = 20
FIXED = datetime(2026, 12, 3, 12, tzinfo=timezone.utc)


class FixtureClock(datetime):
    @classmethod
    def now(cls, tz=None):
        if tz is None:
            return FIXED.replace(tzinfo=None)
        return FIXED.astimezone(tz)


def verify_sources(repo):
    for name, expected in BLOB_IDS.items():
        data = (repo / name).read_bytes().replace(b"\r\n", b"\n")
        digest = hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()
        if digest != expected:
            raise ValueError(f"{name} does not match commit {SOURCE_COMMIT}")


def connection(socket, database=None):
    return pymysql.connect(unix_socket=str(socket), user="root", database=database,
                           charset="utf8mb4", cursorclass=pymysql.cursors.DictCursor,
                           autocommit=True, init_command=f"SET time_zone='+00:00', timestamp={int(FIXED.timestamp())}")


def rows(db, sql, args=()):
    with db.cursor() as cur:
        cur.execute(sql, args)
        return list(cur.fetchall())


def summary(samples):
    ordered = sorted(samples)
    return round(statistics.median(ordered), 4), round(ordered[math.ceil(.95 * len(ordered)) - 1], 4)


def write_csv(path, records):
    with path.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(records[0]))
        writer.writeheader()
        writer.writerows(records)


def run(args, mysql_args, socket):
    sys.path.insert(0, str(args.repo))
    from scripts import generate_data
    from experiments.benchmark import QUERIES

    def sqlfile(relative, dbname):
        script = (args.repo / relative).read_text().replace("campusconnect", dbname)
        subprocess.run(mysql_args, input=script, text=True, check=True)

    meta = {"source_commit": SOURCE_COMMIT, "query_source": "experiments/benchmark.py",
            "seed": SEED, "clock_utc": FIXED.isoformat(), "rounds": ROUNDS, "repeats": REPEATS,
            "platform": platform.platform(), "python": platform.python_version(),
            "pymysql": importlib.metadata.version("PyMySQL"), "faker": importlib.metadata.version("Faker"),
            "queries": {k: QUERIES[k] for k in NAMES}, "scales": {}}
    raw, aggregate = [], []
    with closing(connection(socket)) as admin:
        meta["server"] = rows(admin, "SELECT VERSION() AS version, @@innodb_buffer_pool_size AS buffer_pool_bytes")[0]
        for size in (1000, 10000):
            fixture = f"fixture_{size}"
            sqlfile("database/schema.sql", fixture)
            sqlfile("database/seed.sql", fixture)
            # Only the fixture clock and its database connection change. The generator's SQL,
            # sampled dimensions, seeded random draws and order of inserts are the repository's.
            with closing(connection(socket, fixture)) as fixture_db:
                with patch.object(generate_data, "get_db", return_value=fixture_db), \
                     patch.object(generate_data, "datetime", FixtureClock), \
                     patch.object(sys, "argv", ["generate_data.py", "--size", str(size), "--seed", str(SEED)]):
                    generate_data.main()
            tables = [r["TABLE_NAME"] for r in rows(admin,
                "SELECT TABLE_NAME FROM information_schema.tables WHERE table_schema=%s "
                "AND table_type='BASE TABLE' ORDER BY table_name", (fixture,))]
            scale = {"table_counts": {}, "indexes": {}, "plans": {}, "result_checks": {}}
            meta["scales"][size] = scale
            schemas = {phase: f"{phase}_{size}" for phase in ("baseline", "indexed")}
            # Build both measured schemas identically from one generated fixture. Skip generated
            # columns and preserve all stored primary keys, timestamps, hashes and other values.
            for phase, name in schemas.items():
                sqlfile("database/schema.sql", name)
                with closing(connection(socket, name)) as db:
                    rows(db, "SET FOREIGN_KEY_CHECKS=0")
                    for table in tables:
                        fields = rows(db, "SHOW FULL COLUMNS FROM " + table)
                        cols = ",".join("`" + f["Field"] + "`" for f in fields if "GENERATED" not in f["Extra"].replace("DEFAULT_GENERATED", ""))
                        pk = next(f["Field"] for f in fields if f["Key"] == "PRI")
                        rows(db, f"INSERT INTO {table} ({cols}) SELECT {cols} FROM {fixture}.{table} ORDER BY {pk}")
                    rows(db, "SET FOREIGN_KEY_CHECKS=1")
                if phase == "indexed":
                    sqlfile("database/indexes.sql", name)
                with closing(connection(socket, name)) as db:
                    rows(db, "ANALYZE TABLE products, rides")
                    scale["indexes"][phase] = {t: sorted({r["Key_name"] for r in rows(db, "SHOW INDEX FROM " + t)})
                                               for t in ("products", "rides", "orders", "ride_bookings")}
            for tbl in tables:
                checks = [rows(admin, f"CHECKSUM TABLE {name}.{tbl}")[0]["Checksum"] for name in [fixture, *schemas.values()]]
                assert checks[0] is not None and len(set(checks)) == 1, (size, tbl, checks)
                scale["table_counts"][tbl] = {"rows": rows(admin, f"SELECT COUNT(*) AS n FROM {fixture}.{tbl}")[0]["n"],
                                               "matching_mysql_checksum": checks[0]}
            with closing(connection(socket, schemas["baseline"])) as base, closing(connection(socket, schemas["indexed"])) as idx:
                dbs = {"baseline": base, "indexed": idx}
                for key in NAMES:
                    query, params = QUERIES[key]
                    scale["plans"][key] = {p: rows(db, "EXPLAIN " + query, params) for p, db in dbs.items()}
                    before, after = [rows(db, query, params) for db in dbs.values()]
                    sort_col = SORT_FIELD[key]
                    assert [r[sort_col] for r in before] == [r[sort_col] for r in after]
                    id_col = "product_id" if key == "product_filter" else "ride_id"
                    ids_a, ids_b = [{r[id_col] for r in data} for data in (before, after)]
                    scale["result_checks"][key] = {"rows": len(before), "identical_ordered_sort_values": True,
                        "shared_ids": len(ids_a & ids_b), "unique_ids_before": len(ids_a), "unique_ids_after": len(ids_b)}
                # Alternate which schema goes first for each query; reverse query order each round.
                for rnd in range(ROUNDS):
                    query_order = NAMES if rnd % 2 == 0 else tuple(reversed(NAMES))
                    for key in query_order:
                        phases = list(dbs) if rnd % 2 == 0 else list(reversed(dbs))
                        for phase in phases:
                            with dbs[phase].cursor() as cur:
                                query, params = QUERIES[key]
                                for iteration in range(REPEATS + 1):
                                    start = time.perf_counter_ns()
                                    cur.execute(query, params)
                                    cur.fetchall()
                                    elapsed = time.perf_counter_ns() - start
                                    if iteration:  # first execution of each block is a warm-up
                                        raw.append({"size": size, "query": key, "phase": phase, "round": rnd + 1,
                                                    "iteration": iteration, "elapsed_ms": elapsed / 1e6})
                for key in NAMES:
                    for phase in dbs:
                        times = [r["elapsed_ms"] for r in raw if (r["size"], r["query"], r["phase"]) == (size, key, phase)]
                        median, p95 = summary(times)
                        plan = scale["plans"][key][phase][0]
                        aggregate.append({"size": size, "query": key, "phase": phase, "timed_executions": len(times),
                            "median_ms": median, "p95_ms": p95, "returned_rows": scale["result_checks"][key]["rows"],
                            "index": plan["key"], "access": plan["type"], "estimated_rows": plan["rows"], "extra": plan["Extra"]})
    args.out.mkdir(parents=True, exist_ok=True)
    write_csv(args.out / "summary.csv", aggregate)
    write_csv(args.out / "timings.csv", raw)
    (args.out / "plans-and-fixtures.json").write_text(json.dumps(meta, indent=2, default=str) + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for flag in ("mysql-home", "repo", "out"):
        parser.add_argument("--" + flag, type=Path, required=True)
    args = parser.parse_args()
    args.mysql_home = args.mysql_home.resolve()
    args.repo = args.repo.resolve()
    verify_sources(args.repo)
    dest = args.out
    if any((dest / n).exists() for n in ("summary.csv", "timings.csv", "plans-and-fixtures.json")):
        parser.error("Choose a new output directory to preserve previous measurements.")
    mysql_bin = args.mysql_home / "bin"
    with tempfile.TemporaryDirectory(prefix="cc-index-", dir="/tmp") as scratch:
        folder = Path(scratch)
        data = folder / "data"
        socket = folder / "mysql.sock"
        server = [str(mysql_bin / "mysqld"), "--no-defaults", f"--basedir={args.mysql_home}",
                  f"--datadir={data}", f"--log-error={folder / 'mysqld.log'}"]
        subprocess.run(server + ["--initialize-insecure"], check=True)
        opts = [f"--socket={socket}", "--skip-networking", "--mysqlx=OFF", f"--pid-file={folder / 'mysqld.pid'}"]
        process = subprocess.Popen(server + opts)
        cli = ["--no-defaults", "--protocol=SOCKET", f"--socket={socket}", "--user=root"]
        try:
            for _ in range(100):
                if process.poll() is not None:
                    raise RuntimeError((folder / "mysqld.log").read_text()[-2500:])
                if socket.exists() and subprocess.run([str(mysql_bin / "mysqladmin"), *cli, "ping"], capture_output=True).returncode == 0:
                    break
                time.sleep(.15)
            else:
                raise TimeoutError("MySQL did not start")
            run(args, [str(mysql_bin / "mysql"), *cli], socket)
        finally:
            if process.poll() is None:
                process.terminate()
            process.wait(timeout=60)


if __name__ == "__main__":
    main()
