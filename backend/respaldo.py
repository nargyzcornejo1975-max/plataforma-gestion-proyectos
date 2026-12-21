"""Respaldo de la base y restauración comprobada. Nunca escribe sobre una base que ya existe.

    python respaldo.py crear                        respalda y comprueba la copia en una base temporal
    python respaldo.py comprobar ARCHIVO            repite la comprobación de una copia guardada
    python respaldo.py restaurar ARCHIVO --base X   crea la base X, nueva, con la copia

Junto a cada copia queda un .json con las filas y la huella de cada tabla, tomadas en el mismo instante que la copia.
"""
import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

import psycopg
from psycopg import sql
from sqlalchemy.engine import URL, make_url

RAIZ = Path(__file__).parent.parent
CARPETA = RAIZ / ".respaldos"
# Permiten entrar o dicen quién lo intentó: una copia no debe devolver accesos ya cerrados. Se guarda la tabla, no sus filas.
SIN_FILAS = ["access_codes", "login_failures", "sessions"]
ESTRUCTURA = {
    "columnas": "SELECT table_name, column_name, data_type, is_nullable, column_default, generation_expression FROM information_schema.columns WHERE table_schema = 'public'",
    "restricciones": "SELECT conrelid::regclass::text, conname, pg_get_constraintdef(oid) FROM pg_constraint WHERE connamespace = 'public'::regnamespace",
    "índices": "SELECT indexname, indexdef FROM pg_indexes WHERE schemaname = 'public'",
    "políticas": "SELECT tablename, policyname, cmd, roles::text, qual, with_check FROM pg_policies WHERE schemaname = 'public'",
    "seguridad por fila": "SELECT relname, relrowsecurity, relforcerowsecurity, pg_get_userbyid(relowner) FROM pg_class WHERE relnamespace = 'public'::regnamespace AND relkind = 'r'",
    "permisos": "SELECT c.relname, pg_get_userbyid(a.grantee), a.privilege_type FROM pg_class c, aclexplode(c.relacl) a WHERE c.relnamespace = 'public'::regnamespace AND c.relkind = 'r'",
}


class ErrorRespaldo(Exception):
    pass


