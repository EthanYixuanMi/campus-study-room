<p align="right"><strong>English</strong> | <a href="README.zh-CN.md">简体中文</a></p>

# CPS 3740 Campus Study Room Reservation System

This is a course-project framework built with **Python + Flask + SQLAlchemy + MySQL**. The UI supports both English and Chinese. When you run `run.py` directly, it interactively connects to MySQL, creates any missing tables, and starts the app. The application uses MySQL only. The Flask CLI can use the saved local connection settings or the `DATABASE_URL` environment variable.

## 1. Run directly in PyCharm

1. Open the cloned `campus_study_room` directory in PyCharm.
2. Select a Python 3.10+ interpreter and install the dependencies in the PyCharm terminal:

   ```powershell
   python -m pip install -r requirements.txt
   ```

3. In PyCharm's Terminal, run `python run.py` and enter your MySQL connection details when prompted. The default port of a local MySQL81 service is `3307`. The connection details you enter the first time are saved in a locally ignored config file, so you won't need to enter them again on later runs.
4. The system creates any missing tables. Demo data is added only when all five tables are empty. Then open `http://127.0.0.1:5000/` in your browser. You can switch to Chinese in the top-right corner.

The target MySQL database must be created in advance, for example `campus_study_rooms`. The program will not overwrite existing data and will not migrate existing table structures. When using the Flask CLI, you can use the saved MySQL configuration or set `DATABASE_URL`.

Demo accounts (for local testing only):

| Role | Email | Password |
| --- | --- | --- |
| Student | `student@example.edu` | `Student123!` |
| Admin | `staff@example.edu` | `Staff123!` |

Use the student account to test searching, booking, history and cancellation. Use the admin account to test buildings, rooms, opening hours and statistics. The registration page only creates student accounts.

## 2. Switching to MySQL 8

You need a working MySQL account on your machine with permission to create tables. Do not send your database password to anyone or put it in source code.

### Step 1: Create an empty database

Log in to your MySQL service in MySQL Workbench and run:

```sql
CREATE DATABASE campus_study_rooms
  CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
```

If the database already exists, first confirm it is the one you intend to use for this project. The program will not drop or recreate an existing database.

### Step 2: Set the database connection

In PyCharm, go to **Run → Edit Configurations → Environment variables** and set the following for `run.py`:

```text
DATABASE_URL=mysql+pymysql://root:YOUR_PASSWORD@127.0.0.1:3306/campus_study_rooms?charset=utf8mb4
SECRET_KEY=replace-with-a-random-string
```

Replace `root` and `YOUR_PASSWORD` with your own database account and password, and adjust the account, password and port to match your MySQL service. If the password contains special characters such as `@`, `:` or `/`, URL-encode it before putting it into the connection string.

You can generate a random key in a local terminal:

```powershell
python -c "import secrets; print(secrets.token_hex(32))"
```

`.env.example` is only a configuration example and is not loaded automatically. Environment variables in a PyCharm run configuration and in the terminal are independent of each other.

### Step 3: Initialize tables and demo data

Open PyCharm's PowerShell terminal in the project directory, set `DATABASE_URL` and `SECRET_KEY` **in that terminal as well**, then run:

```powershell
$env:DATABASE_URL = 'mysql+pymysql://root:YOUR_PASSWORD@127.0.0.1:3306/campus_study_rooms?charset=utf8mb4'
$env:SECRET_KEY = 'the-same-random-string-as-in-your-run-configuration'
python -m flask --app run:app init-db
python -m flask --app run:app seed-demo
```

Replace the placeholder values above with your own. `init-db` creates missing tables; it does not migrate or reset existing tables. `seed-demo` adds test data only when all five tables are empty and never overwrites data in a non-empty database. Afterwards, you can run `python run.py` and enter your MySQL connection details; the top of the page should show `Database: MySQL`.

If you don't need the demo accounts, skip `seed-demo` and create an admin with the interactive command:

```powershell
python -m flask --app run:app create-staff
```

The command prompts for a name, email and password (the password is not echoed). With an empty database, an admin must first add buildings, rooms and opening hours.

`database/schema.sql` contains the MySQL `CREATE TABLE` statements generated from the Python models, provided for course-assignment review. For an empty database you can run it **or** use `init-db`; there is no need to do both. A real MySQL connection still needs to be verified with your own account.

## 3. Features and database structure

- Student registration and password login; passwords are stored as hashes.
- Search rooms by building, capacity, date, and start/end time.
- Create reservations, view your own reservation history, and cancel your own reservations.
- Admins can add buildings, add/edit rooms, set weekly opening hours for each room, view and cancel reservations, and view the number of bookings and hours per room.
- Booking conflicts use half-open intervals: a conflict occurs only when an existing reservation's start time is `<` the new reservation's end time **and** the existing reservation's end time is `>` the new reservation's start time. Back-to-back time slots are allowed.
- With MySQL, InnoDB transactions and room row locks are used: after the room is locked, conflicts are checked again before writing. Admin changes to room status or opening hours, and reservation cancellations, follow the same room-locking protocol.
- Five tables: `users`, `buildings`, `rooms`, `room_hours`, `reservations`. The four main relationships are building → rooms, room → opening hours, user → reservations, and room → reservations.

