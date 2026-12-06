import os
import tempfile
import unittest
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from pathlib import Path
from threading import Barrier
from urllib.parse import urlencode
from sqlalchemy import select, create_engine, text
from sqlalchemy.engine import make_url
from werkzeug.security import check_password_hash
from studyroom import create_app
from studyroom.models import Base, User, Room, Reservation
from studyroom.services import BookingError, create_reservation, seed_demo


class StudyRoomTests(unittest.TestCase):
    def setUp(self):
        admin_url = os.environ.get('TEST_MYSQL_ADMIN_URL')
        if not admin_url:
            self.skipTest('Set TEST_MYSQL_ADMIN_URL to a MySQL account allowed to create disposable test databases.')
        parsed = make_url(admin_url)
        if parsed.drivername != 'mysql+pymysql':
            raise ValueError('TEST_MYSQL_ADMIN_URL must use mysql+pymysql')
        self.temp = tempfile.TemporaryDirectory()
        self.test_db_name = 'study_test_' + uuid.uuid4().hex
        self.admin_engine = create_engine(parsed.set(database=None), isolation_level='AUTOCOMMIT')
        with self.admin_engine.connect() as conn:
            conn.execute(text(f'CREATE DATABASE `{self.test_db_name}` CHARACTER SET utf8mb4'))
        self.addCleanup(self.cleanup_database)
        self.app = create_app({'TESTING': True, 'SECRET_KEY': 'test-only', 'DATABASE_URL': parsed.set(database=self.test_db_name).render_as_string(hide_password=False)})
        Base.metadata.create_all(self.app.extensions['study_engine'])
        self.assertTrue(seed_demo(self.app.extensions['study_sessions']))
        self.client = self.app.test_client()
        self.day = (datetime.now() + timedelta(days=3)).strftime('%Y-%m-%d')

    def tearDown(self):
        self.app.extensions['study_engine'].dispose()
        self.temp.cleanup()

    def cleanup_database(self):
        # The identifier is generated locally and was created by this test.
        with self.admin_engine.connect() as conn:
            conn.execute(text(f'DROP DATABASE IF EXISTS `{self.test_db_name}`'))
        self.admin_engine.dispose()

    def csrf(self, client=None):
        client = client or self.client
        with client.session_transaction() as s:
            return s['_csrf_token']

    def visit(self, client=None):
        client = client or self.client
        return client.get('/')

    def login(self, email='student@example.edu', password='Student123!', client=None):
        client = client or self.client
        client.get('/auth/login')
        return client.post('/auth/login', data={'csrf_token': self.csrf(client), 'email': email, 'password': password}, follow_redirects=True)

    def test_home_search_and_validation(self):
        result=self.visit()
        self.assertEqual(result.status_code,200)
        self.assertIn(b'Choose a resource', result.data)
        q=urlencode({'day':self.day,'start':'10:00','end':'11:00','capacity':'8'})
        result=self.client.get('/?'+q)
        self.assertIn(b'L310',result.data)
        self.assertNotIn(b'L101',result.data)
        bad=self.client.get('/?'+urlencode({'day':self.day,'start':'11:00','end':'10:00'}))
        self.assertIn(b'End time must be later',bad.data)

    def test_registration_password_hash_and_duplicate_email(self):
        self.client.get('/auth/register')
        data={'csrf_token':self.csrf(),'name':'Test Student','email':'test@example.edu','password':'Example123!','confirm_password':'Example123!'}
        self.assertEqual(self.client.post('/auth/register',data=data).status_code,302)
        with self.app.extensions['study_sessions']() as db:
            user=db.scalar(select(User).where(User.email=='test@example.edu'))
            self.assertNotEqual(user.password_hash,'Example123!')
            self.assertTrue(check_password_hash(user.password_hash,'Example123!'))
            self.assertEqual(user.role,'student')
        other=self.app.test_client();other.get('/auth/register');data['csrf_token']=self.csrf(other)
        self.assertIn(b'already registered',other.post('/auth/register',data=data).data)

    def test_csrf_and_staff_access(self):
        self.visit()
        self.assertEqual(self.client.post('/auth/login',data={'email':'student@example.edu','password':'Student123!'}).status_code,400)
        self.login()
        self.assertEqual(self.client.get('/admin/').status_code,403)
        self.assertEqual(self.client.post('/admin/buildings/new',data={'csrf_token':self.csrf(),'name':'X','code':'X'}).status_code,403)
        other=self.app.test_client();self.login('staff@example.edu','Staff123!',other)
        self.assertEqual(other.get('/admin/').status_code,200)

    def test_login_roles_and_failed_password(self):
        self.client.get('/auth/login')
        response = self.client.post('/auth/login', data={'csrf_token': self.csrf(), 'email': 'staff@example.edu', 'password': 'wrong'}, follow_redirects=True)
        self.assertIn(b'Incorrect email or password', response.data)
        self.assertEqual(self.client.get('/admin/').status_code, 302)
        response = self.login('staff@example.edu', 'Staff123!')
        self.assertEqual(response.request.path, '/admin/')
        self.assertIn(b'Administrator', response.data)
        student = self.app.test_client()
        response = self.login(client=student)
        self.assertEqual(response.request.path, '/')
        self.assertIn(b'Student', response.data)
        self.assertEqual(student.get('/admin/').status_code, 403)

    def test_staff_table_views_and_private_passwords(self):
        self.login('staff@example.edu', 'Staff123!')
        for table in ('users', 'buildings', 'rooms', 'room_hours', 'reservations'):
            self.assertEqual(self.client.get('/admin/records/' + table).status_code, 200)
            self.assertEqual(self.client.get('/admin/records/' + table + '/1').status_code, 200)
        response = self.client.get('/admin/records/users')
        self.assertNotIn(b'password_hash', response.data)
        self.assertNotIn(b'scrypt:', response.data)
        self.assertEqual(self.client.get('/admin/records/unknown').status_code, 404)
        student = self.app.test_client()
        self.login(client=student)
        self.assertEqual(student.get('/admin/records/users').status_code, 403)

    def test_daily_schedule_shows_times_without_user_identity(self):
        self.login()
        with self.app.extensions['study_sessions']() as db:
            room_id = db.scalar(select(Room.id).where(Room.room_number == 'L101'))
        self.client.post(f'/rooms/{room_id}/book', data={'csrf_token': self.csrf(), 'day': self.day, 'start': '10:00', 'end': '11:00'})
        response = self.client.get(f'/rooms/{room_id}/schedule?day={self.day}')
        self.assertEqual(response.status_code, 200)
        self.assertIn(b'10:00', response.data)
        self.assertIn(b'11:00', response.data)
        self.assertNotIn(b'student@example.edu', response.data)
        self.assertEqual(self.client.get('/rooms/999999/schedule').status_code, 404)

    def test_week_schedule_marks_overlaps_and_adjacent_slots(self):
        self.login()
        factory = self.app.extensions['study_sessions']
        with factory() as db:
            room_id = db.scalar(select(Room.id).where(Room.room_number == 'L101'))
            user_id = db.scalar(select(User.id).where(User.email == 'student@example.edu'))
        day = datetime.strptime(self.day, '%Y-%m-%d')
        create_reservation(factory, user_id, room_id, day.replace(hour=10, minute=15), day.replace(hour=10, minute=45))
        response = self.client.get(f'/rooms/{room_id}/schedule?day={self.day}')
        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        self.assertIn('Weekly schedule', html)
        self.assertIn('week-cell booked', html)
        self.assertIn('start=11:00&amp;end=11:30', html)
        self.assertNotIn(b'student@example.edu', response.data)

    def test_quick_slots_exclude_conflicts_and_allow_adjacent_times(self):
        self.login()
        with self.app.extensions['study_sessions']() as db:
            room_id = db.scalar(select(Room.id).where(Room.room_number == 'L101'))
        self.client.post(f'/rooms/{room_id}/book', data={'csrf_token': self.csrf(), 'day': self.day, 'start': '10:00', 'end': '11:00'})
        html = self.client.get(f'/rooms/{room_id}/schedule?day={self.day}').get_data(as_text=True)
        self.assertIn('start=11:00&amp;end=12:00', html)
        self.assertNotIn('start=10:30&amp;end=11:30', html)

    def test_edit_reservation_conflict_preserves_original_and_checks_ownership(self):
        self.login()
        factory = self.app.extensions['study_sessions']
        with factory() as db:
            room_id = db.scalar(select(Room.id).where(Room.room_number == 'L101'))
            user_id = db.scalar(select(User.id).where(User.email == 'student@example.edu'))
        day = datetime.strptime(self.day, '%Y-%m-%d')
        first = create_reservation(factory, user_id, room_id, day.replace(hour=10), day.replace(hour=11))
        create_reservation(factory, user_id, room_id, day.replace(hour=12), day.replace(hour=13))
        payload = {'csrf_token': self.csrf(), 'day': self.day, 'start': '12:30', 'end': '13:30'}
        self.assertIn(b'already reserved', self.client.post(f'/bookings/{first}/edit', data=payload, follow_redirects=True).data)
        with factory() as db:
            self.assertEqual(db.get(Reservation, first).start_at, day.replace(hour=10))
        payload.update(start='11:00', end='12:00')
        self.assertEqual(self.client.post(f'/bookings/{first}/edit', data=payload).status_code, 302)
        with factory() as db:
            self.assertEqual(db.get(Reservation, first).start_at, day.replace(hour=11))
        other = self.app.test_client()
        self.login('staff@example.edu', 'Staff123!', other)
        self.assertEqual(other.get(f'/bookings/{first}/edit').status_code, 403)

    def test_equipment_search(self):
        response = self.client.get('/?' + urlencode({'day': self.day, 'start': '10:00', 'end': '11:00', 'feature': 'whiteboard'}))
        self.assertIn(b'L101', response.data)
        self.assertNotIn(b'L310', response.data)

    def test_password_change_requires_current_password(self):
        self.login()
        payload = {'csrf_token': self.csrf(), 'current_password': 'wrong', 'new_password': 'NewPassword123!', 'confirm_password': 'NewPassword123!'}
        response = self.client.post('/auth/password', data=payload)
        self.assertIn(b'Current password is incorrect', response.data)
        payload['current_password'] = 'Student123!'
        self.assertEqual(self.client.post('/auth/password', data=payload).status_code, 302)
        fresh = self.app.test_client()
        self.assertIn(b'Incorrect email or password', self.login(password='Student123!', client=fresh).data)
        self.assertEqual(self.login(password='NewPassword123!', client=fresh).request.path, '/')

    def test_staff_can_edit_building_student_cannot(self):
        self.login()
        self.assertEqual(self.client.get('/admin/buildings/1/edit').status_code, 403)
        staff = self.app.test_client()
        self.login('staff@example.edu', 'Staff123!', staff)
        payload = {'csrf_token': self.csrf(staff), 'name': 'Main Library', 'code': 'LIB'}
        response = staff.post('/admin/buildings/1/edit', data=payload)
        self.assertIn(b'This building has reservations', response.data)
        payload['confirm_identity_change'] = '1'
        response = staff.post('/admin/buildings/1/edit', data=payload)
        self.assertEqual(response.status_code, 302)
        with self.app.extensions['study_sessions']() as db:
            from studyroom.models import Building
            self.assertEqual(db.get(Building, 1).name, 'Main Library')

    def test_book_overlap_cancel_and_ownership(self):
        self.visit();self.login()
        with self.app.extensions['study_sessions']() as db:
            r=db.scalar(select(Room).where(Room.room_number=='L101'));room_id=r.id
            other=db.scalar(select(User).where(User.email=='staff@example.edu'));staff_id=other.id
        payload={'csrf_token':self.csrf(),'day':self.day,'start':'10:00','end':'11:00'}
        self.assertEqual(self.client.post(f'/rooms/{room_id}/book',data=payload).status_code,302)
        with self.app.extensions['study_sessions']() as db:
            booking=db.scalar(select(Reservation).where(Reservation.room_id==room_id,Reservation.start_at>=datetime.fromisoformat(self.day)));booking_id=booking.id
        overlap={'csrf_token':self.csrf(),'day':self.day,'start':'10:30','end':'11:30'}
        r=self.client.post(f'/rooms/{room_id}/book',data=overlap,follow_redirects=True)
        self.assertIn(b'already reserved',r.data)
        edge={'csrf_token':self.csrf(),'day':self.day,'start':'11:00','end':'12:00'}
        self.assertEqual(self.client.post(f'/rooms/{room_id}/book',data=edge).status_code,302)
        foreign=self.app.test_client();foreign.get('/auth/register');foreign.post('/auth/register',data={'csrf_token':self.csrf(foreign),'name':'Another User','email':'another@example.edu','password':'Another123!','confirm_password':'Another123!'},follow_redirects=True)
        self.assertIn(b'cannot cancel another',foreign.post(f'/bookings/{booking_id}/cancel',data={'csrf_token':self.csrf(foreign)},follow_redirects=True).data)
        with self.app.extensions['study_sessions']() as db:self.assertEqual(db.get(Reservation,booking_id).status,'active')
        self.client.post(f'/bookings/{booking_id}/cancel',data={'csrf_token':self.csrf()})
        with self.app.extensions['study_sessions']() as db:self.assertEqual(db.get(Reservation,booking_id).status,'cancelled')
        self.assertEqual(self.client.post(f'/rooms/{room_id}/book',data=payload).status_code,302)

    def test_database_unique_active_reservation_and_cancelled_history(self):
        from sqlalchemy.exc import IntegrityError
        factory = self.app.extensions['study_sessions']
        start = datetime.fromisoformat(self.day).replace(hour=10)
        end = start + timedelta(hours=1)
        with factory() as db:
            room_id = db.scalar(select(Room.id).where(Room.room_number == 'L101'))
            user_id = db.scalar(select(User.id).where(User.email == 'student@example.edu'))
            def booking(status):
                return Reservation(room_id=room_id, user_id=user_id,
                                   start_at=start, end_at=end, status=status)
            first = booking('active')
            db.add(first)
            db.commit()
            self.assertEqual(first.active_start_at, start)
            db.add(booking('active'))
            with self.assertRaises(IntegrityError) as caught:
                db.commit()
            self.assertEqual(caught.exception.orig.args[0], 1062)
            db.rollback()
            first.status = 'cancelled'
            db.commit()
            self.assertIsNone(first.active_start_at)
            db.add_all([booking('cancelled'), booking('active')])
            db.commit()
            rows = db.scalars(select(Reservation).where(
                Reservation.room_id == room_id, Reservation.start_at == start)).all()
            self.assertEqual(sorted(row.status for row in rows),
                             ['active', 'cancelled', 'cancelled'])

    def test_staff_room_and_hours_management(self):
        self.login('staff@example.edu','Staff123!')
        response=self.client.post('/admin/buildings/new',data={'csrf_token':self.csrf(),'name':'Arts Hall','code':'AH'})
        self.assertEqual(response.status_code,302)
        with self.app.extensions['study_sessions']() as db:
            from studyroom.models import Building
            b=db.scalar(select(Building).where(Building.code=='AH')); bid=b.id
        response=self.client.post('/admin/rooms/new',data={'csrf_token':self.csrf(),'room_number':'A101','floor':'1','building_id':str(bid),'capacity':'6','features':'Whiteboard','is_available':'1'})
        self.assertEqual(response.status_code,302)
        with self.app.extensions['study_sessions']() as db:room=db.scalar(select(Room).where(Room.room_number=='A101'));rid=room.id
        weekday=datetime.strptime(self.day,'%Y-%m-%d').weekday()
        self.client.post(f'/admin/rooms/{rid}/hours',data={'csrf_token':self.csrf(),'weekday':str(weekday),'open':'08:00','close':'22:00','is_closed':'1'})
        response=self.client.post(f'/rooms/{rid}/book',data={'csrf_token':self.csrf(),'day':self.day,'start':'12:00','end':'13:00'},follow_redirects=True)
        self.assertIn(b'outside its opening hours',response.data)

    def test_staff_cli_and_safe_redirect(self):
        result = self.app.test_cli_runner().invoke(args=['create-staff', '--name', 'New Staff', '--email', 'newstaff@example.edu'], input='Secure123!\nSecure123!\n')
        self.assertEqual(result.exit_code, 0, result.output)
        with self.app.extensions['study_sessions']() as db:
            created = db.scalar(select(User).where(User.email == 'newstaff@example.edu'))
            self.assertEqual(created.role, 'staff')
            self.assertTrue(check_password_hash(created.password_hash, 'Secure123!'))
        from studyroom import safe_next
        self.assertIsNone(safe_next('//evil.example/path'))
        self.assertIsNone(safe_next('/\\evil.example'))
        self.assertEqual(safe_next('/bookings'), '/bookings')

    def test_mysql_schema_and_lock_statement_compile(self):
        from sqlalchemy.dialects import mysql
        from sqlalchemy.schema import CreateTable
        dialect = mysql.dialect()
        for table in Base.metadata.sorted_tables:
            ddl = str(CreateTable(table).compile(dialect=dialect))
            self.assertIn('ENGINE=InnoDB', ddl)
        statement = str(select(Room).where(Room.id == 1).with_for_update().compile(dialect=dialect))
        self.assertIn('FOR UPDATE', statement)

    def test_mysql_connection_url_preserves_special_password_characters(self):
        from sqlalchemy.engine import make_url
        from mysql_tool import mysql_url
        url = make_url(mysql_url('localhost', 3307, 'student', 'p@ss:/word', 'campus_study_rooms'))
        self.assertEqual(url.password, 'p@ss:/word')
        self.assertEqual(url.port, 3307)
        self.assertEqual(url.drivername, 'mysql+pymysql')

    def test_mysql_local_config_roundtrip_and_validation(self):
        from mysql_tool import load_config, save_config
        path = Path(self.temp.name) / 'instance' / 'mysql_config.json'
        config = {'host': '127.0.0.1', 'port': 3307, 'username': 'root', 'password': 'p@ss:/word', 'database': 'campus_study_rooms'}
        self.assertIsNone(load_config(path))
        save_config(config, path)
        self.assertEqual(load_config(path), config)
        path.write_text('{broken', encoding='utf-8')
        with self.assertRaises(ValueError):
            load_config(path)

    def test_saved_mysql_settings_skip_prompts(self):
        from unittest.mock import MagicMock, patch
        import mysql_tool
        config = {'host': 'localhost', 'port': 3307, 'username': 'root', 'password': 'secret', 'database': 'rooms'}
        fake_app = MagicMock()
        engine = MagicMock()
        fake_app.extensions = {'study_engine': engine, 'study_sessions': object()}
        conn = engine.connect.return_value.__enter__.return_value
        conn.execute.return_value.scalar_one.side_effect = ['8.0', 'rooms']
        with patch.object(mysql_tool, 'load_config', return_value=config), patch.object(mysql_tool, 'create_app', return_value=fake_app), patch.object(mysql_tool, 'prepare_database', return_value=False), patch('builtins.input', side_effect=AssertionError('unexpected input')), patch.object(mysql_tool.getpass, 'getpass', side_effect=AssertionError('unexpected password prompt')):
            self.assertEqual(mysql_tool.main(['start']), 0)
            fake_app.run.assert_called_once()

    def test_integrated_setup_preserves_existing_data(self):
        from mysql_tool import prepare_database
        from sqlalchemy import func
        engine = self.app.extensions['study_engine']
        factory = self.app.extensions['study_sessions']
        with factory() as db:
            original = db.scalar(select(func.count()).select_from(Reservation))
        self.assertFalse(prepare_database(engine, factory))
        with factory() as db:
            self.assertEqual(db.scalar(select(func.count()).select_from(Reservation)), original)

    def test_campus_room_import_is_idempotent_and_preserves_edits(self):
        from studyroom.services import add_campus_demo_buildings
        from studyroom.models import Building
        factory = self.app.extensions['study_sessions']
        self.assertGreater(add_campus_demo_buildings(factory), 0)
        with factory() as db:
            slac = db.scalar(select(Building).where(Building.code == 'SLAC'))
            room = db.scalar(select(Room).where(Room.building_id == slac.id, Room.room_number == '604A'))
            self.assertEqual(room.floor, '6')
            room.capacity = 8
            db.commit()
            room_id = room.id
        self.assertEqual(add_campus_demo_buildings(factory), 0)
        with factory() as db:
            self.assertEqual(db.get(Room, room_id).capacity, 8)
            self.assertIsNotNone(db.scalar(select(Building.id).where(Building.code == 'GEH-A')))

    def test_category_filter_and_art_resource_import(self):
        from studyroom.services import add_campus_demo_buildings
        add_campus_demo_buildings(self.app.extensions['study_sessions'])
        query = urlencode({'day': self.day, 'start': '10:00', 'end': '11:00', 'category': 'art'})
        html = self.client.get('/?' + query).get_data(as_text=True)
        self.assertIn('109-Piano 1', html)
        self.assertIn('110-Piano 2', html)
        self.assertIn('312-Dance Room', html)
        self.assertNotIn('604A', html)
        query = urlencode({'day': self.day, 'start': '10:00', 'end': '11:00', 'category': 'discussion'})
        html = self.client.get('/?' + query).get_data(as_text=True)
        self.assertIn('402', html)
        self.assertNotIn('109-Piano 1', html)

    def test_category_landing_and_group_navigation(self):
        from studyroom.services import add_campus_demo_buildings
        add_campus_demo_buildings(self.app.extensions['study_sessions'])
        home = self.client.get('/').get_data(as_text=True)
        self.assertIn('category=slac_rooms', home)
        self.assertIn('category=slac_study', home)
        rooms = self.client.get('/?category=slac_rooms').get_data(as_text=True)
        self.assertIn('402', rooms)
        self.assertNotIn('604A', rooms)
        studies = self.client.get('/?category=slac_study').get_data(as_text=True)
        self.assertIn('604A', studies)
        self.assertNotIn('109-Piano 1', studies)

    def test_other_building_rooms_appear_in_campus_category(self):
        from studyroom.models import Building
        factory = self.app.extensions['study_sessions']
        with factory() as db:
            b = Building(name='Test Academic Building', code='TST')
            db.add(b); db.flush()
            db.add(Room(building_id=b.id, room_number='T-101', floor='1', capacity=5,
                        features='Discussion room', is_available=True))
            db.commit()
        home = self.client.get('/').get_data(as_text=True)
        self.assertIn('category=campus_rooms', home)
        html = self.client.get('/?' + urlencode({'day': self.day, 'start': '10:00', 'end': '11:00', 'category': 'campus_rooms'})).get_data(as_text=True)
        self.assertIn('T-101', html)

    def test_floor_map_finds_basement_and_second_floor_rooms(self):
        from studyroom.models import Building
        from studyroom.services import add_campus_demo_buildings
        factory = self.app.extensions['study_sessions']
        add_campus_demo_buildings(factory)
        with factory() as db:
            slac = db.scalar(select(Building).where(Building.code == 'SLAC'))
            db.add_all([Room(building_id=slac.id, room_number='B-TEST', floor='B1', capacity=4,
                             features='Study room', is_available=True),
                        Room(building_id=slac.id, room_number='2-TEST', floor='2', capacity=4,
                             features='Study room', is_available=True),
                        Room(building_id=slac.id, room_number='B-CLOSED', floor='B1', capacity=4,
                             features='Study room', is_available=False)])
            db.commit()
        basement = self.client.get('/campus-spaces/floor-rooms/B1').get_json()['rooms']
        second = self.client.get('/campus-spaces/floor-rooms/2F').get_json()['rooms']
        self.assertEqual([room['name'] for room in basement], ['B-TEST'])
        self.assertEqual([room['name'] for room in second], ['2-TEST'])

    def test_room_identity_change_requires_confirmation_for_existing_booking(self):
        self.login('staff@example.edu', 'Staff123!')
        factory = self.app.extensions['study_sessions']
        with factory() as db:
            booking = db.scalar(select(Reservation))
            room = db.get(Room, booking.room_id)
            room_id, original, building_id = room.id, room.room_number, room.building_id
            payload = {'csrf_token': self.csrf(), 'building_id': str(building_id), 'room_number': 'RENAMED',
                       'floor': room.floor, 'capacity': str(room.capacity), 'features': room.features, 'is_available': '1'}
        response = self.client.post(f'/admin/rooms/{room_id}/edit', data=payload)
        self.assertIn(b'This room has reservations', response.data)
        with factory() as db:
            self.assertEqual(db.get(Room, room_id).room_number, original)
        payload['confirm_identity_change'] = '1'
        self.assertEqual(self.client.post(f'/admin/rooms/{room_id}/edit', data=payload).status_code, 302)
        with factory() as db:
            self.assertEqual(db.get(Room, room_id).room_number, 'RENAMED')

    def test_integrated_setup_seeds_an_empty_database(self):
        from mysql_tool import prepare_database
        from sqlalchemy import func
        engine = self.app.extensions['study_engine']
        factory = self.app.extensions['study_sessions']
        # Only the unique database created by setUp is reset here.
        Base.metadata.drop_all(engine)
        self.assertTrue(prepare_database(engine, factory))
        self.assertFalse(prepare_database(engine, factory))
        with factory() as db:
            self.assertGreaterEqual(db.scalar(select(func.count()).select_from(User)), 3)
            self.assertGreaterEqual(db.scalar(select(func.count()).select_from(Reservation)), 3)

    def test_concurrent_bookings_do_not_overlap_in_mysql(self):
        factory=self.app.extensions['study_sessions']
        with factory() as db:
            room_id=db.scalar(select(Room.id).where(Room.room_number=='L101'))
            user_id=db.scalar(select(User.id).where(User.email=='student@example.edu'))
        start=datetime.strptime(self.day+' 14:00','%Y-%m-%d %H:%M');end=start+timedelta(hours=1); barrier=Barrier(2)
        def attempt():
            barrier.wait()
            try:create_reservation(factory,user_id,room_id,start,end);return 'booked'
            except BookingError as e:return e.code
        with ThreadPoolExecutor(max_workers=2) as pool:
            outcomes=list(pool.map(lambda _:attempt(),range(2)))
        self.assertCountEqual(outcomes,['booked','conflict'])


if __name__=='__main__':
    unittest.main(verbosity=2)
