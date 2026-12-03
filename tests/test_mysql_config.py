import unittest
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
