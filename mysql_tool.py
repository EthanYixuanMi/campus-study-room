"""Connect this local classroom application to an existing MySQL database.

Run in a real terminal so getpass can hide the password. The password is kept
in memory only and is never written to this project or printed by this script.
"""
import argparse
import getpass
import sys

from sqlalchemy import inspect, text
from sqlalchemy.engine import URL
from sqlalchemy.exc import SQLAlchemyError

from studyroom import create_app
from studyroom.models import Base
from studyroom.services import seed_demo


def mysql_url(host, port, username, password, database):
    return URL.create('mysql+pymysql', username=username, password=password,
                      host=host, port=port, database=database,
                      query={'charset': 'utf8mb4'}).render_as_string(hide_password=False)


def prepare_database(engine, factory):
    """Create missing tables, then seed only when every project table is empty."""
    Base.metadata.create_all(engine)
    return seed_demo(factory)


def main(argv=None):
    parser = argparse.ArgumentParser(description='Connect the booking app to an existing MySQL database.')
    parser.add_argument('action', choices=['check', 'init', 'seed', 'run', 'start'],
                        help='check, initialize, seed, run, or initialize and run')
    args = parser.parse_args(argv)
    host = input('MySQL host [127.0.0.1]: ').strip() or '127.0.0.1'
    port_text = input('MySQL port [3307]: ').strip() or '3307'
    user = input('MySQL username [root]: ').strip() or 'root'
    database = input('Existing database name [campus_study_rooms]: ').strip() or 'campus_study_rooms'
    try:
        port = int(port_text)
        if not 1 <= port <= 65535:
            raise ValueError
    except ValueError:
        print('Invalid port: enter a number between 1 and 65535.', file=sys.stderr)
        return 2
    password = getpass.getpass('MySQL password (hidden): ')
    app = create_app({'DATABASE_URL': mysql_url(host, port, user, password, database), 'AUTO_INIT_DEMO': False})
    engine = app.extensions['study_engine']
    try:
        with engine.connect() as conn:
            version = conn.execute(text('SELECT VERSION()')).scalar_one()
            selected = conn.execute(text('SELECT DATABASE()')).scalar_one()
        print(f'Connected to database {selected}; server version: {version}')
        if args.action == 'init':
            Base.metadata.create_all(engine)
            print('Missing tables created. Existing tables were not migrated or reset.')
        elif args.action == 'seed':
            if seed_demo(app.extensions['study_sessions']):
                print('Demo data inserted. See README for demo accounts.')
            else:
                print('Database is not empty; no demo data was inserted.')
        elif args.action == 'check':
            existing = set(inspect(engine).get_table_names())
            for name in sorted(Base.metadata.tables):
                print(f'{name}: {"present" if name in existing else "missing"}')
            print('Presence does not verify schema compatibility; compare an existing schema separately.')
        elif args.action in ('run', 'start'):
            if args.action == 'start':
                seeded = prepare_database(engine, app.extensions['study_sessions'])
                print('Tables ready. ' + ('Demo data inserted.' if seeded else 'Existing data preserved; no demo data inserted.'))
            print('Opening http://127.0.0.1:5000/ (local development server).')
            app.run(host='127.0.0.1', port=5000, debug=False, use_reloader=False)
        return 0
    except SQLAlchemyError as exc:
        # Driver errors may contain connection parameters, so do not print the exception.
        print(f'MySQL operation failed ({type(exc).__name__}). Check server, credentials, database name and privileges.', file=sys.stderr)
        return 1
    finally:
        engine.dispose()


if __name__ == '__main__':
    sys.exit(main())