def _ejecutar(programa: str, url: URL, *args: str) -> None:
    exe = Path(os.environ.get("PG_BIN", RAIZ / ".pg/pgsql/bin")) / (programa + (".exe" if os.name == "nt" else ""))
    # La contraseña va en el entorno: en los argumentos la vería cualquier programa del equipo.
    r = subprocess.run([str(exe), "-h", url.host, "-p", str(url.port or 5432), "-U", url.username, "--no-password", *args],
                       env={**os.environ, "PGPASSWORD": url.password or ""}, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode:
        raise ErrorRespaldo(f"{programa} falló: {r.stderr.strip()[-600:]}")


def conectar(url: URL, **k):
    return psycopg.connect(host=url.host, port=url.port, user=url.username, password=url.password, dbname=url.database, **k)


def administrador(url: URL) -> URL:
    """Crear bases exige el administrador de PostgreSQL. La aplicación no tiene ese permiso ni conoce su contraseña."""
    archivo = RAIZ / ".pg/admin.txt"
    clave = os.environ.get("PG_ADMIN_PASSWORD") or (archivo.read_text().strip() if archivo.exists() else None)
    if not clave:
        raise ErrorRespaldo("Falta la contraseña del administrador: define PG_ADMIN_PASSWORD.")
    return url.set(username="postgres", password=clave, database="postgres")


def _normal(valor):
    """PostgreSQL reescribe `(ARRAY['a'::varchar])::text[]` como `ARRAY[('a'::varchar)::text]` al restaurar. Es la misma regla."""
    if not isinstance(valor, str):
        return valor
    return re.sub(r"\(ARRAY\[((?:'[^']*'::character varying(?:, )?)+)\]\)::text\[\]", lambda m: "ARRAY[" + re.sub(r"'[^']*'::character varying", r"(\g<0>)::text", m[1]) + "]", valor)


def inventario(c) -> dict:
    """Filas y huella de cada tabla, y huella de la estructura. Dos bases iguales dan el mismo resultado."""
    for ajuste in ("TimeZone = 'UTC'", "DateStyle = 'ISO'", "bytea_output = 'hex'", "row_security = off"):
        c.execute("SET LOCAL " + ajuste)
    tablas = {}
    for (n,) in c.execute("SELECT tablename FROM pg_tables WHERE schemaname = 'public' ORDER BY 1").fetchall():
        if n not in SIN_FILAS:
            filas, huella = c.execute(sql.SQL("SELECT count(*), md5(coalesce(string_agg(h, '' ORDER BY h COLLATE \"C\"), '')) FROM (SELECT md5(x::text) AS h FROM {} x) y").format(sql.Identifier(n))).fetchone()
            tablas[n] = {"filas": filas, "huella": huella}
    estructura = {n: hashlib.sha256(json.dumps(sorted(json.dumps([_normal(v) for v in f], default=str) for f in c.execute(q).fetchall())).encode()).hexdigest() for n, q in ESTRUCTURA.items()}
    return {"version": c.execute("SELECT version_num FROM alembic_version").fetchone()[0], "tablas": tablas, "estructura": estructura}


def huella_archivo(archivo: Path) -> str:
    with archivo.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def crear(dueno: URL, carpeta: Path) -> Path:
    carpeta.mkdir(parents=True, exist_ok=True)
    archivo = carpeta / f"{dueno.database}-{datetime.now(UTC):%Y%m%dT%H%M%S%fZ}.dump"
    parcial = archivo.with_suffix(".parcial")
    try:
        with conectar(dueno) as c:
            c.isolation_level = psycopg.IsolationLevel.REPEATABLE_READ
            datos = inventario(c)
            # pg_dump lee el mismo instante que el inventario, aunque alguien siga trabajando.
            instante = c.execute("SELECT pg_export_snapshot()").fetchone()[0]
            _ejecutar("pg_dump", dueno, "-d", dueno.database, "-Fc", "--snapshot", instante, "-f", str(parcial), *[f"--exclude-table-data=public.{n}" for n in SIN_FILAS])
        datos |= {"base": dueno.database, "creado": datetime.now(UTC).isoformat(), "sha256": huella_archivo(parcial)}
        archivo.with_suffix(".json").write_text(json.dumps(datos, ensure_ascii=False, indent=1), encoding="utf-8")
        parcial.replace(archivo)
    finally:
        parcial.unlink(missing_ok=True)
    return archivo


def _manifiesto(archivo: Path) -> dict:
    nota = archivo.with_suffix(".json")
    if not archivo.is_file() or not nota.is_file():
        raise ErrorRespaldo("Falta la copia o su archivo .json.")
    datos = json.loads(nota.read_text(encoding="utf-8"))
    if huella_archivo(archivo) != datos["sha256"]:
        raise ErrorRespaldo("La copia está dañada o cambió después de crearse. No se restauró nada.")
    return datos


def _borrar(admin: URL, base: str) -> None:
    with conectar(admin, autocommit=True) as c:
        c.execute(sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(base)))


