--Query to inspect every constraint and its type (1.1)
SELECT 
    conrelid::regclass AS table_name,
    conname AS constraint_name,
    contype AS constraint_type,
    pg_get_constraintdef(oid) AS constraint_definition
FROM pg_constraint
WHERE connamespace = 'public'::regnamespace
ORDER BY table_name, constraint_name;

-- Query to inspect distinct constraint types in the system(1.2)
SELECT contype, COUNT(*) 
FROM pg_constraint 
WHERE connamespace = 'public'::regnamespace 
GROUP BY contype;

-- Inspect the 3 constraints that depend on existing table state rather than payload syntax:(1.3)
SELECT conname, pg_get_constraintdef(oid) 
FROM pg_constraint 
WHERE conname IN ('no_overlapping_bookings', 'no_overlapping_rates', 'reviews_booking_id_key');

-- Trigger an actual exclusion violation to see the exact Postgres error output(1.4)
INSERT INTO bookings (guest_id, room_id, stay, guests_count, nightly_rate, status)
VALUES (1, 1, daterange('2025-01-12', '2025-01-15', '[)'), 2, 4500.00, 'confirmed');

--1.5
SELECT rt.name, rt.max_occupancy 
FROM rooms r 
JOIN room_types rt ON r.room_type_id = rt.room_type_id 
WHERE r.room_id = 1;

INSERT INTO bookings (guest_id, room_id, stay, guests_count, nightly_rate, status)
VALUES (1, 1, daterange('2026-11-01', '2026-11-05', '[)'), 4, 3500.00, 'confirmed');

DELETE FROM bookings WHERE guest_id = 1 AND stay = daterange('2026-11-01', '2026-11-05', '[)');

-- Direct psql test: Check if reviews table allows inserting a review for a non-checked-out booking(1.6)
SELECT booking_id, status FROM bookings WHERE status = 'confirmed' LIMIT 1;

-- Attempting direct insert on confirmed booking (e.g., booking_id = 1 if confirmed)
-- Standard table constraints allow this because status checking spans across tables

-- Query 4.8 and 4.21 from Stage 4 (heavy aggregations / full scans)(1.7)
EXPLAIN SELECT p.name, COUNT(*) FROM bookings b JOIN rooms r ON b.room_id = r.room_id JOIN properties p ON r.property_id = p.property_id GROUP BY p.name;

-- Inspect column listings across core business tables(1.8)
SELECT table_name, column_name 
FROM information_schema.columns 
WHERE table_schema = 'public' 
ORDER BY table_name, ordinal_position;

-- Inspect existing booking_status enum labels(1.9)
SELECT enum_range(NULL::booking_status);


-- Verify range types and index configuration(1.10)
SELECT indexname, indexdef FROM pg_indexes WHERE tablename = 'bookings';