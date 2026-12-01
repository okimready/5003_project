# Design and ER model

The authoritative editable figures are [`diagrams/CampusConnect_ER.drawio`](diagrams/CampusConnect_ER.drawio) (three pages) and [`diagrams/CampusConnect_Architecture.drawio`](diagrams/CampusConnect_Architecture.drawio). Open them in diagrams.net/draw.io, edit cells and connectors, and export PNG, SVG or PDF for the written report. Run `python -m scripts.build_course_diagrams` after changing `database/schema.sql` to regenerate the figures. The Mermaid diagrams below are abbreviated previews; the draw.io ER contains all 15 current table definitions and 23 physical foreign keys.

## Layered architecture

The editable architecture figure now uses four visual layers: browser clients, Flask web entry, business modules, and storage. The business modules are the existing Flask blueprints; shared database access uses `db.py`/PyMySQL, and photo processing uses `images.py`/Pillow before writing local JPEG files. Chat and unread alerts use HTTP JSON polling. The layers are a presentation of the current monolithic application, not separate deployed services.

```mermaid
flowchart LR
  Browser[Browser: Jinja templates and forms] --> Flask[Flask blueprints and services]
  Flask --> DB[(MySQL 8 / InnoDB)]
  Flask --> Files[(Local JPEG files)]
  Flask --> Browser
```

## Entity relationships

```mermaid
erDiagram
  LOCATIONS ||--o{ USERS : dormitory
  USERS ||--o{ PRODUCTS : sells
  CATEGORIES ||--o{ PRODUCTS : classifies
  PRODUCTS ||--o{ ORDERS : has_history
  USERS ||--o{ ORDERS : buys
  USERS ||--o{ RIDES : drives
  LOCATIONS ||--o{ RIDES : origin
  LOCATIONS ||--o{ RIDES : destination
  RIDES ||--o{ RIDE_BOOKINGS : accepts
  USERS ||--o{ RIDE_BOOKINGS : reserves
  PRODUCTS ||--o{ PRODUCT_IMAGES : shows
  USERS ||--o{ CONVERSATIONS : starts
  USERS ||--o{ CONVERSATIONS : owns
  CONVERSATIONS ||--o{ CONVERSATION_MESSAGES : contains
  USERS ||--o{ CONVERSATION_MESSAGES : sends
  USERS ||--o{ MODERATION_ACTIONS : performs
  USERS ||--|| WALLET_ACCOUNTS : owns
  USERS ||--o{ WALLET_ENTRIES : records
  ORDERS |o--o{ WALLET_ENTRIES : affects
  ORDERS ||--o{ ORDER_EVENTS : changes
  ORDERS ||--o| ORDER_REVIEWS : receives
  LOCATIONS |o--o{ PRODUCTS : pickup_location
  USERS |o--o{ ORDER_EVENTS : acts
```

`products.status` is `available`, `reserved`, `sold` or `removed`. Each physical item has one unit. A product may have multiple historical orders after cancellations, but at most one active or completed order. The generated `orders.active_product_id` and its unique index enforce this. `orders.status` moves from `requested` to `awaiting_payment`, `awaiting_handoff`, `awaiting_confirmation` and `completed`. `rejected`, `cancelled` and `refunded` release the item; `refunding` keeps it reserved until the seller confirms return. `rides.status` is `open`, `cancelled` or `completed`. A booking is `active` or `cancelled`.

`wallet_accounts` stores virtual available and held balances; `wallet_entries` is an append-only signed ledger. Every new account gets 500 virtual credits; the top-up button adds only demo credits and accepts no real money. `order_events` records actor, action and status transition. `order_reviews` permits one buyer rating per completed order. Legacy completed orders imported by migration 004 have no wallet transfer; their event is labelled `legacy_import`.

