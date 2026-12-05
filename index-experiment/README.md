# Current-schema index experiment

The two queries come directly from `experiments/benchmark.py` in [CampusConnect commit 99caa372](https://github.com/okimready/5003_project/tree/99caa37216a2833d5b682d49cf9e86691da48cb1). The experiment uses the repository schema, seed data, data generator and five optional indexes from that revision.

| File | Contents |
| --- | --- |
| `summary.csv` | Median and nearest-rank P95 in milliseconds, rows returned and selected query plan for each of eight conditions |
| `timings.csv` | All 960 timed executions, labeled by condition and round |
| `plans-and-fixtures.json` | Exact SQL and parameters, full EXPLAIN rows, indexes, table counts and checksums, and returned-ID comparisons |
| `run_benchmark.py` | Standalone driver for a new temporary MySQL instance |

## Method

On an Apple M5 Mac with 16 GiB RAM, macOS 26.7.3, Python 3.13.15, PyMySQL 1.2.4, Faker 39.1.0 and MySQL 8.0.42, the driver generated one fixture at each scale with seed 42. The 1K fixture contained 1,000 products and 1,000 rides, 50 users, 200 orders and 300 bookings. Each count was ten times larger in the 10K fixture. Python fixture dates and the MySQL session clock were fixed to 2026-12-03 12:00 UTC. Both measured schemas received copies of every stored row in primary-key order. All 15 table checksums matched the fixture at each scale. Each baseline retained its normal schema and foreign-key indexes. The other copy received the five indexes in `database/indexes.sql`. InnoDB may replace automatically generated foreign-key support indexes with a qualifying added index. Index inventories for both conditions are recorded in the JSON.

The two queries ran after `ANALYZE TABLE products, rides`. They shared a server with a 128 MiB buffer pool and used two local socket connections. Six rounds alternated which schema went first and reversed the order of the two queries. Each query/condition block began with one discarded warm-up and retained 20 timings (120 per condition). Timings include query execution and client-side fetching of 50 rows. All four baseline/indexed comparisons returned the same 50 IDs and the same sequence of sort-key values. The published P95 is the 114th ordered observation of 120. EXPLAIN row counts are optimizer estimates.

At 1K, the product filter kept the same access path. Its median moved from 0.1925 to 0.1941 ms and its P95 fell. At 10K, MySQL switched to the optional category/status/price index, avoided a filesort, and the median fell from 0.8280 to 0.1816 ms. At both scales the route query used the new covering route index and avoided the filesort. The measurements describe warm local reads of these two queries on these fixtures. They do not quantify concurrent-user throughput, cold-start performance, or index maintenance cost.

## Reproduce

Check out the pinned revision shown above, install its Python requirements, and provide a MySQL 8 distribution containing `bin/mysqld`, `bin/mysql` and `bin/mysqladmin`. Run from an ordinary macOS or Linux user account:

```sh
python run_benchmark.py \
  --mysql-home /path/to/mysql \
  --repo /path/to/5003_project \
  --out /path/to/new-results
```

The driver verifies the five core source files against their Git blob IDs. It uses a new temporary data directory beneath `/tmp`, disables network listeners, and removes the temporary server and data at shutdown. Timing and optimizer choices can vary across systems.
