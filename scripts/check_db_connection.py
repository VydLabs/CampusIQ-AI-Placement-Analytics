"""Read-only MySQL connectivity and schema inspection script for CampusIQ.

Run from Windows PowerShell outside the sandbox:
    cd campusiq
    python scripts/check_db_connection.py

Behavior:
- Reads DB_HOST, DB_PORT, DB_USER, DB_PASSWORD, DB_NAME (or DATABASE_URL) from
  environment variables / `campusiq/.env`.
- If DB_PASSWORD is not set in the environment, prompts securely via getpass
  without echoing or logging the password.
- Performs ONLY read-only metadata queries against `campusiq_db`
  (never drops, alters, or writes any table or row).
"""

from __future__ import annotations

import getpass
import os
import sys
from pathlib import Path
from typing import Any
from urllib.parse import urlparse


def _load_env() -> None:
    env_path = Path(__file__).resolve().parent.parent / ".env"
    try:
        from dotenv import load_dotenv
    except ImportError:
        return
    if env_path.exists():
        load_dotenv(dotenv_path=env_path, override=False)


def _get_connection_params() -> dict[str, Any]:
    database_url = os.getenv("DATABASE_URL", "").strip()
    if database_url:
        parsed = urlparse(database_url)
        host = parsed.hostname or "127.0.0.1"
        port = parsed.port or 3306
        user = parsed.username or "root"
        password = parsed.password or ""
        db_name = parsed.path.lstrip("/") or "campusiq_db"
        return {
            "host": host,
            "port": int(port),
            "user": user,
            "password": password,
            "database": db_name,
        }

    host = os.getenv("DB_HOST", "127.0.0.1").strip() or "127.0.0.1"
    port = int(os.getenv("DB_PORT", "3306").strip() or "3306")
    user = os.getenv("DB_USER", "root").strip() or "root"
    db_name = os.getenv("DB_NAME", "campusiq_db").strip() or "campusiq_db"
    password = os.getenv("DB_PASSWORD")
    if password is None or password == "":
        password = getpass.getpass(
            f"Enter MySQL password for '{user}@{host}:{port}/{db_name}' (input hidden): "
        )
    return {
        "host": host,
        "port": port,
        "user": user,
        "password": password,
        "database": db_name,
    }


def _connect(params: dict[str, Any]) -> tuple[Any, str]:
    try:
        import pymysql

        conn = pymysql.connect(
            host=params["host"],
            port=params["port"],
            user=params["user"],
            password=params["password"],
            database=params["database"],
            connect_timeout=10,
            read_timeout=15,
            charset="utf8mb4",
            cursorclass=pymysql.cursors.DictCursor,
        )
        return conn, "pymysql"
    except ImportError:
        pass

    try:
        import mysql.connector

        conn = mysql.connector.connect(
            host=params["host"],
            port=params["port"],
            user=params["user"],
            password=params["password"],
            database=params["database"],
            connection_timeout=10,
        )
        return conn, "mysql-connector"
    except ImportError as exc:
        raise RuntimeError(
            "Neither 'pymysql' nor 'mysql-connector' is installed. "
            "Install PyMySQL with: pip install pymysql python-dotenv"
        ) from exc


def _fetchall_dicts(cursor: Any, driver: str) -> list[dict[str, Any]]:
    rows = cursor.fetchall()
    if driver == "pymysql":
        return list(rows)
    columns = [desc[0] for desc in cursor.description]
    return [dict(zip(columns, row)) for row in rows]


def inspect_schema() -> int:
    _load_env()
    params = _get_connection_params()
    safe_target = f"{params['user']}@{params['host']}:{params['port']}/{params['database']}"
    print(f"[CampusIQ DB Check] Connecting to {safe_target} (read-only)...")

    try:
        conn, driver = _connect(params)
    except Exception as exc:
        print(f"[ERROR] Connection failed ({type(exc).__name__}): {exc}")
        return 1

    try:
        with conn.cursor() as cur:
            cur.execute("SELECT DATABASE() AS db_name, VERSION() AS mysql_version")
            meta = _fetchall_dicts(cur, driver)[0]
            print(
                f"[OK] Connected via {driver} | Database: {meta['db_name']} | "
                f"MySQL Version: {meta['mysql_version']}"
            )

            cur.execute(
                """
                SELECT TABLE_NAME, ENGINE, TABLE_ROWS, CREATE_TIME, UPDATE_TIME
                FROM INFORMATION_SCHEMA.TABLES
                WHERE TABLE_SCHEMA = %s
                ORDER BY TABLE_NAME
                """,
                (params["database"],),
            )
            tables = _fetchall_dicts(cur, driver)

            if not tables:
                print("\n[INFO] No tables found in campusiq_db yet.")
                return 0

            print(f"\nFound {len(tables)} table(s) in '{params['database']}':")
            for tbl in tables:
                tname = tbl["TABLE_NAME"]
                cur.execute(f"SELECT COUNT(*) AS exact_count FROM `{tname}`")
                exact_count = _fetchall_dicts(cur, driver)[0]["exact_count"]
                print(
                    f"\n--- Table: {tname} | Engine: {tbl['ENGINE']} | "
                    f"Exact Rows: {exact_count} ---"
                )

                cur.execute(
                    """
                    SELECT COLUMN_NAME, COLUMN_TYPE, IS_NULLABLE, COLUMN_KEY, COLUMN_DEFAULT, EXTRA
                    FROM INFORMATION_SCHEMA.COLUMNS
                    WHERE TABLE_SCHEMA = %s AND TABLE_NAME = %s
                    ORDER BY ORDINAL_POSITION
                    """,
                    (params["database"], tname),
                )
                cols = _fetchall_dicts(cur, driver)
                for col in cols:
                    key_info = f" [{col['COLUMN_KEY']}]" if col["COLUMN_KEY"] else ""
                    extra = f" ({col['EXTRA']})" if col["EXTRA"] else ""
                    print(
                        f"  - {col['COLUMN_NAME']}: {col['COLUMN_TYPE']} "
                        f"NULL={col['IS_NULLABLE']}{key_info}{extra}"
                    )

                cur.execute(
                    """
                    SELECT CONSTRAINT_NAME, COLUMN_NAME, REFERENCED_TABLE_NAME, REFERENCED_COLUMN_NAME
                    FROM INFORMATION_SCHEMA.KEY_COLUMN_USAGE
                    WHERE TABLE_SCHEMA = %s
                      AND TABLE_NAME = %s
                      AND REFERENCED_TABLE_NAME IS NOT NULL
                    ORDER BY CONSTRAINT_NAME
                    """,
                    (params["database"], tname),
                )
                fks = _fetchall_dicts(cur, driver)
                for fk in fks:
                    print(
                        f"  * FK {fk['CONSTRAINT_NAME']}: {fk['COLUMN_NAME']} -> "
                        f"{fk['REFERENCED_TABLE_NAME']}.{fk['REFERENCED_COLUMN_NAME']}"
                    )

        print("\n[OK] Schema inspection completed with zero modifications.")
        return 0
    finally:
        conn.close()


if __name__ == "__main__":
    sys.exit(inspect_schema())
