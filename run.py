if __name__ == '__main__':
    # Prompt once in a terminal, initialize missing MySQL tables and start the app.
    from mysql_tool import main
    raise SystemExit(main(['start']))
else:
    # Retain the Flask CLI entry point and its existing DATABASE_URL configuration.
    from studyroom import create_app
    app = create_app()
