# CampusConnect: A Campus Marketplace and Ride-Sharing Database Application

> **Draft only.** Replace every `[TO FILL]` with verified information. Export the finished report as `XXXX-report.pdf` using your assigned group number or naming convention. The local benchmark values below come from recorded runs; verify their setup and add your own analysis before submission. No team contribution is claimed here.

## 1. Group Information

- Group number: [TO FILL]
- Members' full names and undergraduate majors: [TO FILL]
- Submission date: [TO FILL]

## 2. Contribution Statement

| Member | Actual design, implementation, testing, writing and video contributions |
| --- | --- |
| [TO FILL] | [TO FILL] |
| [TO FILL] | [TO FILL] |
| [TO FILL] | [TO FILL] |
| [TO FILL] | [TO FILL] |

Describe cross-review and integration work as actually performed. The original five-person division was a planning suggestion, not evidence of individual contribution.

## 3. Project Overview

Students may need to buy or sell used books and everyday goods while coordinating travel between campus and nearby accommodation. CampusConnect addresses these two needs through one account and a relational database. The target users are enrolled students, particularly those living away from campus. The goal is a working web application that demonstrates data modelling, SQL queries, constraints, indexing and transaction correctness.

The implemented scope includes staged item purchases with virtual demo credits, up to four photos per listing, structured item search, fixed-location ride publication and seat booking, private conversations, transaction histories, administration and SQL-view statistics. The system does not process real payments or withdrawals, verify student identity or use live maps. It is a course prototype rather than a deployable commercial service.

### Requirements

| User action | Main tables | Database invariant |
| --- | --- | --- |
| Request, pay, hand over or cancel an item purchase | `products`, `orders`, `order_events` | At most one active order per product; each transition has an actor and allowed source state |
| Hold, settle or return virtual credits | `wallet_accounts`, `wallet_entries` | Wallet balances, ledger, product and order state change atomically |
| Review a completed transaction | `order_reviews`, `orders` | One buyer rating per completed order |
| Manage accounts, categories and listings | `users`, `categories`, `moderation_actions` | Only authorized roles may change them; moderation actions are audited |
| Publish and book a ride | `rides`, `ride_bookings` | Available seats cannot fall below zero |
| Cancel a booking | `rides`, `ride_bookings` | One seat is restored exactly once |
| Search and inspect history | All domain tables | Foreign keys keep references valid |
| Upload item photos | `products`, `product_images` | At most four ordered photos per product; files are validated and normalized |
| Chat about an item or ride | `conversations`, `conversation_messages` | Only the two conversation participants may read or write messages |

## 4. Technical Design

The application has a browser interface rendered by Flask/Jinja, Python route and service logic, and MySQL 8/InnoDB storage. `campusconnect/auth.py` handles login and profile changes; `marketplace.py` handles listings, photos and search; `orders.py` handles controlled order transitions; `wallet.py` handles virtual credits; `admin.py` handles accounts and moderation; `rides.py` handles rides and bookings; `messages.py` handles private conversations; `dashboard.py` reads SQL views and other aggregates. `images.py` checks uploads with Pillow. `db.py` provides per-request connections and transactions. The editable architecture figure is [`diagrams/CampusConnect_Architecture.drawio`](diagrams/CampusConnect_Architecture.drawio); export it as an image and insert it here in the PDF. The diagrams can be regenerated with `python -m scripts.build_course_diagrams`.

SQL parameters are bound rather than concatenated from user input. Passwords are stored as salted hashes. Session cookies are HTTP-only and same-site; modifying forms use a session form token. Routes verify ownership before changes. Photo uploads are checked for type, size and dimensions, converted to JPEG and stored under generated names. Chat read and write routes verify both participants. These measures protect a classroom prototype, but production deployment would also require HTTPS, rate limits, verified accounts, more complete security review and UTC date handling.

### Data flow example: seat booking

The passenger submits a booking form. Flask verifies the session and token, starts a transaction and locks the ride row with `SELECT ... FOR UPDATE`. It checks status, departure time, driver identity, capacity and existing booking. It inserts or reactivates one booking row, decrements `available_seats`, and commits. An exception rolls back both changes. The response then displays the updated ride detail.

## 5. Database Design and Implementation

### 5.1 ER diagram and schema

