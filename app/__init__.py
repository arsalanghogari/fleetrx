"""Application factory.

    flask --app app init-db   # create tables
    flask --app app seed-db   # create tables + load the sample fleet
"""

import os
import click
from flask import Flask

from . import db
from .api import api_bp
from .views import views_bp


def create_app(test_config=None):
    app = Flask(__name__)
    app.config.from_mapping(
        DATABASE=os.environ.get("DATABASE", db.DEFAULT_DB_PATH),
        SECRET_KEY=os.environ.get("SECRET_KEY", "dev-only-change-me"),
    )
    if test_config:
        app.config.update(test_config)

    app.teardown_appcontext(db.close_db)
    app.register_blueprint(views_bp)
    app.register_blueprint(api_bp, url_prefix="/api")

    @app.cli.command("init-db")
    def init_db_command():
        """Create database tables."""
        db.init_db()
        click.echo("Initialized the database.")

    @app.cli.command("seed-db")
    def seed_db_command():
        """Create tables and load the sample fleet."""
        from .seed import seed
        db.init_db()
        seed()
        click.echo("Seeded the database with the sample fleet.")

    return app
