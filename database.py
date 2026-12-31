import os
import re
import sqlite3
from contextlib import contextmanager
from pathlib import Path


DATABASE_URL = os.environ.get("DATABASE_URL")
DB = Path(os.environ.get("TRACKER_DB", Path(__file__).with_name("tracker.db")))

try:
    import psycopg
    from psycopg.rows import dict_row
except ImportError:
    psycopg = None
    dict_row = None

INTEGRITY_ERRORS = (sqlite3.IntegrityError,) + (
    (psycopg.IntegrityError,) if psycopg is not None else ()
)


def _connect():
    if DATABASE_URL:
        if psycopg is None:
            raise RuntimeError(
                "DATABASE_URL is set, but psycopg is not installed. "
                "Install the dependencies from requirements.txt."
            )
        return psycopg.connect(
            DATABASE_URL,
            row_factory=dict_row,
            connect_timeout=10,
        )

    connection = sqlite3.connect(DB)
    connection.row_factory = sqlite3.Row
    return connection


@contextmanager
def connection():
    conn = _connect()
    try:
        yield conn
    except BaseException:
        conn.rollback()
        raise
    else:
        conn.commit()
    finally:
        conn.close()


def _prepare_sql(sql):
    return sql.replace("?", "%s") if DATABASE_URL else sql


def execute(conn, sql, values=()):
    return conn.execute(_prepare_sql(sql), values)


def query(sql, values=()):
    with connection() as conn:
        cursor = execute(conn, sql, values)
        return cursor.fetchall() if cursor.description is not None else []


def _table_columns(conn, table):
    if DATABASE_URL:
        rows = execute(
            conn,
            "SELECT column_name AS name FROM information_schema.columns "
            "WHERE table_schema = current_schema() AND table_name = ?",
            (table,),
        ).fetchall()
    else:
        rows = execute(conn, f"PRAGMA table_info({table})").fetchall()
    return {row["name"] for row in rows}


def _add_column(conn, statement):
    if DATABASE_URL:
        statement = statement.replace(
            "ADD COLUMN ",
            "ADD COLUMN IF NOT EXISTS ",
            1,
        )
    execute(conn, statement)


def initialize_database():
    user_id_definition = "SERIAL PRIMARY KEY" if DATABASE_URL else "INTEGER PRIMARY KEY"
    email_collation = "" if DATABASE_URL else " COLLATE NOCASE"

    with connection() as conn:
        execute(
            conn,
            f"""CREATE TABLE IF NOT EXISTS users (
                id {user_id_definition},
                name TEXT NOT NULL,
                email TEXT NOT NULL{email_collation} UNIQUE,
                password_hash TEXT NOT NULL,
                username TEXT
            )""",
        )
        execute(
            conn,
            f"""CREATE TABLE IF NOT EXISTS problems (
                id {user_id_definition},
                title TEXT NOT NULL,
                topic TEXT NOT NULL,
                level TEXT NOT NULL,
                revise INTEGER NOT NULL,
                area TEXT NOT NULL DEFAULT 'Coding / DSA',
                target_date TEXT,
                daily_minutes INTEGER NOT NULL DEFAULT 60,
                solution_json TEXT,
                description TEXT,
                user_id INTEGER REFERENCES users(id)
            )""",
        )
        execute(
            conn,
            """CREATE TABLE IF NOT EXISTS app_settings (
                name TEXT PRIMARY KEY,
                value TEXT NOT NULL
            )""",
        )

        user_columns = _table_columns(conn, "users")
        if "username" not in user_columns:
            _add_column(conn, "ALTER TABLE users ADD COLUMN username TEXT")

        used_usernames = {
            row["username"].lower()
            for row in execute(
                conn,
                "SELECT username FROM users "
                "WHERE username IS NOT NULL AND username != ''",
            ).fetchall()
        }
        accounts = execute(
            conn,
            "SELECT id, email FROM users "
            "WHERE username IS NULL OR username = '' ORDER BY id",
        ).fetchall()
        for account in accounts:
            base_username = re.sub(
                r"[^a-z0-9_.-]", "", account["email"].split("@", 1)[0].lower()
            )
            base_username = base_username.strip("._-") or "student"
            if len(base_username) < 3:
                base_username = "student"
            candidate = base_username[:30]
            suffix = 2
            while candidate.lower() in used_usernames:
                suffix_text = f"_{suffix}"
                candidate = f"{base_username[:30 - len(suffix_text)]}{suffix_text}"
                suffix += 1
            execute(
                conn,
                "UPDATE users SET username = ? WHERE id = ?",
                (candidate, account["id"]),
            )
            used_usernames.add(candidate.lower())

        execute(
            conn,
            "CREATE UNIQUE INDEX IF NOT EXISTS users_username_unique "
            "ON users(username)",
        )
        execute(
            conn,
            "CREATE UNIQUE INDEX IF NOT EXISTS users_email_unique "
            "ON users(LOWER(email))",
        )

        problem_columns = _table_columns(conn, "problems")
        problem_migrations = {
            "area": "ALTER TABLE problems ADD COLUMN area "
                    "TEXT NOT NULL DEFAULT 'Coding / DSA'",
            "target_date": "ALTER TABLE problems ADD COLUMN target_date TEXT",
            "daily_minutes": "ALTER TABLE problems ADD COLUMN daily_minutes "
                             "INTEGER NOT NULL DEFAULT 60",
            "solution_json": "ALTER TABLE problems ADD COLUMN solution_json TEXT",
            "description": "ALTER TABLE problems ADD COLUMN description TEXT",
            "user_id": "ALTER TABLE problems ADD COLUMN user_id "
                       "INTEGER REFERENCES users(id)",
        }
        for column, statement in problem_migrations.items():
            if column not in problem_columns:
                _add_column(conn, statement)

        execute(
            conn,
            "CREATE INDEX IF NOT EXISTS problems_user_area "
            "ON problems(user_id, area)",
        )
