USE campusconnect;
INSERT IGNORE INTO categories (category_name) VALUES ('Textbooks'), ('Electronics'), ('Household'), ('Other');
INSERT IGNORE INTO locations (location_name, location_type) VALUES
('Main Campus Gate', 'campus'), ('Library', 'campus'),
('North Dormitory', 'dormitory'), ('South Dormitory', 'dormitory'),
('Train Station', 'other');
