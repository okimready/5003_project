# CampusConnect: A Campus Marketplace and Ride-Sharing Database Application

> **Draft only.** Replace every `[TO FILL]` with verified information. Export the finished report as `XXXX-report.pdf` using your assigned group number or naming convention. No benchmark result or team contribution is claimed in this draft.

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

The implemented scope includes simulated item purchases, up to four photos per listing, fixed-location ride publication and seat booking, private conversations linked to items or rides, histories and basic statistics. The system does not process payments, verify student identity or use live maps. It is a course prototype rather than a deployable commercial service.

### Requirements

| User action | Main tables | Database invariant |
| --- | --- | --- |
| Publish and buy an item | `products`, `orders` | One product can have at most one order |
| Publish and book a ride | `rides`, `ride_bookings` | Available seats cannot fall below zero |
| Cancel a booking | `rides`, `ride_bookings` | One seat is restored exactly once |
| Search and inspect history | All domain tables | Foreign keys keep references valid |
| Upload item photos | `products`, `product_images` | At most four ordered photos per product; files are validated and normalized |
| Chat about an item or ride | `conversations`, `conversation_messages` | Only the two conversation participants may read or write messages |

## 4. Technical Design

The application has a browser interface rendered by Flask/Jinja, Python route and service logic, and MySQL 8/InnoDB storage. `campusconnect/auth.py` handles login and profile changes; `marketplace.py` handles listings, photos and orders; `rides.py` handles rides and bookings; `messages.py` handles private conversations; `dashboard.py` supplies home counts and aggregates. `images.py` checks and converts uploads with Pillow. `db.py` opens per-request connections and provides a transaction context manager. See `docs/design.md` for the architecture and entity diagram; include rendered versions in the PDF.

SQL parameters are bound rather than concatenated from user input. Passwords are stored as salted hashes. Session cookies are HTTP-only and same-site; modifying forms use a session form token. Routes verify ownership before changes. Photo uploads are checked for type, size and dimensions, converted to JPEG and stored under generated names. Chat read and write routes verify both participants. These measures protect a classroom prototype, but production deployment would also require HTTPS, rate limits, verified accounts, more complete security review and UTC date handling.

### Data flow example: seat booking

The passenger submits a booking form. Flask verifies the session and token, starts a transaction and locks the ride row with `SELECT ... FOR UPDATE`. It checks status, departure time, driver identity, capacity and existing booking. It inserts or reactivates one booking row, decrements `available_seats`, and commits. An exception rolls back both changes. The response then displays the updated ride detail.

## 5. Database Design and Implementation

### 5.1 ER diagram and schema

The ten entities are `users`, `categories`, `products`, `orders`, `locations`, `rides`, `ride_bookings`, `product_images`, `conversations` and `conversation_messages`. A user can sell many products, buy many orders, initiate many rides and reserve many seats. A category classifies many products. One product can have zero or one order; `orders.product_id` is unique. A location can act as a dormitory, ride origin or destination. A ride can have many booking records; `(ride_id, passenger_id)` is unique. Product images belong to one product. Conversations pair an interested user with the product seller or ride initiator, and each conversation has many messages. Refer to the rendered ER diagram and `database/schema.sql` for all columns and types.

Primary keys identify rows, foreign keys prevent orphan references, unique keys enforce email and booking/product rules, and `CHECK` constraints keep prices and seat counts within valid ranges. `available_seats` is a derived count maintained transactionally. It should equal `total_seats` minus active bookings for an open ride. MySQL 8 is required for enforced `CHECK` constraints.

The conversation subject uses `subject_type` and `subject_id` to refer to either a product or ride. MySQL cannot enforce one foreign key to two target tables; the application validates and locks the target before creating a conversation. Seller and buyer history are two views of the same `orders` rows. A sold item is excluded from the public marketplace query but remains accessible in both parties' history.

### 5.2 Normalization

Columns contain atomic values (1NF). Single-column primary keys mean non-key values depend on the whole key (2NF). Category and location names are stored in lookup tables, avoiding transitive dependencies and repeated edits (3NF). Available seats is the intentional denormalized field; its benefit is faster ride listing, while its cost is stricter update logic and invariant testing.

### 5.3 Queries and indexes

Representative SQL is in `database/queries.sql`. The product filter uses category, status and price; the route query uses origin, destination, status and departure time; history uses buyer or passenger ID. Aggregates show category sales and route popularity. `database/indexes.sql` defines compound indexes chosen for those predicates. A title query using `LIKE '%word%'` does not use the normal B-tree title index; full-text search is a possible extension.

Insert an actual `EXPLAIN` table or screenshot here: [TO FILL]. Explain which index was chosen, estimated rows and any scan or sort. Do not claim every query improves: indexes also cost space and slow writes.

### 5.4 Transactions and concurrency

Purchase and booking each use a row lock plus a transaction. The unique order key prevents duplicate sales even if application logic fails. Ride capacity is checked while holding the ride row lock, so concurrent passengers cannot reserve the last seat twice. Cancelling a booking restores capacity in the same transaction. Rebooking updates the existing booking row instead of violating the unique pair key. See `experiments/concurrency.py` for a test using independent connections.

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

The 1K measurements show that indexes are query-specific, and that the optimizer may choose a different index from the one intended. The product filter was slower after indexing; the ride-route query was faster. These small timings should not be treated as a general performance guarantee. Raw CSV files with the full `EXPLAIN` plans are in `experiments/results/`. Repeat at 10K and, if practical, 100K records before making scalability claims. No larger-scale results have been collected yet.

### 6.3 Correctness and usability

| Scenario | Expected invariant | Actual observed result |
| --- | --- | --- |
| Two buyers race for one product | Exactly one order and status `sold` | Two independent connections: one success, one rejected; final order count 1, product `sold`. |
| Two passengers race for the last seat | One succeeds; no negative capacity | Two independent connections: one success, one rejected; final available seats 0 and active bookings 1. |
| Booking cancellation and rebooking | Same booking row reused; capacity correct | Live smoke flow passed: one-seat ride was booked, cancelled, rebooked and then cancelled by its driver; final capacity 1 and active bookings 0. |
| Invalid or unauthorized form | No unauthorized change | Form token rejection covered by automated test; additional manual authorization checks [TO FILL]. |
| Register, search, publish, purchase and book | Complete flows visible in UI | Live HTTP smoke check passed for key pages, item purchase and ride booking; manual screen review [TO FILL]. |
| Upload and replace an item photo | Valid file appears on listing/detail; invalid file rejected | Live integration check passed with PNG converted to JPEG; invalid bytes rejected and deletion/replacement verified. |
| Buyer and seller history after purchase | One order appears in both profiles; sold item leaves public listing | Live integration check passed. |
| Private product and ride chat | Two participants exchange messages; unrelated user denied | Live integration check passed for both subject types; unrelated user received HTTP 403 on thread and poll. |

The concurrency run saved exact attempts and final rows in `experiments/results/concurrency.json`. The local smoke run created test records and asserted the invariants above. Capture screenshots and perform the remaining manual checks before final submission.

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
