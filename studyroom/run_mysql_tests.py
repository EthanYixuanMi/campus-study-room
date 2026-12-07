"""Run the test suite using short-lived, randomly named MySQL databases."""
import os
import subprocess
import sys

from mysql_tool import load_config, mysql_url

config = load_config()
if config is None:
    print('No saved MySQL settings. Run python mysql_tool.py configure first.', file=sys.stderr)
    raise SystemExit(2)
env = os.environ.copy()
env['TEST_MYSQL_ADMIN_URL'] = mysql_url(config['host'], config['port'], config['username'], config['password'], config['database'])
print('Running MySQL tests in disposable study_test_ databases; the account needs CREATE/DROP DATABASE.', flush=True)
raise SystemExit(subprocess.call([sys.executable, '-m', 'unittest', 'discover', '-s', 'tests', '-v'], env=env))
