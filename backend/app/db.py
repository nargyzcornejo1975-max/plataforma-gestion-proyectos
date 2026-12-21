"""Conexión a PostgreSQL. Cada transacción declara su organización y la base filtra por ella (RLS)."""
from contextlib import contextmanager
from functools import lru_cache

from sqlalchemy import Connection, Engine, create_engine, text

from .config import obligatorio


@lru_cache
def motor() -> Engine:
    return create_engine(obligatorio("DATABASE_URL"), pool_pre_ping=True)


def fijar_organizacion(c: Connection, organizacion_id) -> None:
    # El tercer argumento limita el valor a esta transacción: no pasa a otra petición por el pool.
    c.execute(text("SELECT set_config('app.org_id', :o, true)"), {"o": str(organizacion_id)})


@contextmanager
def transaccion(organizacion_id=None):
    with motor().begin() as c:
        if organizacion_id:
            fijar_organizacion(c, organizacion_id)
        yield c