The editable three-page ER figure is [`diagrams/CampusConnect_ER.drawio`](diagrams/CampusConnect_ER.drawio). Its first page shows all fifteen physical tables; the other pages enlarge marketplace/order and ride/chat relationships for the PDF. Figure labels use the column names in [`database/schema.sql`](../database/schema.sql). The complete model has 23 physical foreign keys and four typed, application-validated references from `conversations` and `moderation_actions` to products or rides. The two SQL views are derived outputs, not extra base tables.

| Area | Tables and purpose | Important relationship / constraint |
| --- | --- | --- |
| Accounts and shared lookup | `users`, `locations`, `categories` | A user optionally belongs to a dormitory; categories and locations are reused by listings and routes. |
| Second-hand market | `products`, `product_images` | Each product belongs to one seller and category; an item has up to four ordered image rows. |
| Orders and reviews | `orders`, `order_events`, `order_reviews` | A product can have historical orders, but the generated unique `active_product_id` permits at most one active/completed order; each order has many events and at most one review. |
| Virtual credits | `wallet_accounts`, `wallet_entries` | A user owns one account; each balance change has a signed ledger entry, optionally associated with an order. |
| Shared rides | `rides`, `ride_bookings` | A ride has one initiating user (`driver_id` in the physical legacy schema) and many bookings; `(ride_id, passenger_id)` is unique. |
| Communication and audit | `conversations`, `conversation_messages`, `moderation_actions` | Conversations have starter and owner users and many messages; moderation actions record actor, target type, target ID and reason. |

The `driver_id` column is the legacy physical name for the ride **initiator**, as displayed in the interface; it is not proof that this person is a licensed driver. For `conversations.subject_type/subject_id` and `moderation_actions.target_type/target_id`, the typed target is not a MySQL foreign key and is shown as a dashed relationship in the ER figure.

Primary keys identify rows, foreign keys prevent orphan references, unique keys enforce email and booking/product rules, and `CHECK` constraints keep prices and seat counts within valid ranges. `available_seats` is a derived count maintained transactionally. It should equal `total_seats` minus active bookings for an open ride. MySQL 8 is required for enforced `CHECK` constraints.

The conversation subject uses `subject_type` and `subject_id` to refer to either a product or ride. MySQL cannot enforce one foreign key to two target tables; the application validates and locks the target before creating a conversation. Seller and buyer history are two views of the same `orders` rows. A sold item is excluded from the public marketplace query but remains accessible in both parties' history.

### 5.2 Normalization

Columns contain atomic values (1NF). All physical primary keys are single columns, including the shared-key `wallet_accounts.user_id` and `order_reviews.order_id`, so there are no partial dependencies on a composite primary key (2NF). The unique composite keys are constraints rather than primary keys. Category and location names live in lookup tables instead of repeating in product, ride or user rows (3NF). Seller identity is derived through `products.seller_id` rather than copied into each order; the agreed sale price is deliberately snapshotted as `orders.transaction_price` so later listing price changes cannot rewrite historical agreements. `rides.available_seats` and wallet account balances are intentionally maintained summaries. They improve common reads but require transactions and reconciliation against bookings and ledger entries.

### 5.3 Queries and indexes

Representative executable SQL is in [`database/queries.sql`](../database/queries.sql) and [`database/demo_checks.sql`](../database/demo_checks.sql). The product filter combines status, category, condition, pickup location and price; the route query uses origin, destination, status and departure time. The `v_seller_credit` view calculates completed sales, handover time, rating and refund rate; `v_category_trend` calculates listings, sales and mean sale price for the latest seven days. Views read current base-table data and are not directly indexed in MySQL; base-table indexes and `EXPLAIN` matter. A title query using `LIKE '%word%'` does not use a normal B-tree title index; Chinese ngram full-text search is a possible extension.

| Index / constraint | Defined in | Supported access or invariant |
| --- | --- | --- |
| `idx_products_search(status, category_id, item_condition, pickup_location_id, price)` | `schema.sql` | Structured available-item search; the leftmost-prefix rule determines which predicates help. |
| `idx_products_filter(category_id, status, price)` and `idx_products_recent(status, created_at)` | `indexes.sql` | Alternative category/price and recent-listing paths; the optimizer may choose either. |
| `idx_rides_route(origin_id, destination_id, status, departure_time)` | `indexes.sql` | Upcoming rides by route. |
| `idx_orders_buyer_time(buyer_id, created_at)` | `indexes.sql` | Buyer's newest orders. |
| `idx_message_thread(conversation_id, message_id)` and `idx_message_unread(conversation_id, read_at, sender_id)` | `schema.sql` | Thread paging and per-conversation unread counts. |
| `uq_active_order_product(active_product_id)` | `schema.sql` | Prevents concurrent active/completed orders for one item. |
| `uq_ride_passenger(ride_id, passenger_id)` | `schema.sql` | One booking row per rider per trip, reused after cancellation. |

