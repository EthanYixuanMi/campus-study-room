import unittest
from unittest.mock import MagicMock
from sqlalchemy.engine import make_url
from studyroom import create_app
from studyroom.db import create_database
from mysql_tool import mysql_url


class MySQLConfigurationTests(unittest.TestCase):
    def test_campus_floor_switch_and_card_links(self):
        app = create_app({'TESTING': True, 'SECRET_KEY': 'test-only',
                          'DATABASE_URL': 'mysql+pymysql://ignored:ignored@127.0.0.1:3307/ignored'})
        try:
            client = app.test_client()
            for floor in ('B1', '2F', '3F', '4F', '5F', '6F'):
                response = client.get('/campus-spaces?floor=' + floor)
                self.assertEqual(response.status_code, 200)
                self.assertIn(('SLAC · ' + floor).encode(), response.data)
                self.assertIn(('floor=' + floor + '#floor-plan').encode(), response.data)
            self.assertEqual(client.get('/campus-spaces?floor=invalid').status_code, 404)
        finally:
            app.extensions['study_engine'].dispose()

    def test_map_room_links_only_use_configured_available_rooms(self):
        app = create_app({'TESTING': True, 'SECRET_KEY': 'test-only',
                          'DATABASE_URL': 'mysql+pymysql://ignored:ignored@127.0.0.1:3307/ignored'})
        session = MagicMock()
        room = MagicMock(id=42, room_number='604B')
        session.scalars.return_value.all.return_value = [room]
        factory = MagicMock()
        factory.return_value.__enter__.return_value = session
        app.extensions['study_sessions'] = factory
        try:
            client = app.test_client()
            response = client.get('/campus-spaces/floor-rooms/6F')
            self.assertEqual(response.get_json(), {'rooms': [{'name': '604B', 'url': '/rooms/42/schedule'}]})
            for floor in ('B1', '2F'):
                response = client.get('/campus-spaces/floor-rooms/' + floor)
                self.assertEqual(response.status_code, 200)
                statement = session.scalars.call_args.args[0]
                values = list(statement.compile().params.values())
                self.assertTrue(any(floor in v for v in values if isinstance(v, (list, tuple))))
            self.assertEqual(client.get('/campus-spaces/floor-rooms/invalid').status_code, 404)
        finally:
            app.extensions['study_engine'].dispose()

    def test_requires_database_url(self):
        with self.assertRaises(RuntimeError):
            create_app({'DATABASE_URL': None})

    def test_rejects_other_database_dialects(self):
        with self.assertRaises(ValueError):
            create_database('postgresql://localhost/ignored')

    def test_password_is_encoded_in_connection_url(self):
        url = make_url(mysql_url('localhost', 3307, 'root', 'p@ss:/word', 'campus_study_rooms'))
        self.assertEqual(url.password, 'p@ss:/word')
        self.assertEqual(url.drivername, 'mysql+pymysql')


if __name__ == '__main__':
    unittest.main()
