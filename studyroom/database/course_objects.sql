-- Install on the initialized MySQL schema. Requires CREATE VIEW, ROUTINE and TRIGGER privileges.
-- Run in MySQL Workbench as a script. Does not reset existing tables or reservations.
CREATE OR REPLACE VIEW v_reservation_details AS
SELECT x.id, u.name AS student_name, b.name AS building, r.room_number, x.start_at, x.end_at, x.status
FROM reservations x JOIN users u ON u.id=x.user_id JOIN rooms r ON r.id=x.room_id JOIN buildings b ON b.id=r.building_id;
CREATE OR REPLACE VIEW v_room_usage AS
SELECT r.id, b.name AS building, r.room_number, COUNT(x.id) AS active_bookings,
COALESCE(SUM(TIMESTAMPDIFF(MINUTE,x.start_at,x.end_at)),0) AS booked_minutes
FROM rooms r JOIN buildings b ON b.id=r.building_id LEFT JOIN reservations x ON x.room_id=r.id AND x.status='active'
GROUP BY r.id,b.name,r.room_number;

DELIMITER //
CREATE PROCEDURE room_booking_cursor(IN target_room INT, OUT active_count INT)
BEGIN
  DECLARE finished INT DEFAULT 0;
  DECLARE reservation_id INT;
  DECLARE booking_cursor CURSOR FOR SELECT id FROM reservations WHERE room_id=target_room AND status='active';
  DECLARE CONTINUE HANDLER FOR NOT FOUND SET finished=1;
  SET active_count=0;
  OPEN booking_cursor;
  read_loop: LOOP
    FETCH booking_cursor INTO reservation_id;
    IF finished=1 THEN LEAVE read_loop; END IF;
    SET active_count=active_count+1;
  END LOOP;
  CLOSE booking_cursor;
END//
CREATE TRIGGER reservation_valid_date_before_insert BEFORE INSERT ON reservations FOR EACH ROW
BEGIN
  IF DATE(NEW.start_at) <> DATE(NEW.end_at) OR NEW.start_at >= NEW.end_at THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Reservation must start and end on the same day, in order';
  END IF;
END//
DELIMITER ;
-- Examples: SELECT * FROM v_reservation_details; SELECT * FROM v_room_usage;
-- CALL room_booking_cursor(1, @total); SELECT @total;
