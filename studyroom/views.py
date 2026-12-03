from datetime import datetime, timedelta
from flask import Blueprint, abort, current_app, flash, g, jsonify, redirect, render_template, request, url_for
from sqlalchemy import select
from sqlalchemy.orm import joinedload, selectinload
from . import login_required, tr
from .models import Building, Room, Reservation
from .services import BookingError, parse_slot, search_rooms, create_reservation, cancel_reservation, available_slots, reschedule_reservation, slot_is_open, RESOURCE_CATEGORIES, RESOURCE_GROUPS, resource_category, matches_category

bp = Blueprint('views', __name__)


@bp.get('/campus-spaces/floor-rooms/<floor>')
def floor_rooms(floor):
    # Only known numeric room floors have booking entries in this system.
    floor_number = {'3F': '3', '4F': '4', '5F': '5', '6F': '6'}.get(floor)
    if floor not in ('B1', '2F', '3F', '4F', '5F', '6F'):
        abort(404)
    if not floor_number:
        return jsonify(rooms=[])
    with current_app.extensions['study_sessions']() as db:
        rows = db.scalars(select(Room).join(Building).where(
            Building.code == 'SLAC', Room.floor.in_((floor_number, floor)), Room.is_available.is_(True)
        ).order_by(Room.room_number)).all()
        return jsonify(rooms=[{'name': room.room_number,
                               'url': url_for('views.room_schedule', room_id=room.id)} for room in rows])


@bp.get('/campus-spaces')
def campus_spaces():
    # A public-space guide, not the live university reservation database.
    spaces = [
        {'name': 'SLAC B101', 'floor': 'B1', 'detail_en': '24-hour study room', 'detail_zh': '24 小时自习室', 'image': 'https://library.wku.edu.cn/sites/library.prod.dpmgr.wku.edu.cn/files/2025-02/28.jpg'},
        {'name': 'SLAC 3F', 'floor': '3F', 'detail_en': 'Library and study space', 'detail_zh': '图书馆与学习空间', 'image': 'https://library.wku.edu.cn/sites/library.prod.dpmgr.wku.edu.cn/files/2025-02/10.jpg'},
        {'name': 'SLAC 4F', 'floor': '4F', 'detail_en': 'Library and study space', 'detail_zh': '图书馆与学习空间', 'image': 'https://library.wku.edu.cn/sites/library.prod.dpmgr.wku.edu.cn/files/2025-02/28.jpg'},
        {'name': 'SLAC 5F', 'floor': '5F', 'detail_en': 'Library and study space', 'detail_zh': '图书馆与学习空间', 'image': 'https://news.wku.edu.cn/sites/news.prod.dpmgr.wku.edu.cn/files/inline-images/%E5%87%A1%E5%B0%94%E8%B5%9B8.jpg'},
        {'name': 'SLAC 6F', 'floor': '6F', 'detail_en': 'Library; study rooms in southwest area', 'detail_zh': '图书馆；西南侧设研习室', 'image': 'https://library.wku.edu.cn/sites/library.prod.dpmgr.wku.edu.cn/files/inline-images/%E7%A0%94%E4%B9%A0%E5%AE%A4_0.jpg'},
        {'name': 'GHKH D202', 'floor': 'D202', 'detail_en': 'Design Library', 'detail_zh': '葛和凯楼设计图书馆', 'image': None},
    ]
    floors = {
        'B1': 'https://library.wku.edu.cn/sites/library.prod.dpmgr.wku.edu.cn/files/2025-09/bf.png',
        '2F': 'https://library.wku.edu.cn/sites/library.prod.dpmgr.wku.edu.cn/files/2026-06/erlou.png',
        '3F': 'https://library.wku.edu.cn/sites/library.prod.dpmgr.wku.edu.cn/files/2026-06/sanlou.png',
        '4F': 'https://library.wku.edu.cn/sites/library.prod.dpmgr.wku.edu.cn/files/2025-09/4f.png',
        '5F': 'https://library.wku.edu.cn/sites/library.prod.dpmgr.wku.edu.cn/files/2026-11/5lou.png',
        '6F': 'https://library.wku.edu.cn/sites/library.prod.dpmgr.wku.edu.cn/files/2025-09/6f.png',
    }
    floor = request.args.get('floor', '3F')
    if floor not in floors:
        abort(404)
    return render_template('campus_spaces.html', spaces=spaces, floors=floors, selected_floor=floor)


