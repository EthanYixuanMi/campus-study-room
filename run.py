if __name__ == '__main__':
    # Configure once, initialize missing MySQL tables and start the app.
    from mysql_tool import main
    raise SystemExit(main(['start']))
else:
    import os
    from studyroom import create_app
    from mysql_tool import load_config, mysql_url
    config = load_config() if not os.environ.get('DATABASE_URL') else None
    if config:
        url = mysql_url(config['host'], config['port'], config['username'], config['password'], config['database'])
        app = create_app({'DATABASE_URL': url})
    else:
        app = create_app()
