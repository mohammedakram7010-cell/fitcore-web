import os

import pytest
from sqlalchemy import event, text

from app import create_app
from app.extensions import db


@pytest.fixture(scope="session")
def app():
    os.environ["FLASK_ENV"] = "testing"
    application = create_app("testing")

    test_uri = application.config.get("SQLALCHEMY_DATABASE_URI")
    test_schema = application.config.get("TEST_DB_SCHEMA", "fitcore_test")

    if not test_uri or "postgres" in test_uri and "localhost:5432/postgres" in test_uri and not os.getenv("TEST_DATABASE_URL") and not os.getenv("DATABASE_URL"):
        pytest.skip("Set TEST_DATABASE_URL (or DATABASE_URL with TEST_DB_SCHEMA=fitcore_test) in .env to run PostgreSQL tests.")

    if test_schema == "public":
        raise RuntimeError("Refusing to run tests in 'public' schema. Set TEST_DB_SCHEMA to an isolated schema like 'fitcore_test'.")

    with application.app_context():
        try:
            with db.engine.connect() as conn:
                conn.execute(text(f'CREATE SCHEMA IF NOT EXISTS "{test_schema}"'))
                conn.commit()
        except Exception as exc:
            pytest.skip(f"PostgreSQL test database unreachable: {exc}")

        @event.listens_for(db.engine, "connect")
        def set_search_path(dbapi_connection, connection_record):
            cursor = dbapi_connection.cursor()
            cursor.execute(f'SET search_path TO "{test_schema}"')
            cursor.close()

        # Re-bind existing pooled connection to isolated test schema
        db.session.remove()
        db.engine.dispose()

        db.create_all()
        yield application
        db.session.remove()
        db.drop_all()
        with db.engine.connect() as conn:
            conn.execute(text(f'DROP SCHEMA IF EXISTS "{test_schema}" CASCADE'))
            conn.commit()


@pytest.fixture(autouse=True)
def clean_tables(app):
    with app.app_context():
        yield
        db.session.rollback()
        for table in reversed(db.metadata.sorted_tables):
            db.session.execute(table.delete())
        db.session.commit()