@bp.get('/rooms/<int:room_id>/schedule')
def room_schedule(room_id):
    day = request.args.get('day', datetime.now().strftime('%Y-%m-%d'))
    try:
        selected = datetime.strptime(day, '%Y-%m-%d')
        if selected.strftime('%Y-%m-%d') != day:
            raise ValueError
    except ValueError:
        flash(problem('invalid'), 'error')
        return redirect(url_for('views.index'))
    with current_app.extensions['study_sessions']() as db:
        room = db.scalar(select(Room).where(Room.id == room_id).options(joinedload(Room.building), selectinload(Room.hours)))
        if room is None:
            abort(404)
        monday = selected - timedelta(days=selected.weekday())
        week_end = monday + timedelta(days=7)
        week_bookings = db.scalars(select(Reservation).where(
            Reservation.room_id == room_id, Reservation.status == 'active',
            Reservation.start_at < week_end, Reservation.end_at > monday
        ).order_by(Reservation.start_at)).all()
        bookings = [b for b in week_bookings if b.start_at < selected + timedelta(days=1) and b.end_at > selected]
        rule = next((h for h in room.hours if h.weekday == selected.weekday()), None)
        slots = available_slots(room, selected.date(), bookings)
        days = [monday + timedelta(days=i) for i in range(7)]
        now = datetime.now()
        rows = []
        for step in range(48):
            minute = step * 30
            cells = []
            for date in days:
                start = date + timedelta(minutes=minute)
                end = start + timedelta(minutes=30)
                overlaps = [b for b in week_bookings if b.start_at < end and b.end_at > start]
                if overlaps:
                    state = 'booked'
                elif end.date() != start.date() or not slot_is_open(room, start, end):
                    state = 'closed'
                elif start < now:
                    state = 'past'
                else:
                    state = 'free'
                cells.append({'state': state, 'start': start, 'end': end})
            rows.append({'time': f'{minute // 60:02d}:{minute % 60:02d}', 'cells': cells})
        return render_template('schedule.html', room=room, day=day, bookings=bookings, rule=rule, slots=slots,
                               week_days=days, week_rows=rows, previous_week=(monday-timedelta(days=7)).strftime('%Y-%m-%d'),
                               next_week=week_end.strftime('%Y-%m-%d'))


def problem(code):
    messages = {
        'invalid': ('Please enter a valid date and time.', '请输入有效的日期和时间。'),
        'order': ('End time must be later than start time on the same day.', '结束时间须晚于开始时间，且须在同一天。'),
        'past': ('Choose a future start time.', '请选择未来的开始时间。'),
        'closed': ('The room is unavailable or outside its opening hours.', '房间不可用或预约时间超出开放时间。'),
        'conflict': ('This room is already reserved for part of that time.', '该房间在部分时段已有预约。'),
        'notfound': ('The room or reservation does not exist.', '房间或预约不存在。'),
        'forbidden': ('You cannot cancel another user’s reservation.', '不能取消其他用户的预约。'),
        'already_cancelled': ('This reservation has already been cancelled.', '此预约已取消。'),
        'forbidden_edit': ('You cannot edit another user’s reservation.', '不能修改其他用户的预约。'),
        'cannot_edit': ('Only upcoming active reservations can be edited.', '只能修改尚未开始的有效预约。'),
    }
    return tr(*messages.get(code, messages['invalid']))


@bp.get('/')
def index():
    if not request.args:
        with current_app.extensions['study_sessions']() as db:
            all_rooms = db.scalars(select(Room).options(joinedload(Room.building))).unique().all()
            counts = {category: sum(matches_category(room, category) for room in all_rooms) for category in RESOURCE_GROUPS}
            return render_template('categories.html', counts=counts)
    tomorrow = (datetime.now() + timedelta(days=1)).strftime('%Y-%m-%d')
    data = {'day': request.args.get('day', tomorrow), 'start': request.args.get('start', '10:00'),
            'end': request.args.get('end', '11:00'), 'building': request.args.get('building', ''),
            'capacity': request.args.get('capacity', '1'), 'available_only': request.args.get('available_only') == '1',
            'feature': request.args.get('feature', '').strip(), 'category': request.args.get('category', '')}
    rooms = []; error = None
    factory = current_app.extensions['study_sessions']
    with factory() as db:
        buildings = db.scalars(select(Building).order_by(Building.name)).all()
        try:
            start_at, end_at = parse_slot(data['day'], data['start'], data['end'])
            building_id = int(data['building']) if data['building'] else None
            capacity = int(data['capacity'])
            if capacity < 1 or capacity > 100 or (building_id is not None and building_id < 1) or len(data['feature']) > 100 or (data['category'] and data['category'] not in (*RESOURCE_CATEGORIES, *RESOURCE_GROUPS)):
                raise ValueError
            rooms = search_rooms(db, start_at, end_at, building_id, capacity, data['available_only'], data['feature'], data['category'])
        except BookingError as e:
            error = problem(e.code)
        except ValueError:
            error = problem('invalid')
        return render_template('index.html', rooms=rooms, buildings=buildings, filters=data, error=error, resource_category=resource_category)


