"""B-24: la copia se restaura en una base limpia y es igual al original."""
import json

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

import respaldo
from app.config import obligatorio
from conftest import DUENO

dueno, app = make_url(DUENO), make_url(obligatorio("TEST_DATABASE_URL"))


def bases():
    with respaldo.conectar(respaldo.administrador(dueno)) as c:
        return {x for (x,) in c.execute("SELECT datname FROM pg_database")}


@pytest.fixture(scope="module")
def copia(orgs, ana, tmp_path_factory):  # `ana` deja una sesión abierta, que no debe viajar.
    return respaldo.crear(dueno, tmp_path_factory.mktemp("copias"))


def test_la_restauracion_es_igual_y_no_deja_rastro(copia):
    antes = bases()
    datos = respaldo.comprobar(copia, dueno, app)
    assert datos["tablas"]["assets"]["filas"] >= 1250 and not set(respaldo.SIN_FILAS) & set(datos["tablas"])
    assert bases() == antes and sorted(x.suffix for x in copia.parent.iterdir()) == [".dump", ".json"]


def test_la_base_restaurada_sirve_a_la_aplicacion(copia, orgs):
    base = "po_prueba_restaurada"
    motor = create_engine(app.set(database=base))
    try:
        respaldo.restaurar(copia, base, dueno, app)
        with motor.begin() as c:
            assert c.scalar(text("SELECT count(*) FROM assets")) == 0 and c.scalar(text("SELECT count(*) FROM sessions")) == 0
            c.execute(text("SELECT set_config('app.org_id', :o, true)"), {"o": str(orgs["a"])})
            assert c.scalar(text("SELECT count(*) FROM assets")) >= 1250
        with pytest.raises(Exception, match="permission denied"), motor.begin() as c:
            c.execute(text("DELETE FROM audit_log"))
        with pytest.raises(respaldo.ErrorRespaldo, match="ya existe"):
            respaldo.restaurar(copia, base, dueno, app)
        assert base in bases()
    finally:
        motor.dispose()
        respaldo._borrar(respaldo.administrador(dueno), base)


def test_detecta_una_copia_danada_o_distinta(copia, tmp_path):
    antes, mala, nota = bases(), tmp_path / "mala.dump", json.loads(copia.with_suffix(".json").read_text(encoding="utf-8"))
    contenido = bytearray(copia.read_bytes())
    contenido[len(contenido) // 2] ^= 255
    mala.write_bytes(contenido)
    mala.with_suffix(".json").write_text(json.dumps(nota), encoding="utf-8")
    with pytest.raises(respaldo.ErrorRespaldo, match="dañada"):
        respaldo.comprobar(mala, dueno, app)
    mala.write_bytes(copia.read_bytes())
    for cambio in (lambda n: n["tablas"]["projects"].update(huella="otra"), lambda n: n["estructura"].update({"políticas": "otra"})):
        otra = json.loads(json.dumps(nota))
        cambio(otra)
        mala.with_suffix(".json").write_text(json.dumps(otra), encoding="utf-8")
        with pytest.raises(respaldo.ErrorRespaldo, match="no coincide"):
            respaldo.comprobar(mala, dueno, app)
    assert bases() == antes


def test_admite_una_base_sin_una_tabla_posterior(copia, monkeypatch):
    monkeypatch.setattr(respaldo, "SIN_FILAS", [*respaldo.SIN_FILAS, "tabla_de_otra_version"])
    assert respaldo.comprobar(copia, dueno, app)["version"]


def test_solo_iguala_la_escritura_equivalente():
    a = "CHECK (((x)::text = ANY ((ARRAY['a'::character varying, 'b'::character varying])::text[])))"
    b = "CHECK (((x)::text = ANY (ARRAY[('a'::character varying)::text, ('b'::character varying)::text])))"
    assert respaldo._normal(a) == respaldo._normal(b) == b
    assert respaldo._normal(a.replace("'b'", "'c'")) != b


def test_un_fallo_no_deja_una_copia_a_medias(tmp_path, monkeypatch, orgs):
    def falla(*_):
        raise respaldo.ErrorRespaldo("sin espacio")
    monkeypatch.setattr(respaldo, "_ejecutar", falla)
    with pytest.raises(respaldo.ErrorRespaldo):
        respaldo.crear(dueno, tmp_path)
    assert list(tmp_path.iterdir()) == []
