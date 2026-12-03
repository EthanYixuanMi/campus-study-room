from datetime import datetime, time, timedelta
from sqlalchemy import select, func
from sqlalchemy.orm import selectinload, joinedload
from .models import User, Building, Room, RoomHours, Reservation
from werkzeug.security import generate_password_hash


class BookingError(Exception):
    def __init__(self, code):
        self.code = code
        super().__init__(code)


def parse_slot(day, start, end, now=None):
    try:
        if not all(isinstance(v, str) for v in (day, start, end)):
            raise ValueError
        if len(day) != 10 or len(start) != 5 or len(end) != 5:
            raise ValueError
        start_at = datetime.strptime(day + ' ' + start, '%Y-%m-%d %H:%M')
        end_at = datetime.strptime(day + ' ' + end, '%Y-%m-%d %H:%M')
        if start_at.strftime('%Y-%m-%d %H:%M') != day + ' ' + start or end_at.strftime('%H:%M') != end:
            raise ValueError
    except ValueError:
        raise BookingError('invalid')
    if start_at >= end_at:
        raise BookingError('order')
    if start_at < (now or datetime.now()):
        raise BookingError('past')
    return start_at, end_at


def slot_is_open(room, start_at, end_at):
    if not room.is_available:
        return False
    rule = next((h for h in room.hours if h.weekday == start_at.weekday()), None)
    return bool(rule and not rule.is_closed and start_at.date() == end_at.date()
                and rule.open_time <= start_at.time() and end_at.time() <= rule.close_time)


RESOURCE_CATEGORIES = {'discussion': 'Discussion room', 'meeting': 'Meeting room',
                       'study': 'Study room', 'art': 'Public art classroom'}
RESOURCE_GROUPS = ('slac_rooms', 'slac_study', 'art', 'other')


def resource_category(room):
    features = {item.strip().casefold() for item in room.features.split(',')}
    return next((key for key, tag in RESOURCE_CATEGORIES.items() if tag.casefold() in features), 'other')


def matches_category(room, category):
    kind = resource_category(room)
    if category == 'slac_rooms':
        return room.building.code == 'SLAC' and kind in ('discussion', 'meeting')
    if category == 'slac_study':
        return room.building.code == 'SLAC' and kind == 'study'
    return kind == category


def search_rooms(db, start_at, end_at, building_id=None, capacity=1, available_only=False, feature='', category=''):
    stmt = select(Room).options(joinedload(Room.building), selectinload(Room.hours)).order_by(Room.room_number)
    if building_id:
        stmt = stmt.where(Room.building_id == building_id)
    stmt = stmt.where(Room.capacity >= capacity)
    rooms = db.scalars(stmt).unique().all()
    occupied = set(db.scalars(select(Reservation.room_id).where(
        Reservation.status == 'active', Reservation.start_at < end_at, Reservation.end_at > start_at
    )).all())
    result = []
    for room in rooms:
        if feature and feature.casefold() not in room.features.casefold():
            continue
        if category and not matches_category(room, category):
            continue
        status = 'closed' if not slot_is_open(room, start_at, end_at) else ('booked' if room.id in occupied else 'available')
        if not available_only or status == 'available':
            result.append((room, status))
    return result


def available_slots(room, day, bookings, now=None):
    """Return future one-hour options on half-hour boundaries, subject to room hours."""
    rule = next((h for h in room.hours if h.weekday == day.weekday()), None)
    if not room.is_available or not rule or rule.is_closed:
        return []
    now = now or datetime.now()
    cursor = datetime.combine(day, rule.open_time)
    closing = datetime.combine(day, rule.close_time)
    options = []
    while cursor + timedelta(hours=1) <= closing:
        end = cursor + timedelta(hours=1)
        if cursor >= now and not any(b.start_at < end and b.end_at > cursor for b in bookings):
            options.append((cursor, end))
        cursor += timedelta(minutes=30)
    return options


def _locked_room(db, room_id):
    # SQLite has no SELECT FOR UPDATE: serialize writers before checking overlap.
    # MySQL/InnoDB locks the room row. All reservation and availability writers
    # in this application acquire this same lock before making a change.
    if db.get_bind().dialect.name == 'sqlite':
        db.connection().exec_driver_sql('BEGIN IMMEDIATE')
    return db.scalar(select(Room).where(Room.id == room_id).with_for_update())