@bp.route('/rooms/<int:room_id>/book', methods=['GET', 'POST'])
@login_required
def book(room_id):
    day = request.values.get('day', '')
    start = request.values.get('start', '')
    end = request.values.get('end', '')
    factory = current_app.extensions['study_sessions']
    try:
        start_at, end_at = parse_slot(day, start, end)
        if request.method == 'POST':
            create_reservation(factory, g.user['id'], room_id, start_at, end_at)
            flash(tr('Your room is booked.', '预约成功。'), 'success')
            return redirect(url_for('views.my_bookings'))
        with factory() as db:
            room = db.scalar(select(Room).where(Room.id == room_id).options(joinedload(Room.building), selectinload(Room.hours)))
            if not room:
                raise BookingError('notfound')
            matches = search_rooms(db, start_at, end_at, room.building_id, room.capacity)
            status = next((status for row, status in matches if row.id == room_id), 'closed')
            if status != 'available':
                raise BookingError('conflict' if status == 'booked' else 'closed')
            return render_template('book.html', room=room, day=day, start=start, end=end)
    except BookingError as e:
        flash(problem(e.code), 'error')
        return redirect(url_for('views.index', day=day, start=start, end=end))


@bp.get('/bookings')
@login_required
def my_bookings():
    factory = current_app.extensions['study_sessions']
    with factory() as db:
        bookings = db.scalars(select(Reservation).where(Reservation.user_id == g.user['id'])
                              .options(joinedload(Reservation.room).joinedload(Room.building))
                              .order_by(Reservation.start_at.desc(), Reservation.id.desc())).all()
        now = datetime.now()
        ongoing = sum(b.status == 'active' and b.end_at > now for b in bookings)
        return render_template('bookings.html', bookings=bookings, now=now, ongoing=ongoing)


@bp.route('/bookings/<int:booking_id>/edit', methods=['GET', 'POST'])
@login_required
def edit_booking(booking_id):
    factory = current_app.extensions['study_sessions']
    with factory() as db:
        booking = db.scalar(select(Reservation).where(Reservation.id == booking_id)
                            .options(joinedload(Reservation.room).joinedload(Room.building)))
        if booking is None:
            abort(404)
        if booking.user_id != g.user['id']:
            abort(403)
        if booking.status != 'active' or booking.start_at <= datetime.now():
            flash(problem('cannot_edit'), 'error')
            return redirect(url_for('views.my_bookings'))
        if request.method == 'GET':
            return render_template('edit_booking.html', booking=booking)
    try:
        start_at, end_at = parse_slot(request.form.get('day', ''), request.form.get('start', ''), request.form.get('end', ''))
        reschedule_reservation(factory, booking_id, g.user['id'], start_at, end_at)
        flash(tr('Reservation updated.', '预约已更新。'), 'success')
        return redirect(url_for('views.my_bookings'))
    except BookingError as e:
        flash(problem(e.code), 'error')
        return redirect(url_for('views.edit_booking', booking_id=booking_id))


@bp.post('/bookings/<int:booking_id>/cancel')
@login_required
def cancel(booking_id):
    try:
        cancel_reservation(current_app.extensions['study_sessions'], booking_id, g.user['id'], g.user['role'] == 'staff')
        flash(tr('Reservation cancelled.', '预约已取消。'), 'success')
    except BookingError as e:
        flash(problem(e.code), 'error')
    return redirect(url_for('admin.dashboard') if request.form.get('return_to') == 'admin' and g.user['role'] == 'staff' else url_for('views.my_bookings'))