Times are interpreted in the local time zone of the server. The prototype does not include email notifications, cross-time-zone handling or public internet deployment. Flask's built-in server is for local course development only; the demo passwords must not be used in real environments. A production deployment needs HTTPS, a separate secret key, a proper WSGI server and additional security configuration.

## 4. Project layout

```text
campus_study_room/
├── run.py                  # PyCharm entry point
├── requirements.txt        # Python dependencies
├── .env.example            # Example environment variables (not auto-loaded)
├── database/schema.sql     # Reference MySQL CREATE TABLE statements
├── studyroom/
│   ├── __init__.py         # App, config, commands and CSRF
│   ├── models.py           # The five data tables
│   ├── db.py               # Database connection
│   ├── services.py         # Search and reservation transactions
│   ├── auth.py             # Register, log in, log out
│   ├── views.py            # Room and student reservation pages
│   ├── admin.py            # Admin features
│   ├── templates/          # HTML pages
│   └── static/style.css    # Page styles
└── tests/test_app.py       # Functional and concurrency tests
```

## 5. Running the tests

From the project root:

```powershell
python -m unittest discover -s tests -v
```

The tests use MySQL only and create a randomly named temporary test database; they do not touch the project's real database. Set `TEST_MYSQL_ADMIN_URL` before running; the test account needs CREATE/DROP DATABASE privileges. The tests only drop databases they created themselves, whose names start with `study_test_`. If the variable is not set, the database integration tests are skipped, which does not mean they passed.

## 6. Course-project notes and roles

The login page is shared by students and admins; the email and password determine the account. Registration can only create students, and admin accounts are created with the `create-staff` command. Students can only access their own reservations. After logging in, admins land in the admin dashboard, where they can manage rooms, cancel reservations, and view lists and single-record details for all five tables (password hashes are never shown). The dashboard provides per-room and per-user reservation statistics. Lists and detail views are read-only; changes to rooms, opening hours and reservations are still made through the existing actions, so not every table has a full edit form.

A newly created empty demo database contains 3 users and 3 reservations. Existing databases will not automatically get new records or structure changes. An existing database needs a separate migration and data check — do not assume that model changes have taken effect.

- `database/course_queries.sql`: IN, BETWEEN, LIKE; UNION, INTERSECT, EXCEPT; 3 main join queries (2 of which are outer joins) plus extra examples; nested queries and GROUP BY/HAVING. MySQL's EXCEPT corresponds to set difference; INTERSECT/EXCEPT require MySQL 8.0.31 or later.
- `database/course_objects.sql`: two database views, one cursor stored procedure and one insert trigger. Run it in MySQL Workbench on an initialized MySQL database; you need the corresponding object-creation privileges. Do not re-run it if the procedure and trigger already exist, to avoid overwriting existing objects. The trigger checks same-day and time order only and does not on its own prevent concurrent double-booking; reservation conflicts are still handled by the application transaction and the room lock.
- The instructor has corrected the join-query requirement: there are 3 join queries in total, 2 of which are outer joins. The 3 corresponding queries are labeled separately in the script.
- The scripts have not yet been verified on the target MySQL database. The per-query screenshots, the Word document and an editable form for each table required by the course are not yet finished. Before submitting, verify on a real MySQL instance and record the results, check the record counts of each table, and complete the screenshots and document.

## 7. Student workflow

On the home page, pick a date, time, building and number of people. You can also click "View schedule" on a room card to first see the room's opening hours for that day and the booked time slots, then choose a time and proceed to the confirmation page. The schedule does not show other people's names. My Reservations separates upcoming, in-progress, finished and cancelled bookings. After logging in, you can use "Change password" at the top, which requires verifying your current password. Admins can edit building details in the `buildings` table in the dashboard.

## 8. Interactive MySQL tool

First create an empty database in MySQL Workbench (only once):

```sql
CREATE DATABASE campus_study_rooms CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
```

In PyCharm's Terminal, open the project directory, install `requirements.txt` with the same Python interpreter as the project, then run:

```powershell
python mysql_tool.py check
python mysql_tool.py init
python mysql_tool.py seed
python mysql_tool.py run
```

On first setup you will be asked for the host, port, username, database name and password; the current default port is 3307 for a local MySQL81 service. Press Enter to accept the defaults in square brackets. After a successful connection, the configuration is saved locally at `instance/mysql_config.json`; the password is stored in plain text, and this directory is excluded from GitHub. The MySQL account must have permission to connect to the target database; `init` also needs permission to create tables. `check` verifies the connection, the version and whether the tables exist; it does not check whether old tables are fully compatible with the models. `init` only creates missing tables and does not alter old table structures. `seed` inserts demo data only when all five project tables are empty and never overwrites existing records. `run` starts the local service using MySQL and stops when you close the terminal; reservations made on other databases are not automatically copied into MySQL.