def create_reservation(factory, user_id, room_id, start_at, end_at, now=None):
    if start_at >= end_at or start_at.date() != end_at.date():
        raise BookingError('order')
    if start_at < (now or datetime.now()):
        raise BookingError('past')
    with factory() as db:
        try:
            room = _locked_room(db, room_id)
            if room is None or db.get(User, user_id) is None:
                raise BookingError('notfound')
            if not slot_is_open(room, start_at, end_at):
                raise BookingError('closed')
            conflict = db.scalar(select(Reservation.id).where(
                Reservation.room_id == room_id, Reservation.status == 'active',
                Reservation.start_at < end_at, Reservation.end_at > start_at
            ).limit(1))
            if conflict is not None:
                raise BookingError('conflict')
            booking = Reservation(user_id=user_id, room_id=room_id, start_at=start_at,
                                  end_at=end_at, status='active')
            db.add(booking)
            db.commit()
            return booking.id
        except Exception:
            db.rollback()
            raise


def reschedule_reservation(factory, booking_id, user_id, start_at, end_at, now=None):
    now = now or datetime.now()
    if start_at >= end_at or start_at.date() != end_at.date():
        raise BookingError('order')
    if start_at < now:
        raise BookingError('past')
    with factory() as db:
        try:
            original = db.get(Reservation, booking_id)
            if original is None:
                raise BookingError('notfound')
            room_id = original.room_id
            db.rollback()
            room = _locked_room(db, room_id)
            booking = db.get(Reservation, booking_id)
            if room is None or booking is None:
                raise BookingError('notfound')
            if booking.user_id != user_id:
                raise BookingError('forbidden_edit')
            if booking.status != 'active' or booking.start_at <= now:
                raise BookingError('cannot_edit')
            if not slot_is_open(room, start_at, end_at):
                raise BookingError('closed')
            conflict = db.scalar(select(Reservation.id).where(
                Reservation.room_id == room_id, Reservation.id != booking_id,
                Reservation.status == 'active', Reservation.start_at < end_at,
                Reservation.end_at > start_at).limit(1))
            if conflict is not None:
                raise BookingError('conflict')
            booking.start_at, booking.end_at = start_at, end_at
            db.commit()
        except Exception:
            db.rollback()
            raise


def cancel_reservation(factory, booking_id, actor_id, is_staff):
    with factory() as db:
        try:
            # Determine the room, then acquire its lock and reread the reservation.
            initial = db.get(Reservation, booking_id)
            if initial is None:
                raise BookingError('notfound')
            room_id = initial.room_id
            # End the read transaction before acquiring SQLite's write lock.
            db.rollback()
            _locked_room(db, room_id)
            booking = db.get(Reservation, booking_id)
            if booking is None:
                raise BookingError('notfound')
            if not is_staff and booking.user_id != actor_id:
                raise BookingError('forbidden')
            if booking.status != 'active':
                raise BookingError('already_cancelled')
            booking.status = 'cancelled'
            db.commit()
        except Exception:
            db.rollback()
            raise


def lock_for_admin(db, room_id):
    room = _locked_room(db, room_id)
    if room is None:
        raise BookingError('notfound')
    return room


# Campus buildings and SLAC room numbers from published university information.
# Capacity and open hours are demo defaults, not verified university settings.
CAMPUS_BUILDINGS = (
    ('SLAC', '学生学习与活动中心 · SLAC'),
    ('GEH-A', '公共教学楼 A · GEH'), ('GEH-B', '公共教学楼 B · GEH'),
    ('GEH-C', '公共教学楼 C · GEH'), ('GEH-D', '公共教学楼 D · GEH'),
    ('GHKH', '葛和凯楼 · GHKH'), ('CSMT', '理工楼 · CSMT'),
    ('CBPM', '商学院楼 · CBPM'), ('CLB', '综合实验楼 · CLB'),
    ('AC', 'A.C.'), ('DINING2', '二号食堂 · Dining Hall 2'),
)
SLAC_ROOMS = (
    ('303', '3', 'Meeting room'),
    ('401', '4', 'Meeting room'), ('402', '4', 'Discussion room'),
    ('403', '4', 'Discussion room'), ('404', '4', 'Meeting room'),
    ('501', '5', 'Meeting room'), ('502', '5', 'Discussion room'),
    ('503', '5', 'Discussion room'), ('601', '6', 'Meeting room'),
    ('604A', '6', 'Study room'), ('604B', '6', 'Study room'),
    ('604C', '6', 'Study room'), ('605', '6', 'Meeting room'),
)


