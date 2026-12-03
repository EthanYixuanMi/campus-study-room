import unittest
from sqlalchemy.engine import make_url
from studyroom import create_app
from studyroom.db import create_database
from mysql_tool import mysql_url


class MySQLConfigurationTests(unittest.TestCase):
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
