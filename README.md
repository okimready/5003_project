# CampusConnect

A Flask + MySQL course project for a student marketplace and fixed-location ride sharing. It is Track 1 (Database Application Development). Listings support photos, structured search and private messages. Purchases use a multi-stage order workflow and virtual demo credits. No real payment, withdrawal, maps or location tracking is involved.

## Project map

| Path | Purpose |
| --- | --- |
| `campusconnect/` | Flask blueprints, database access and transaction logic |
| `templates/`, `static/` | Web interface |
| `database/schema.sql` | Tables, keys and integrity constraints |
| `database/seed.sql` | Categories and locations |
| `scripts/seed_demo.py`, `database/demo_checks.sql` | Repeatable named edge cases and SQL verification |
| `database/indexes.sql` | Optional secondary indexes for experiments |
| `database/queries.sql` | Representative SQL and EXPLAIN |
| `database/migrations/` | One-time schema changes for existing databases |
| `campusconnect/images.py`, `campusconnect/messages.py` | Photo validation and private conversations |
| `campusconnect/orders.py`, `campusconnect/wallet.py` | Order transitions and virtual-credit ledger |
| `scripts/` | Reproducible data generation |
| `experiments/` | Query timing and concurrency experiments |
| `tests/` | Automated checks |
| `docs/` | Architecture, ER diagram, report draft and video plan |
| `docs/diagrams/CampusConnect_ER.drawio` | Editable three-page ER diagram of the current schema |
| `docs/diagrams/CampusConnect_Architecture.drawio` | Editable system architecture diagram |
| `docs/图表与报告使用说明.md` | Chinese guide to figures, report sections and remaining submission items |
| `scripts/build_course_diagrams.py` | Regenerate the diagrams from the checked-in schema |

## Requirements

- Python 3.10 or newer
- MySQL 8.0 or newer (InnoDB)
- An empty local database and a MySQL user with access to it

## This computer: ready-to-use private database

This workspace has a **separate** MySQL 8 instance under `.local_mysql/` on `127.0.0.1:3307`. It does not require the password of the pre-existing MySQL Windows service on port 3306. `.env` already contains a generated application password and secret key; both files are ignored by Git. The application is currently configured for port 3307.

After restarting the computer, start the private database from the project folder:

```powershell
.\.venv\Scripts\python.exe -m scripts.local_mysql start
.\.venv\Scripts\python.exe app.py
```

Open `http://127.0.0.1:5000/`. The current test data has demo users `student0@example.test`, `student1@example.test` and so on, with password `DemoPass123!`. These accounts and the generated data are for local coursework only. The original MySQL service on port 3306 remains separate; stopping it requires an elevated PowerShell window and is not necessary to use this project.

Run the live flow check with `python -m scripts.smoke_live`, the photo/chat check with `python -m scripts.check_new_features`, the unread-notification check with `python -m scripts.check_notifications`, the wallet/refund check with `python -m scripts.check_wallet_workflow`, the admin check with `python -m scripts.check_admin_orders`, and the independent-connection race check with `python -m experiments.concurrency_demo`. `python -m scripts.check_fresh_schema` validates a disposable new database and removes it afterward. The other checks create local test records. Evidence is stored in `experiments/results/`.

Run `python -m scripts.seed_demo` to create named, reusable demo cases. It is idempotent and preserves existing data. The three demo accounts use password `DemoSeed123!`; they include a new student, a seller with a completed 5-star order and a refund, and a buyer. `database/demo_checks.sql` contains view, ledger and invariant queries for Workbench. The local database was backed up before migration 004 in the ignored `.local_mysql/` directory.

The private database's root password is saved only in the ignored `.local_mysql/admin_password.txt`. Keep `.env` and `.local_mysql/` out of the online repository.

The chief administrator login is stored in the ignored `.local_mysql/chief_admin_login.txt`. Open that file locally to sign in; do not upload or share it. The chief can edit accounts, appoint or remove moderators, and add, rename or archive product categories. Moderators can take down and restore product and ride listings with a recorded reason. The admin entrance appears in the header after a privileged login. Public registration always creates a standard user. To create the initial chief on a different database, run `python -m scripts.create_chief_admin --generate-file .local_mysql/chief_admin_login.txt` once.

## Local setup (PowerShell)

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
```

For installation on a different computer, edit `.env` with a unique `SECRET_KEY` and that computer's MySQL credentials. The example assumes a database named `campusconnect`. In MySQL Workbench, open and execute `database/schema.sql`, then `database/seed.sql`. Run `database/indexes.sql` after a baseline benchmark if you want a before/after index comparison. Use a MySQL account with database creation permission for the schema step. Create a local application user with rights to `campusconnect` and put its credentials in `.env`. Do not commit `.env`.

If updating an older database, apply the numbered migrations `001` through `005` in `database/migrations/`, each once, with a database administrator account. All five have been applied to this computer's private MySQL. The local helpers for the latest schema are `python -m scripts.apply_advanced_migration` and `python -m scripts.apply_unread_migration`; `python -m scripts.backup_local_db --label before-change` makes a private SQL backup first. Migration 005 marks historical messages read to avoid false alerts. For the local benchmark of SQL views, `python -m scripts.grant_local_view_privileges` grants the app user `SHOW VIEW`.

```powershell
.\.venv\Scripts\python.exe app.py
```

Open `http://127.0.0.1:5000/`. Register two users to try purchases and ride bookings. Each new account receives 500 virtual credits. The demo wallet can add up to 1,000 virtual credits per click; it does not charge money. The app uses server-rendered HTML, parameterized SQL, password hashing, session login, ownership checks and form tokens.