def restaurar(archivo: Path, base: str, dueno: URL, app: URL) -> dict:
    """Crea `base` y la compara con la copia. Si algo no coincide, borra lo que creó. Devuelve el manifiesto."""
    datos, admin = _manifiesto(archivo), administrador(dueno)
    if not re.fullmatch(r"[a-z][a-z0-9_]{2,62}", base):
        raise ErrorRespaldo("El nombre de la base solo admite minúsculas, números y guion bajo.")
    with conectar(admin, autocommit=True) as c:
        if c.execute("SELECT 1 FROM pg_database WHERE datname = %s", [base]).fetchone():
            raise ErrorRespaldo(f"La base {base} ya existe. Elige otro nombre: nunca se sobrescribe.")
        c.execute(sql.SQL("CREATE DATABASE {} OWNER {} ENCODING 'UTF8' TEMPLATE template0").format(sql.Identifier(base), sql.Identifier(dueno.username)))
    try:
        with conectar(admin, autocommit=True) as c:
            c.execute(sql.SQL("REVOKE ALL ON DATABASE {} FROM PUBLIC").format(sql.Identifier(base)))
            c.execute(sql.SQL("GRANT CONNECT ON DATABASE {} TO {}").format(sql.Identifier(base), sql.Identifier(app.username)))
        _ejecutar("pg_restore", admin, "-d", base, "--exit-on-error", "--single-transaction", str(archivo))
        _comparar(datos, dueno.set(database=base), app.set(database=base))
    except BaseException:
        _borrar(admin, base)
        raise
    return datos


def _comparar(datos: dict, dueno: URL, app: URL) -> None:
    with conectar(dueno) as c:
        real = inventario(c)
        # Una copia de una versión anterior puede no tener todas estas tablas.
        sobran = [n for n in SIN_FILAS if c.execute("SELECT to_regclass(%s) IS NOT NULL", [f"public.{n}"]).fetchone()[0] and c.execute(sql.SQL("SELECT EXISTS (SELECT FROM {})").format(sql.Identifier(n))).fetchone()[0]]
    if sobran:
        raise ErrorRespaldo(f"La copia incluye accesos que no debía guardar: {', '.join(sobran)}.")
    malas = [n for n in sorted(datos["tablas"].keys() | real["tablas"].keys()) if datos["tablas"].get(n) != real["tablas"].get(n)]
    malas += [n for n in ESTRUCTURA if datos["estructura"].get(n) != real["estructura"][n]]
    if malas or datos["version"] != real["version"]:
        raise ErrorRespaldo(f"La restauración no coincide con la copia en: {', '.join(malas) or 'versión'}.")
    # La misma garantía que en uso: con la cuenta de la aplicación y sin organización no se ve ninguna fila.
    with conectar(app) as c:
        if c.execute("SELECT count(*) FROM projects").fetchone()[0]:
            raise ErrorRespaldo("La base restaurada no separa las organizaciones.")


def comprobar(archivo: Path, dueno: URL, app: URL) -> dict:
    """Restaura en una base temporal, compara y la borra."""
    base = f"po_comprobar_{datetime.now(UTC):%Y%m%d%H%M%S%f}"
    datos = restaurar(archivo, base, dueno, app)
    _borrar(administrador(dueno), base)
    return datos


def main() -> int:
    from app.config import obligatorio
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    o = p.add_subparsers(dest="orden", required=True)
    o.add_parser("crear").add_argument("--carpeta", type=Path, default=CARPETA)
    o.add_parser("comprobar").add_argument("archivo", type=Path)
    x = o.add_parser("restaurar")
    x.add_argument("archivo", type=Path)
    x.add_argument("--base", required=True)
    a = p.parse_args()
    dueno, app = make_url(obligatorio("MIGRATION_DATABASE_URL")), make_url(obligatorio("DATABASE_URL"))
    try:
        if a.orden == "crear":
            a.archivo = crear(dueno, a.carpeta)
            print(f"Copia creada: {a.archivo.name}, {a.archivo.stat().st_size / 1024:,.0f} KB.")
        datos = restaurar(a.archivo, a.base, dueno, app) if a.orden == "restaurar" else comprobar(a.archivo, dueno, app)
    except (ErrorRespaldo, psycopg.Error, OSError) as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 1
    print(f"Restauración comprobada: {len(datos['tablas'])} tablas y {sum(x['filas'] for x in datos['tablas'].values()):,} filas iguales, versión {datos['version']}.")
    print(f"La base {a.base} está lista. Para usarla, cambia el nombre de la base en backend/.env y reinicia la API." if a.orden == "restaurar" else "La base temporal se borró.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
