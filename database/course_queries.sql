-- CPS3740 examples, MySQL 8.0.31+. Run after init-db and seed-demo.
-- Each statement is deliberately independent so it can be captured separately.
-- 1. IN / BETWEEN / LIKE
SELECT id, name, email, role FROM users WHERE role IN ('student', 'staff');
SELECT room_number, capacity FROM rooms WHERE capacity BETWEEN 4 AND 8;
SELECT room_number, features FROM rooms WHERE features LIKE '%Whiteboard%';

-- 2. SET operators: MINUS is called EXCEPT in MySQL.
SELECT id AS user_id FROM users WHERE role = 'student'
UNION SELECT user_id FROM reservations;
SELECT id AS user_id FROM users WHERE role = 'student'
INTERSECT SELECT user_id FROM reservations WHERE status = 'active';
SELECT id AS user_id FROM users WHERE role = 'student'
EXCEPT SELECT user_id FROM reservations WHERE status = 'active';

-- 3. Three join queries: one inner join and two outer joins, as corrected.
-- 3a. Inner join: rooms and their buildings.
SELECT b.name, r.room_number FROM buildings b JOIN rooms r ON r.building_id=b.id;
-- 3b. Left outer join: buildings, including buildings without rooms.
SELECT b.name, r.room_number FROM buildings b LEFT JOIN rooms r ON r.building_id=b.id;
-- 3c. Left outer join: users, including users without reservations.
SELECT u.name, x.id AS reservation_id FROM users u LEFT JOIN reservations x ON x.user_id=u.id;

-- Additional outer join examples (optional).
SELECT r.room_number, h.weekday FROM rooms r LEFT JOIN room_hours h ON h.room_id=r.id;
SELECT r.room_number, x.id AS reservation_id FROM rooms r LEFT JOIN reservations x ON x.room_id=r.id;
SELECT b.name, r.room_number FROM rooms r RIGHT JOIN buildings b ON b.id=r.building_id;

-- 4. Nested queries.
SELECT name FROM users WHERE id IN (SELECT user_id FROM reservations WHERE status='active');
SELECT room_number, capacity FROM rooms WHERE capacity > (SELECT AVG(capacity) FROM rooms);
SELECT b.name FROM buildings b WHERE EXISTS (SELECT 1 FROM rooms r WHERE r.building_id=b.id AND r.capacity >= 6);

-- 5. GROUP BY / HAVING.
SELECT b.name, COUNT(r.id) AS room_count FROM buildings b JOIN rooms r ON r.building_id=b.id GROUP BY b.id,b.name HAVING COUNT(r.id) >= 1;
SELECT u.name, COUNT(x.id) AS booking_count FROM users u JOIN reservations x ON x.user_id=u.id GROUP BY u.id,u.name HAVING COUNT(x.id) >= 1;
