"""Una organización no puede leer ni escribir datos de otra: ni por la API ni con SQL directo."""
import pytest
from sqlalchemy import func, insert, select, text, update
from sqlalchemy.exc import DBAPIError

from app import tables as t
from app.db import transaccion
from conftest import entrar

P = "/api/v1/projects"


def test_objetos_ajenos_no_existen(ana, beto):
    recursos = ["summary", "phases", "orders", "orders/OT-00001", "assets/PRJ-MX-00001", "locations"]
    for r in recursos:
        assert ana.get(f"{P}/PRG-2027/{r}").status_code == 200, r
        assert beto.get(f"{P}/PRG-2027/{r}").status_code == 404, r
    for r in ["summary", "phases", "orders", "orders/SW-OT-1"]:
        assert beto.get(f"{P}/SW-1/{r}").status_code == 200, r
        assert ana.get(f"{P}/SW-1/{r}").status_code == 404, r
    # Proyecto propio con un objeto ajeno, y objeto propio de otro proyecto.
    assert beto.get(f"{P}/SW-1/orders/OT-00001").status_code == 404
    assert beto.get(f"{P}/SW-2/orders/SW-OT-1").status_code == 404
    assert [p["id"] for p in beto.get(P).json()["items"]] == ["SW-1", "SW-2"]


def test_permisos_por_rol_y_por_proyecto(orgs):
    consulta = entrar("consulta@example.test")
    assert [p["id"] for p in consulta.get(P).json()["items"]] == ["SW-1"]
    assert consulta.get(f"{P}/SW-2/summary").status_code == 404
    nadie = entrar("nadie@example.test")
    assert nadie.get(P).status_code == 403
    assert nadie.get(f"{P}/SW-1/summary").status_code == 403


@pytest.mark.parametrize("tabla", t.NEGOCIO)
def test_rls_en_cada_tabla(orgs, tabla):
    tb = t.meta.tables[tabla]
    contar = select(func.count()).select_from(tb)
    with transaccion() as c:
        assert c.scalar(contar) == 0
    for propia, ajena in [("a", "b"), ("b", "a")]:
        with transaccion(orgs[propia]) as c:
            assert c.scalar(contar.where(tb.c.organization_id == orgs[ajena])) == 0


def test_no_se_puede_escribir_en_otra_organizacion(orgs):
    with transaccion(orgs["b"]) as c:
        # Un UPDATE sin filtro solo alcanza las filas propias.
        assert c.execute(update(t.risks).values(status="Abierto")).rowcount == 1
        assert c.execute(t.assets.delete()).rowcount == 0
    with pytest.raises(DBAPIError, match="row-level security"), transaccion(orgs["b"]) as c:
        c.execute(insert(t.partners).values(organization_id=orgs["a"], code="X", name="X"))


def test_no_se_puede_enlazar_un_objeto_ajeno(orgs):
    with transaccion(orgs["a"]) as c:
        proyecto_a = c.scalar(select(t.projects.c.id))
    with pytest.raises(DBAPIError, match="foreign key"), transaccion(orgs["b"]) as c:
        c.execute(update(t.risks).values(project_id=proyecto_a))


def test_el_historial_no_se_edita_ni_se_borra(orgs):
    for tabla in t.SOLO_AGREGAR:
        for orden in (f"DELETE FROM {tabla}", f"UPDATE {tabla} SET created_at = now()"):
            with pytest.raises(DBAPIError, match="permission denied"), transaccion(orgs["a"]) as c:
                c.execute(text(orden))


def test_la_base_impide_agendas_solapadas(orgs):
    s = t.assignments
    with pytest.raises(DBAPIError, match="ex_assignments_solape"), transaccion(orgs["a"]) as c:
        v = dict(c.execute(select(s).limit(1)).mappings().one())
        v.pop("id"), v.pop("created_at")
        c.execute(insert(s).values(**v | {"code": "SOLAPE"}))