The recorded current-schema `EXPLAIN` plans in [`experiments/results/advanced-current.csv`](../experiments/results/advanced-current.csv) include the following examples. The `rows` values are optimizer estimates, not exact counts or a timing result.

| Query | Chosen index | Estimated rows | Relevant plan detail |
| --- | --- | ---: | --- |
| Product filter | `idx_products_search` | 239 | `Using index condition; Using filesort` |
| Upcoming rides by route | `idx_rides_route` | 60 | Range access; `Using where; Using index` |
| Buyer history | `idx_orders_buyer_time` | 3 | Backward index scan for newest orders |
| Compound item search | `idx_products_search` | 2 | Range access and index condition |
| Seven-day category trend view | Multiple base-table plans | 1,039 product rows estimated in one subquery | Includes temporary grouping and filesort; it is a candidate for improvement at larger data sizes. |

Do not claim every query improves: indexes also cost space and slow writes. For the presentation, capture a fresh `EXPLAIN` in Workbench or the MySQL client to demonstrate that the submitted database still has these indexes.

### 5.4 Transactions and concurrency

Purchase requests, payments, confirmations, refunds and ride bookings use row locks plus transactions. A request reserves a one-unit item; seller acceptance makes it payable. Demo payment moves the order price from buyer available to held credits. After seller handover and buyer receipt confirmation, held credits move to seller available credits and the item becomes sold. Before completion, a confirmed return releases buyer held credits. After completion, a return transfers available credits from seller back to buyer, requiring sufficient seller balance. The item is relisted only after the seller confirms its return. Completed orders cannot be directly cancelled. The same transaction writes the ledger, order event, balance and status changes. The generated unique active-order key prevents duplicate simultaneous purchases. `scripts/check_wallet_workflow.py` races two payments; only one can succeed. Ride capacity is checked while holding the ride row lock.

## 6. Evaluation and Results

### 6.1 Experimental setup

| Item | Actual value |
| --- | --- |
| Operating system | Windows 10 Pro (local development machine) |
| CPU / RAM | Intel Core i7-12700KF / 31.8 GiB |
| Python / Flask / MySQL versions | Python 3.12.3 / Flask 3.1.3 / MySQL 8.0.42 |
| Database engine | InnoDB |
| Data sizes and seed | 1,000 products, 1,000 rides, 200 orders, 300 bookings; seed 42 |
| Index configuration | Baseline: schema-created primary/foreign/unique indexes. After: five additional indexes from `database/indexes.sql` |
| Number of repetitions | 20 timed executions per query, after one warm-up |

Generate data with `scripts/generate_data.py`, using a disposable database for each size. Run `experiments/benchmark.py` before and after creating secondary indexes on the same data. Record median and P95 latency, optimizer estimated rows and plans. Repeat on 1K and 10K rows; 100K is optional if resources permit. Warm-up executions are excluded from timing. The measured latency includes Python client and local database overhead.

### 6.2 Query efficiency and scalability

| Query | Data size | Before median / P95 ms | After median / P95 ms | EXPLAIN evidence and interpretation |
| --- | ---: | ---: | ---: | --- |
| Product category and price | 1K | 0.662 / 0.798 | 0.980 / 1.066 | Optimizer chose `idx_products_recent` after indexing and estimated 800 rows, versus the baseline category index at 292 rows. Slower in this run. |
| Ride route and departure time | 1K | 0.615 / 0.861 | 0.467 / 0.573 | Optimizer chose `idx_rides_route` after indexing; faster in this run. |
| Buyer history | 1K | 0.138 / 0.225 | 0.147 / 0.218 | Both plans estimate three rows; no clear latency improvement. |
| Category aggregate | 1K | 0.212 / 0.337 | 0.287 / 0.364 | Both plans scan 1,000 index entries; extra index did not help. |

The 1K before/after measurements predate migration 004. They show that indexes are query-specific: product filtering slowed in that run, while ride-route filtering improved. Current-schema measurements are in `experiments/results/advanced-current.csv`: on the existing local data the compound item search median was 0.170 ms, seller view lookup 0.441 ms and category-trend view 1.330 ms over 20 repetitions. These runs used different schema states and must not be compared as one before/after experiment. Repeat on a clean current-schema database and at 10K rows before making scalability claims. No larger-scale results have been collected yet.

