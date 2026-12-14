import hashlib
import hmac
import secrets

import pytest
import os

import app.models as user_models


def _fast_hash(password, method='scrypt', salt_length=16):
    """Test stand-in for werkzeug.security.generate_password_hash."""
    salt = secrets.token_hex(8)
    return f'test${salt}${hashlib.sha256((salt + password).encode()).hexdigest()}'


def _fast_check(stored, password):
    parts = str(stored or '').split('$')
    if len(parts) != 3 or parts[0] != 'test':
        return False
    return hmac.compare_digest(parts[2], hashlib.sha256((parts[1] + password).encode()).hexdigest())


# werkzeug's default scrypt costs ~0.21 s per hash, and the suite hashes on every
# registration, login and password change. Only this conftest patches the module,
# so the production image and seed.py keep the real werkzeug default.
user_models.generate_password_hash = _fast_hash
user_models.check_password_hash = _fast_check


def pytest_ignore_collect(collection_path, config):
    if collection_path.name == 'postgres' and os.getenv('RUN_PG_CONCURRENCY_TESTS') != 'true':
        return True
from sqlalchemy import event
from app import create_app
from app.extensions import db


@pytest.fixture
def app(tmp_path):
    app = create_app({"TESTING": True, "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
                      "ENABLE_DEMO_SEED": True, "ENABLE_TEST_LECTURER": True,
                      "TEST_LECTURER_EMAIL": "test-lecturer@example.test",
                      "SCHEMATIC_UPLOAD_DIR": str(tmp_path / 'schematics')})
    with app.app_context():
        @event.listens_for(db.engine, "connect")
        def foreign_keys(connection, record):
            connection.execute("PRAGMA foreign_keys=ON")
        db.create_all()
        yield app
        db.session.remove()
        db.drop_all()
