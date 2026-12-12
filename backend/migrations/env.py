from alembic import context
from flask import current_app

database = current_app.extensions["migrate"].db


def run_migrations():
    if context.is_offline_mode():
        context.configure(
            dialect_name=database.engine.dialect.name,
            target_metadata=database.metadata,
            literal_binds=True,
        )
        with context.begin_transaction():
            context.run_migrations()
        return

    with database.engine.connect() as connection:
        context.configure(
            connection=connection, target_metadata=database.metadata, compare_type=True
        )
        with context.begin_transaction():
            context.run_migrations()


run_migrations()
