import os
import re
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


_database_directory = tempfile.TemporaryDirectory()
_original_environment = {
    key: os.environ.get(key)
    for key in ("TRACKER_DB", "DATABASE_URL", "VERCEL", "FLASK_SECRET_KEY")
}
os.environ["TRACKER_DB"] = os.path.join(_database_directory.name, "test.db")
os.environ.pop("DATABASE_URL", None)
os.environ.pop("VERCEL", None)
os.environ["FLASK_SECRET_KEY"] = "test-only-secret"

import database
from app import app, query

for _key, _value in _original_environment.items():
    if _value is None:
        os.environ.pop(_key, None)
    else:
        os.environ[_key] = _value


class ApplicationTests(unittest.TestCase):
    def setUp(self):
        app.config["TESTING"] = True
        self.client = app.test_client()
        query("DELETE FROM problems")
        query("DELETE FROM users")

    def register(self, username, email):
        response = self.client.get("/register")
        token = re.search(
            r'name="csrf_token" value="([^"]+)"',
            response.get_data(as_text=True),
        ).group(1)
        return self.client.post(
            "/register",
            data={
                "csrf_token": token,
                "name": "Test Student",
                "username": username,
                "email": email,
                "password": "test-password-123",
            },
        )

    def test_registering_account_creates_session_and_redirects(self):
        response = self.register("test-student", "student@example.com")

        self.assertEqual(response.status_code, 302)
        self.assertIsNotNone(self.client.get_cookie("session"))
        self.assertEqual(self.client.get(response.location).status_code, 200)
        self.assertEqual(
            query("SELECT username FROM users WHERE email = ?", ("student@example.com",))[0][
                "username"
            ],
            "test-student",
        )

    def test_duplicate_account_is_reported_without_creating_second_user(self):
        self.register("test-student", "student@example.com")

        response = self.register("test-student", "another@example.com")

        self.assertEqual(response.status_code, 200)
        self.assertIn("already in use", response.get_data(as_text=True))
        self.assertEqual(
            len(query("SELECT id FROM users WHERE username = ?", ("test-student",))),
            1,
        )

    def test_existing_sqlite_schema_is_migrated(self):
        with tempfile.TemporaryDirectory() as directory:
            database_path = Path(directory) / "legacy.db"
            conn = sqlite3.connect(database_path)
            try:
                conn.execute(
                    """CREATE TABLE users (
                        id INTEGER PRIMARY KEY,
                        name TEXT NOT NULL,
                        email TEXT NOT NULL COLLATE NOCASE UNIQUE,
                        password_hash TEXT NOT NULL
                    )"""
                )
                conn.execute(
                    """CREATE TABLE problems (
                        id INTEGER PRIMARY KEY,
                        title TEXT NOT NULL,
                        topic TEXT NOT NULL,
                        level TEXT NOT NULL,
                        revise INTEGER NOT NULL
                    )"""
                )
                conn.execute(
                    "INSERT INTO users (name, email, password_hash) "
                    "VALUES (?, ?, ?)",
                    ("Legacy Student", "legacy@example.com", "hash"),
                )
                conn.commit()
            finally:
                conn.close()

            original_path = database.DB
            database.DB = database_path
            try:
                database.initialize_database()
            finally:
                database.DB = original_path

            conn = sqlite3.connect(database_path)
            try:
                username = conn.execute(
                    "SELECT username FROM users WHERE email = ?",
                    ("legacy@example.com",),
                ).fetchone()[0]
                problem_columns = {
                    row[1] for row in conn.execute("PRAGMA table_info(problems)")
                }
            finally:
                conn.close()

        self.assertEqual(username, "legacy")
        self.assertTrue({"area", "user_id", "solution_json"} <= problem_columns)

    def test_vercel_requires_database_and_session_secret(self):
        environment = os.environ.copy()
        environment["VERCEL"] = "1"
        environment.pop("DATABASE_URL", None)
        environment.pop("FLASK_SECRET_KEY", None)
        missing_database = subprocess.run(
            [sys.executable, "-c", "import app"],
            cwd=Path(__file__).resolve().parents[1],
            env=environment,
            capture_output=True,
            text=True,
        )
        self.assertIn("DATABASE_URL is required on Vercel", missing_database.stderr)

        environment["DATABASE_URL"] = "postgresql://not-used"
        missing_secret = subprocess.run(
            [sys.executable, "-c", "import app"],
            cwd=Path(__file__).resolve().parents[1],
            env=environment,
            capture_output=True,
            text=True,
        )
        self.assertIn("FLASK_SECRET_KEY is required", missing_secret.stderr)


if __name__ == "__main__":
    unittest.main()
