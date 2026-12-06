-- Q2: Run once on an existing project database before starting the updated application.
-- Back up the database and stop application writers first.
USE campus_study_rooms;

-- Must return zero rows; if not, resolve duplicates manually before continuing.
SELECT room_id, start_at, COUNT(*) AS total
FROM reservations
WHERE status = 'active'
GROUP BY room_id, start_at
HAVING COUNT(*) > 1;

-- Run only if the precheck is empty and the column/constraint do not already exist.
-- MySQL rejects this ALTER if duplicate active room/start pairs exist.
ALTER TABLE reservations
    ADD COLUMN active_start_at DATETIME GENERATED ALWAYS AS
        (CASE WHEN status = 'active' THEN start_at ELSE NULL END) STORED,
    ADD CONSTRAINT uq_active_reservation UNIQUE (room_id, active_start_at);

SHOW CREATE TABLE reservations;
