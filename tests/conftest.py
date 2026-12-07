import os

import pytest
from sqlalchemy import event, text

from app import create_app
from app.extensions import db


@pytest.fixture(scope="session")
def app():
    os.environ["FLASK_ENV"] = "testing"
    application = create_app("testing")

    test_uri = application.config.get("SQLALCHEMY_DATABASE_URI", "")
    test_schema = application.config.get("TEST_DB_SCHEMA", "fitcore_test")

    with application.app_context():
        if test_uri.startswith("sqlite"):
            db.create_all()
            yield application
            db.session.remove()
            db.drop_all()
            db.engine.dispose()
            db_path = test_uri.replace("sqlite:///", "", 1)
            if db_path and os.path.exists(db_path):
                os.remove(db_path)
            return

        if test_schema == "public":
            raise RuntimeError("Refusing to run tests in 'public' schema. Set TEST_DB_SCHEMA to an isolated schema.")

        with db.engine.connect() as conn:
            conn.execute(text(f'CREATE SCHEMA IF NOT EXISTS "{test_schema}"'))
            conn.commit()

        @event.listens_for(db.engine, "connect")
        def set_search_path(dbapi_connection, connection_record):
            cursor = dbapi_connection.cursor()
            cursor.execute(f'SET search_path TO "{test_schema}"')
            cursor.close()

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
