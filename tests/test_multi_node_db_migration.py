from buddy import db


def test_existing_database_receives_additive_multi_node_task_columns(monkeypatch, tmp_path):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "existing-buddy.sqlite3")
    with db.get_connection() as connection:
        connection.execute("""
            CREATE TABLE tasks (
                id TEXT PRIMARY KEY,
                mission_id TEXT,
                task_type TEXT NOT NULL,
                payload TEXT NOT NULL,
                status TEXT NOT NULL,
                created_at TEXT NOT NULL,
                approved INTEGER,
                submitted_code TEXT DEFAULT '',
                claimed_by TEXT,
                lease_until TEXT,
                stdout TEXT,
                stderr TEXT,
                exit_code INTEGER
            )
        """)
        connection.execute(
            "INSERT INTO tasks (id, task_type, payload, status, created_at) VALUES (?, ?, ?, ?, ?)",
            ("legacy-task", "collect_system_info", "{}", "queued", "2026-01-01T00:00:00+00:00"),
        )

    db.init_db()
    db.init_db()  # The migration is safe to repeat.
    with db.get_connection() as connection:
        columns = {row["name"] for row in connection.execute("PRAGMA table_info(tasks)")}
        row = connection.execute("SELECT * FROM tasks WHERE id = ?", ("legacy-task",)).fetchone()

    assert {"target_node_id", "attempts", "max_attempts"} <= columns
    assert row["target_node_id"] is None
    assert row["attempts"] == 0
    assert row["max_attempts"] == 3