`users.role` is `user`, `moderator` or `admin`. Only the chief administrator can appoint moderators, edit account fields or manage categories. Moderators can take down and restore product or ride listings. Every such action is saved in `moderation_actions` with a reason. Restoring a ride does not restore its cancelled bookings.

`product_images` holds up to four ordered photo filenames per product. `conversations` holds a private pair of users linked to either a product or a ride. `subject_type` plus `subject_id` is a polymorphic reference, so MySQL cannot enforce a single foreign key to both target tables; the start route validates the target while locking its row. `conversation_messages` belongs to one conversation and stores its sender. All message reads verify that the current user is one of the two participants.

`conversation_messages.read_at` is NULL until the recipient opens or polls the thread. An index on `(conversation_id, read_at, sender_id)` helps count unread messages. Historical messages were marked read during migration 005. A per-user JSON count endpoint powers the header bell, while the inbox shows per-conversation counts; neither endpoint accepts a user ID from the browser.

The editable ER also shows two typed references from `conversations` and two from `moderation_actions` as dashed lines. These are application-validated `(type, id)` pairs, not physical MySQL foreign keys. The SQL views `v_seller_credit` and `v_category_trend` are derived from base tables and are not counted as extra entities.

## Normalization

Every column is atomic (1NF). Each table uses a single-column primary key, so non-key columns depend on the complete key (2NF). Categories and locations are separate tables; their names are not repeated in product, ride or user records (3NF). `rides.available_seats` is a deliberate derived-value exception to avoid counting bookings on every ride listing. It is updated in the same transaction as booking changes and is checked against `total_seats`.

## Business transactions

1. Purchase request: lock the available product, insert a requested order and event, mark the item reserved, commit. Seller acceptance makes it payable. The price is snapshotted in the order and cannot silently change during chat.
2. Demo payment: lock product, order and buyer wallet; move the price from available to held credits, append two ledger entries and mark the order awaiting handover in one transaction. Insufficient credits roll back the entire operation.
3. Handover and completion: seller records handover; buyer confirms receipt. Confirmation moves buyer held credits to seller available credits, marks the order completed and item sold, and records an event in one transaction.
4. Cancellation and return: before payment, cancel releases the item. After payment but before handover, cancel returns held credits and relists. After handover, either party may request a return. Before completion, seller confirmation releases buyer held credits; after completion it transfers seller available credits back to the buyer, requiring sufficient seller balance. The item remains reserved or sold until the returned item is confirmed, then becomes available. Imported legacy completed orders without wallet payment cannot enter automated refunds. A completed order cannot be directly cancelled. Every transition locks product, then order, then wallet rows in user-ID order.
5. Book: lock ride row, validate time/status/capacity and existing booking, insert or reactivate booking, decrement capacity, commit.
6. Cancel booking: lock ride, validate active booking, mark cancelled, increment capacity, commit.
7. Cancel ride: lock ride, cancel active bookings, reset available seats to total seats, mark ride cancelled, commit.
8. Start chat: lock the product or ride, confirm it is open or the current user is part of its active order, then insert or reuse the unique subject/starter conversation.
9. Moderation: lock the listing, cancel unpaid reservations or bookings, change status and write an audit record. A paid product order must be resolved before takedown so held credits are never stranded.

Locks are acquired in ride-then-booking order for rides. Product purchases and payments lock product, order and wallets in a consistent order. The application supports only virtual course-demo credits, not real payment, withdrawal or chargebacks.

## Indexes and tradeoffs

`idx_products_search` supports status, category, condition, pickup location and price filtering. `idx_rides_route` supports route and departure-time predicates. The history indexes support buyer and passenger lookups. `v_seller_credit` and `v_category_trend` compute aggregates from current committed rows; the dashboard reads those SQL views directly. MySQL views have no direct index, so optimize their base tables and inspect `EXPLAIN`. A leading-wildcard title search cannot use a normal B-tree index; Chinese ngram full-text search could be evaluated later. Each secondary index adds write and storage cost.