These operations require a local MySQL service and your own account and password. If you get a connection error, check that the service is running, the port, the account and password, and that the target database has been created. Do not send your password to anyone.

## 9. Start and initialize MySQL in one step

In PyCharm's Terminal in the project directory, run `python run.py`. On first use, with the default local MySQL81 configuration, you only need to enter the password once; after a successful connection it is saved to `instance/mysql_config.json`, and later runs need no input. The program first checks the connection, then creates missing tables; if all five tables are empty it adds demo data, then starts the web app. Existing records are never overwritten, and existing table structures are not migrated automatically. The database itself must be created in advance. Please enter the password in the Terminal, because some PyCharm run windows do not support hidden password input.

To change the MySQL password or address, run `python mysql_tool.py configure` in the Terminal. The password is stored in plain text in `instance/mysql_config.json`, so do not share that file; `instance/` is listed in `.gitignore` and will not be synced to GitHub. Please use the Terminal for the first password entry.

## 10. SLAC-style reservation flow

The home page shows reference photos of meeting rooms and study rooms officially published by the Wenzhou-Kean University Library (loaded from the university website, so an internet connection is required; the demo rooms do not correspond to the photos). Image source: https://library.wku.edu.cn/en/node/1946 . You can search by equipment, view each day's booked time slots and one-hour quick-available slots; conflicts are checked again on submission. Students can modify reservations that have not started yet; if the same room has a conflict, the original reservation is kept. The flow is modeled on the library's booking, modification and cancellation process; this project is not integrated with university accounts, door access, email or real room availability, and does not automatically enforce the university's booking and check-in rules.

## 11. Campus buildings and rooms

On startup, campus buildings from the university's public information are added, and SLAC 303, 401–404, 501–503, 601, 604A/B/C and 605 are added as demo bookable rooms. Room numbers and room types refer to the WKU Library 2025 floor guide: https://library.wku.edu.cn/zh-hans/node/1952 . The capacity, hours and booking status of these rooms are demo settings and do not represent the university's real configuration or live availability. Other buildings currently only have a building entry; admins can add rooms once confirmed. Existing buildings and rooms will not be overwritten; adding new buildings and rooms does not affect existing reservations. Restarting restores any of the above school room numbers that were deleted.

## 12. Resource categories

The home page can filter by discussion room, meeting room, study room, public art classroom and other resources. Categories are currently recognized through the room's facility tags; when editing a room, admins can keep the corresponding English tags (`Discussion room`, `Meeting room`, `Study room`, `Public art classroom`). The art classrooms A.C. 109-Piano 1, A.C. 110-Piano 2 and Canteen 2 312-Dance Room were entered from a screenshot of the university's booking system; the full building name of A.C. is not given in the screenshot. The default capacity and hours of the art classrooms are demo placeholders and need to be verified by an admin. The booking and cancellation restrictions mentioned in the screenshot are shown as hints only; this system does not implement the university's door access or automatic enforcement of these rules.

### MySQL tests

Once a MySQL connection configuration has been saved locally, you can run this from the project directory:

```powershell
python run_mysql_tests.py
```

The tests create a temporary database named `study_test_` plus a random identifier, and drop the temporary database they created when finished. The MySQL account needs permission to create and drop databases; the project's `campus_study_rooms` is never reset. If you run unittest directly without setting `TEST_MYSQL_ADMIN_URL`, the database tests are shown as skipped.

## Local DeepSeek booking assistant

Use Python 3.10 or newer and install requirements in your virtual environment.
Start your MySQL service, create the project database if it does not already
exist, and use the same MySQL account and port in the startup prompt.

```sql
CREATE DATABASE IF NOT EXISTS campus_study_rooms CHARACTER SET utf8mb4;
```

In PowerShell, set the DeepSeek key for the current terminal without typing it
into a command that will be saved to history. Then run the app:

```powershell
$env:DEEPSEEK_API_KEY = [System.Net.NetworkCredential]::new('', (Read-Host 'DeepSeek API key' -AsSecureString)).Password
python run.py
```

Open http://127.0.0.1:5000/, sign in, and select **AI booking assistant**.
For example, ask for a discussion room at SLAC for four people tomorrow from
14:00 to 15:00. The assistant asks for missing information, queries current
availability, and links each matching room to the existing confirmation page.
The booking service checks availability again when the user confirms.

The app sends recent chat turns and the public building labels to DeepSeek.
Chat history is held in the current page. The server API key is read from the
environment. Set DEEPSEEK_MODEL if you want to override the deepseek-flash default.
