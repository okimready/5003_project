# Design and ER model

## Three-tier architecture

```mermaid
flowchart LR
  Browser[Browser: Jinja templates and forms] --> Flask[Flask blueprints and services]
  Flask --> DB[(MySQL 8 / InnoDB)]
  Flask --> Browser
```

## Entity relationships

```mermaid
erDiagram
  LOCATIONS ||--o{ USERS : dormitory
  USERS ||--o{ PRODUCTS : sells
  CATEGORIES ||--o{ PRODUCTS : classifies
  PRODUCTS ||--o| ORDERS : purchased_as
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
```

`products.status` is `available`, `sold` or `removed`. A product has zero or one order. `rides.status` is `open`, `cancelled` or `completed`. A booking is `active` or `cancelled`. The unique ride/passenger pair allows at most one booking record per person per ride; rebooking changes the existing row back to `active`.

`product_images` holds up to four ordered photo filenames per product. `conversations` holds a private pair of users linked to either a product or a ride. `subject_type` plus `subject_id` is a polymorphic reference, so MySQL cannot enforce a single foreign key to both target tables; the start route validates the target while locking its row. `conversation_messages` belongs to one conversation and stores its sender. All message reads verify that the current user is one of the two participants.

## Normalization

Every column is atomic (1NF). Each table uses a single-column primary key, so non-key columns depend on the complete key (2NF). Categories and locations are separate tables; their names are not repeated in product, ride or user records (3NF). `rides.available_seats` is a deliberate derived-value exception to avoid counting bookings on every ride listing. It is updated in the same transaction as booking changes and is checked against `total_seats`.

## Business transactions

1. Purchase: lock product row, confirm availability and different buyer, insert an order, mark sold, commit. Any error rolls back both changes.
2. Book: lock ride row, validate time/status/capacity and existing booking, insert or reactivate booking, decrement capacity, commit.
3. Cancel booking: lock ride, validate active booking, mark cancelled, increment capacity, commit.
4. Cancel ride: lock ride, cancel active bookings, reset available seats to total seats, mark ride cancelled, commit.
5. Start chat: lock the product or ride, confirm it is open and the current user is not the owner, then insert or reuse the unique subject/starter conversation.

Locks are acquired in ride-then-booking order to reduce deadlock risk. The row lock serializes competing buyers or passengers. The application does not support payment or refunds.

## Indexes and tradeoffs

`idx_products_filter` supports category/status/price filtering. `idx_rides_route` supports equality on origin/destination/status followed by a departure-time range. The history indexes support buyer and passenger lookups. A leading-wildcard title search cannot use a normal B-tree index; a full-text index could be evaluated in later work. Each secondary index adds write and storage cost, so compare query plans and measured latency before keeping it.