def add_campus_demo_buildings(factory):
    """Add confirmed campus names without altering existing rooms or bookings."""
    added = 0
    with factory() as db:
        campus = {}
        for code, name in CAMPUS_BUILDINGS:
            building = db.scalar(select(Building).where((Building.code == code) | (Building.name == name)))
            if building is None:
                building = Building(name=name, code=code)
                db.add(building)
                db.flush()
                added += 1
            campus[code] = building
        slac = campus['SLAC']
        for number, floor, kind in SLAC_ROOMS:
            existing = db.scalar(select(Room.id).where(Room.building_id == slac.id, Room.room_number == number))
            if existing is not None:
                continue
            room = Room(building_id=slac.id, room_number=number, floor=floor,
                        capacity=6, features=kind + ',Example capacity and hours', is_available=True)
            db.add(room)
            db.flush()
            db.add_all([RoomHours(room_id=room.id, weekday=i, open_time=time(8, 30),
                                 close_time=time(22), is_closed=False) for i in range(7)])
        art_rooms = [('AC', '109-Piano 1', '1', 'Piano'), ('AC', '110-Piano 2', '1', 'Piano'),
                     ('DINING2', '312-Dance Room', '3', 'Dance room')]
        for code, number, floor, facility in art_rooms:
            building = campus[code]
            if db.scalar(select(Room.id).where(Room.building_id == building.id, Room.room_number == number)) is not None:
                continue
            room = Room(building_id=building.id, room_number=number, floor=floor, capacity=1,
                        features='Public art classroom,' + facility + ',Example capacity and hours', is_available=True)
            db.add(room)
            db.flush()
            db.add_all([RoomHours(room_id=room.id, weekday=i, open_time=time(8, 30),
                                  close_time=time(22), is_closed=False) for i in range(7)])
        db.commit()
    return added


def seed_demo(factory):
    # Seed only an entirely empty project database; never overwrite user data.
    with factory() as db:
        for model in (User, Building, Room, RoomHours, Reservation):
            if db.scalar(select(func.count()).select_from(model)):
                return False
        student = User(name='Alex Chen', email='student@example.edu',
                       password_hash=generate_password_hash('Student123!'), role='student')
        staff = User(name='Morgan Lee', email='staff@example.edu',
                     password_hash=generate_password_hash('Staff123!'), role='staff')
        student2 = User(name='Jamie Park', email='jamie@example.edu',
                        password_hash=generate_password_hash('Student123!'), role='student')
        library = Building(name='Library', code='LB')
        union = Building(name='Student Union', code='SU')
        science = Building(name='Science Center', code='SC')
        db.add_all([student, staff, student2, library, union, science]); db.flush()
        data = [(library,'L101','1',4,'Whiteboard,Power outlets'),
                (library,'L204','2',6,'Display,Whiteboard'),
                (library,'L310','3',8,'Display,Power outlets'),
                (union,'U105','1',4,'Whiteboard,Power outlets'),
                (union,'U208','2',8,'Display,Whiteboard'),
                (science,'S302','3',6,'Display,Power outlets')]
        rooms=[]
        for building, number, floor, capacity, features in data:
            room=Room(building_id=building.id, room_number=number, floor=floor,
                      capacity=capacity, features=features, is_available=True)
            db.add(room); db.flush(); rooms.append(room)
            for weekday in range(7):
                db.add(RoomHours(room_id=room.id, weekday=weekday, open_time=time(8), close_time=time(22), is_closed=False))
        tomorrow=(datetime.now()+timedelta(days=1)).date()
        db.add(Reservation(user_id=student.id, room_id=rooms[1].id,
                           start_at=datetime.combine(tomorrow,time(10)),
                           end_at=datetime.combine(tomorrow,time(11,30)),status='active'))
        db.add_all([
            Reservation(user_id=student2.id, room_id=rooms[2].id, start_at=datetime.combine(tomorrow,time(12)), end_at=datetime.combine(tomorrow,time(13)), status='active'),
            Reservation(user_id=student.id, room_id=rooms[3].id, start_at=datetime.combine(tomorrow,time(14)), end_at=datetime.combine(tomorrow,time(15)), status='cancelled'),
        ])
        db.commit()
        return True
