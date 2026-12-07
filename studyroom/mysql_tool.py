"""Connect this local classroom application to an existing MySQL database.

Configure in a real terminal so getpass can hide the password. The local
configuration contains the password and is excluded from version control.
"""
import argparse
import getpass
import json
import sys
from pathlib import Path

from sqlalchemy import inspect, text
from sqlalchemy.engine import URL
from sqlalchemy.exc import SQLAlchemyError

from studyroom import create_app
from studyroom.models import Base
from studyroom.services import seed_demo, add_campus_demo_buildings

CONFIG_PATH = Path(__file__).resolve().parent / 'instance' / 'mysql_config.json'


def load_config(path=CONFIG_PATH):
    if not path.exists():
        return None
    data = json.loads(path.read_text(encoding='utf-8'))
    if not isinstance(data, dict) or any(not isinstance(data.get(k), str) or not data[k] for k in ('host', 'username', 'database')) or not isinstance(data.get('password'), str) or type(data.get('port')) is not int or not 1 <= data['port'] <= 65535:
        raise ValueError('Invalid local database configuration')
    return data


def save_config(config, path=CONFIG_PATH):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(config, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def mysql_url(host, port, username, password, database):
    return URL.create('mysql+pymysql', username=username, password=password,
                      host=host, port=port, database=database,
                      query={'charset': 'utf8mb4'}).render_as_string(hide_password=False)


def prepare_database(engine, factory):
    """Create missing tables, then seed only when every project table is empty."""
    Base.metadata.create_all(engine)
    seeded = seed_demo(factory)
    add_campus_demo_buildings(factory)
    return seeded


def main(argv=None):
    parser = argparse.ArgumentParser(description='Connect the booking app to an existing MySQL database.')
    parser.add_argument('action', choices=['check', 'init', 'seed', 'run', 'start', 'configure'],
                        help='check, initialize, seed, run, or initialize and run')
    args = parser.parse_args(argv)
    try:
        config = None if args.action == 'configure' else load_config()
    except (OSError, ValueError):
        print('Local database configuration is invalid or unreadable. Run: python mysql_tool.py configure', file=sys.stderr)
        return 2
    new_config = config is None
    if new_config:
        if args.action == 'start':
            host, port_text, user, database = '127.0.0.1', '3307', 'root', 'campus_study_rooms'
            print('First run: connecting to root@127.0.0.1:3307 / campus_study_rooms.')
        else:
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
        config = {'host': host, 'port': port, 'username': user, 'password': password, 'database': database}
    app = create_app({'DATABASE_URL': mysql_url(config['host'], config['port'], config['username'], config['password'], config['database']), 'AUTO_INIT_DEMO': False})
    engine = app.extensions['study_engine']
    try:
        with engine.connect() as conn:
            version = conn.execute(text('SELECT VERSION()')).scalar_one()
            selected = conn.execute(text('SELECT DATABASE()')).scalar_one()
        print(f'Connected to database {selected}; server version: {version}')
        if new_config:
            save_config(config)
            print('MySQL settings saved locally for future runs.')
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
        if not new_config:
            print('To update saved settings, run: python mysql_tool.py configure', file=sys.stderr)
        return 1
    except OSError:
        print('Could not save local MySQL settings. Check access to the instance folder.', file=sys.stderr)
        return 1
    finally:
        engine.dispose()


if __name__ == '__main__':
    sys.exit(main())
