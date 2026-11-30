# CampusConnect

A Flask + MySQL course project for a simulated student marketplace and fixed-location ride sharing. It is Track 1 (Database Application Development). Listings support photos and both services support private, in-app messages. No real payment, maps or location tracking is involved.

## Project map

| Path | Purpose |
| --- | --- |
| `campusconnect/` | Flask blueprints, database access and transaction logic |
| `templates/`, `static/` | Web interface |
| `database/schema.sql` | Tables, keys and integrity constraints |
| `database/seed.sql` | Categories and locations |
| `database/indexes.sql` | Optional secondary indexes for experiments |
| `database/queries.sql` | Representative SQL and EXPLAIN |
| `database/migrations/` | Schema changes for databases created before photos and chat |
| `campusconnect/images.py`, `campusconnect/messages.py` | Photo validation and private conversations |
| `scripts/` | Reproducible data generation |
| `experiments/` | Query timing and concurrency experiments |
| `tests/` | Automated checks |
| `docs/` | Architecture, ER diagram, report draft and video plan |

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

Run the live flow check with `python -m scripts.smoke_live`, the photo/chat check with `python -m scripts.check_new_features`, and the independent-connection race check with `python -m experiments.concurrency_demo`. The checks create additional local test records. Evidence is stored in `experiments/results/`.

The private database's root password is saved only in the ignored `.local_mysql/admin_password.txt`. Keep `.env` and `.local_mysql/` out of the online repository.

## Local setup (PowerShell)

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
```

For installation on a different computer, edit `.env` with a unique `SECRET_KEY` and that computer's MySQL credentials. The example assumes a database named `campusconnect`. In MySQL Workbench, open and execute `database/schema.sql`, then `database/seed.sql`. Run `database/indexes.sql` after a baseline benchmark if you want a before/after index comparison. Use a MySQL account with database creation permission for the schema step. Create a local application user with rights to `campusconnect` and put its credentials in `.env`. Do not commit `.env`.

If updating a database built from the earlier seven-table schema, apply `database/migrations/001_images_chat.sql` once with a database administrator account. On this computer the migration has already been applied through `python -m scripts.apply_local_migration`.

```powershell
.\.venv\Scripts\python.exe app.py
```

Open `http://127.0.0.1:5000/`. Register two users to try purchases and ride bookings. The app uses server-rendered HTML, parameterized SQL, password hashing, session login, ownership checks and form tokens.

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

The command prints each attempt and final database state. Use fresh records for each run. The expected invariants are at most one order per product and `available_seats + active_bookings = total_seats` for an open ride.

## Tests

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

## Design notes

- A row lock protects an available product during purchase. The unique `orders.product_id` key is a second guard.
- Purchase atomically creates the order and marks the product `sold`. The marketplace query shows only `available` products. Buyer purchases and seller sales are joined from the same `orders` table in the profile, so both histories agree.
- A listing can hold up to four JPEG/PNG/WebP uploads, each at most 5 MB. Pillow verifies and converts uploads to bounded JPEG files under the ignored `static/uploads/` directory. Database rows store generated filenames; deleting a photo is restricted to its seller while the listing is available.
- Product and ride conversations are private to the interested user and the listing/ride owner. A buyer and seller can also start or continue their chat after a direct purchase; unrelated users cannot start a chat about a sold item. Messages are stored in MySQL; the open thread polls for new messages every five seconds. This is near-real-time messaging without WebSockets. A third user receives HTTP 403.
- A row lock protects ride capacity. Rebooking reactivates the existing `(ride_id,passenger_id)` record. Cancelling restores one seat in the same transaction.
- The database has price, seat and foreign-key checks. Application validation gives clearer feedback.
- Dates use the database server's local time. For deployment across time zones, convert to UTC and add explicit time-zone handling.
- The project intentionally limits lists to 100 rows. Pagination is a future extension.
- `completed` rides are marked manually by their driver after departure; only those rides enter the utilization statistic.

## Submission

The teacher requires a code repository, a 5–8 minute video link and a PDF report named `XXXX-report.pdf`. `docs/report-draft.md` is an editable draft. Replace all placeholders with actual team information, measurements, screenshots and links, then export it to PDF. Record individual contributions truthfully and cite all external resources. See `docs/video-plan.md` for the demonstration sequence.
