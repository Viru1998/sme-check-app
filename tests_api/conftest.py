"""Test-wide setup for the API tests.

api.database reads DATABASE_URL at import time. Pointing it at an in-memory
database before `api` is imported means no test can touch sme_check.db, even
by accident. The tests themselves use their own databases:
test_api.py overrides get_db with an in-memory StaticPool engine, and
test_migrations.py migrates a temp file.
"""

import os

os.environ["DATABASE_URL"] = "sqlite://"
