"""Alembic usa la conexión del dueño del esquema, distinta de la que usa la aplicación."""
from alembic import context
from sqlalchemy import create_engine, pool

from app.config import obligatorio
from app.tables import meta

motor = create_engine(context.config.attributes.get("url") or obligatorio("MIGRATION_DATABASE_URL"), poolclass=pool.NullPool)
with motor.connect() as c:
    context.configure(connection=c, target_metadata=meta)
    with context.begin_transaction():
        context.run_migrations()
