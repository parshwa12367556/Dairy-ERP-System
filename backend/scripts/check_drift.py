import os
from pathlib import Path

from alembic import command
from alembic.config import Config

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import create_app

url = os.environ["TEST_DATABASE_URL"]
app = create_app({"APP_ENV": "testing", "SQLALCHEMY_DATABASE_URI": url})
path = Path(__file__).resolve().parents[1] / "migrations"
config = Config(str(path / "alembic.ini"))
config.set_main_option("script_location", str(path))
with app.app_context():
    command.check(config)
print("DRIFT_OK")
print(f"time_mean={statistics.mean([1])}")
