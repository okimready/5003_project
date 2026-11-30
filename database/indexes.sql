USE campusconnect;
-- Run after schema.sql. Change indexes only on a disposable database during experiments.
CREATE INDEX idx_products_filter ON products(category_id, status, price);
CREATE INDEX idx_products_recent ON products(status, created_at);
CREATE INDEX idx_rides_route ON rides(origin_id, destination_id, status, departure_time);
CREATE INDEX idx_orders_buyer_time ON orders(buyer_id, created_at);
CREATE INDEX idx_bookings_passenger ON ride_bookings(passenger_id, status);
