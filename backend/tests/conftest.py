
import os
from pathlib import Path

import pytest
from dotenv import dotenv_values


# Find the project root
PROJECT_ROOT = Path(__file__).resolve().parents[2]

# Read our local database settings
ENV_FILE = PROJECT_ROOT / ".env.local"
settings = dotenv_values(ENV_FILE)

MAIN_DATABASE = settings.get("POSTGRES_DB")
TEST_DATABASE = settings.get("POSTGRES_TEST_DB")


# Safety: never use the main database for automated tests
if MAIN_DATABASE != "vision_assistant":
    raise pytest.UsageError(
        "Expected main database: vision_assistant"
    )

if TEST_DATABASE != "vision_assistant_test":
    raise pytest.UsageError(
        "Expected test database: vision_assistant_test"
    )

if MAIN_DATABASE == TEST_DATABASE:
    raise pytest.UsageError(
        "Main and test databases must be different"
    )


# Redirect PostgreSQL connections during pytest
# This affects only the pytest Python process.
os.environ["POSTGRES_DB"] = TEST_DATABASE


def pytest_sessionstart(session):
    """
    Verify the PostgreSQL connection before running tests.
    """

    from backend.app.postgres_database import (
        get_postgres_connection,
    )

    with get_postgres_connection() as connection:
        actual_database = connection.execute(
            "SELECT current_database() AS name"
        ).fetchone()["name"]

    if actual_database != TEST_DATABASE:
        raise pytest.UsageError(
            "Unsafe database connection: "
            f"{actual_database}"
        )

    print(
        f"\nPytest PostgreSQL database: {actual_database}"
    )