Every page has a Chinese/English switch in the navigation bar. Interface translations live in `campusconnect/i18n.py`; the shared button lives in `templates/base.html`. The switch keeps the current URL and filter query, and the choice survives login/logout in the browser session. User-entered text is displayed as entered.

## Data and experiments

Use a **separate disposable database** for synthetic data. `generate_data.py` requires an empty `users` table and creates demo accounts with password `DemoPass123!`; never expose them on a public server.

```powershell
.\.venv\Scripts\python.exe -m scripts.generate_data --size 1000 --seed 42
.\.venv\Scripts\python.exe -m experiments.benchmark --label 1k-before --repeats 20
```

Next create indexes from `database/indexes.sql`, run `benchmark` with label `1k-after`, and compare the CSV files in `experiments/results/`. For 10K or 100K records, reset the disposable database and regenerate from scratch with the same seed. Record MySQL version, hardware and conditions. A warm-up query is discarded; timings are client-observed latency, so network and Python overhead are included. `EXPLAIN` row counts are optimizer estimates, not actual reads. Keyword search with `%term%` does not benefit from a normal B-tree index.

To test concurrency, create an available product or an open ride with one seat, then run with two or more registered user IDs (excluding seller or driver):

```powershell
.\.venv\Scripts\python.exe -m experiments.concurrency product 1 2 3
.\.venv\Scripts\python.exe -m experiments.concurrency ride 1 2 3
```

The command prints each attempt and final database state. Use fresh records for each run. The expected invariants are at most one active order per product and `available_seats + active_bookings = total_seats` for an open ride. A successful purchase attempt creates a `requested` order and reserves the item. The current-schema benchmark is `experiments/results/advanced-current.csv`; the older `1k-before` and `1k-after` files predate migration 004 and are not directly comparable to it.

## Tests

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

## Design notes

- A row lock protects an available product during a purchase request. The unique generated `orders.active_product_id` key is a second guard while permitting cancelled transaction history.
- A request reserves the product. The seller accepts, the buyer pays virtual credits, the seller records handover and the buyer confirms receipt. At completion, the held credits move to the seller and the product becomes `sold`. Before handover, either party may cancel; a paid cancellation atomically returns held credits. After handover, the parties use the return flow. After completion, a refund transfers available demo credits from seller back to buyer only after the seller confirms the return and has sufficient balance. The product relists only then. A completed order cannot be directly cancelled and relisted. Imported historical completed orders without wallet payment are not eligible for automated demo-credit refunds. Profiles show the same order state and history to both parties.
- `wallet_accounts` keeps available and held demo credits. `wallet_entries` records every change. Order status, wallet balances, ledger entries and product status change in the same database transaction. `order_events` records actor and transition. `order_reviews` permits one rating for a completed order.
- Product search combines keyword, category, condition, pickup location, price range and sorting. `v_seller_credit` and `v_category_trend` are SQL views used by the statistics page. MySQL views themselves are not indexed; inspect and index their base tables if needed.
- A listing can hold up to four JPEG/PNG/WebP uploads, each at most 5 MB. Pillow verifies and converts uploads to bounded JPEG files under the ignored `static/uploads/` directory. Database rows store generated filenames; deleting a photo is restricted to its seller while the listing is available.
- Product and ride conversations are private to the interested user and the listing/ride owner. A buyer and seller can also start or continue their chat after a direct purchase; unrelated users cannot start a chat about a sold item. Messages are stored in MySQL; the open thread polls for new messages every five seconds. This is near-real-time messaging without WebSockets. A third user receives HTTP 403.
- The bell in the upper-right navigation shows the count of unread incoming messages, capped visually at `99+`. It links to the inbox, which highlights unread conversations. Opening a thread marks its incoming messages read; polling an open thread marks newly delivered messages read. The bell refreshes on page load, on return to the tab and every ten seconds while visible.
- A row lock protects ride capacity. Rebooking reactivates the existing `(ride_id,passenger_id)` record. Cancelling restores one seat in the same transaction.
- The database has price, seat and foreign-key checks. Application validation gives clearer feedback.
- Dates use the database server's local time. For deployment across time zones, convert to UTC and add explicit time-zone handling.
- The project intentionally limits lists to 100 rows. Pagination is a future extension.
- `completed` rides are marked manually by their driver after departure; only those rides enter the utilization statistic.
- Moderation takedowns and restores are audited. Restoring a ride leaves previous bookings cancelled; passengers can book again if seats remain.

## Submission

The teacher requires a code repository, a 5–8 minute video link and a PDF report named `XXXX-report.pdf`. `docs/report-draft.md` is an editable draft. Replace all placeholders with actual team information, measurements, screenshots and links, then export it to PDF. Record individual contributions truthfully and cite all external resources. See `docs/video-plan.md` for the demonstration sequence.