### 6.3 Correctness and usability

| Scenario | Expected invariant | Actual observed result |
| --- | --- | --- |
| Two buyers race for one product | Exactly one active request and status `reserved` | Two independent connections: one success, one rejected; final active order count 1, product `reserved`. |
| Two passengers race for the last seat | One succeeds; no negative capacity | Two independent connections: one success, one rejected; final available seats 0 and active bookings 1. |
| Booking cancellation and rebooking | Same booking row reused; capacity correct | Live smoke flow passed: one-seat ride was booked, cancelled, rebooked and then cancelled by its driver; final capacity 1 and active bookings 0. |
| Invalid or unauthorized form | No unauthorized change | Form token rejection covered by automated test; additional manual authorization checks [TO FILL]. |
| Register, search, publish, purchase and book | Complete flows visible in UI | Live HTTP smoke check passed for key pages, item purchase and ride booking; manual screen review [TO FILL]. |
| Upload and replace an item photo | Valid file appears on listing/detail; invalid file rejected | Live integration check passed with PNG converted to JPEG; invalid bytes rejected and deletion/replacement verified. |
| Buyer and seller history after purchase | One order appears in both profiles; sold item leaves public listing | Live integration check passed. |
| Insufficient virtual credits | No partial debit or status change | Live wallet check passed; account balances and order state remained unchanged. |
| Two payment attempts race | One payment; one available debit and one held credit | Two independent connections: one success, one rejected; ledger has exactly the two entries for one payment. |
| Return after handover | Held credits refunded, item relisted, event history preserved | Live wallet check passed. |
| Return after completion | Item stays sold during request; confirmed return transfers seller credits back to buyer | Live wallet check passed. |
| Completed order cancellation | Cannot relist or reverse seller settlement by a direct cancel | Live wallet and admin checks passed. |
| Seller view and review | Five-star review and correct sales/refund counts | Named demo seed and live view checks passed. |
| Chief and moderator authorization | Public registration cannot gain a role; moderator cannot edit users or categories | Local integration check passed for promotion, demotion, role boundaries, moderation audit and category changes. |
| Cancel or moderate transactions | Cancelling relists, while moderation removal prevents relisting | Local integration check passed for request, acceptance, confirmation, cancellation, restore and takedown. |
| Private product and ride chat | Two participants exchange messages; unrelated user denied | Live integration check passed for both subject types; unrelated user received HTTP 403 on thread and poll. |
| Unread message notification | Only incoming unread messages count; opening or polling a thread clears them | Live notification check passed for sender, recipient and unrelated user. |

The concurrency run saved exact attempts and final rows in `experiments/results/concurrency.json`. `scripts/seed_demo.py` creates reproducible named edge cases and `database/demo_checks.sql` checks ledger reconciliation and active-order uniqueness. Capture screenshots and perform the remaining manual checks before final submission.

### 6.4 Limitations of the evaluation

Synthetic data may not match real campus behavior. Query timing on one computer does not establish production scalability. The generator creates roughly 20% sold products and 30% booked rides; these ratios are chosen for experiments and are not estimates of real campus activity. Report the actual generated counts and any changes to the fixture method.

## 7. Challenges and Lessons Learned

Complete this section after implementation and testing. Candidate topics to discuss only if actually encountered: preserving seat consistency across booking and cancellation, avoiding duplicate sales under concurrent requests, choosing compound-index column order, interpreting `EXPLAIN`, and integrating independent team modules. State the observed problem, evidence, fix and lesson. Future work could include pagination, full-text search, account verification, UTC time handling and production security controls.

## 8. References

Add exact URLs and access dates for resources actually used, including MySQL 8 Reference Manual, Flask and Werkzeug documentation, Faker documentation, course material, icons or snippets. Cite copied or adapted code precisely. Do not list a resource that was not used.

## 9. Links to Deliverables

- Source repository: [TO FILL: working URL]
- 5–8 minute demonstration video: [TO FILL: accessible URL]

## Final submission check

- [ ] Team names, majors, actual contributions and group number verified
- [ ] ER and architecture diagrams rendered in PDF
- [ ] Real query plans, timings, concurrency results and screenshots inserted
- [ ] Claims match the submitted code and database
- [ ] References and external resource citations complete
- [ ] Repository and video links accessible to the instructor
- [ ] PDF exported with the teacher's required filename pattern
