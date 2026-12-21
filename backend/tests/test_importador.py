import copy
import re
from pathlib import Path

from sqlalchemy import func, select

from adapters.projector_pilot import adaptador
from app import tables as t
from app.db import transaccion
from app.importador import planificar


def plan_con(orgs, libro, cambio=lambda T: None):
    T = copy.deepcopy(libro)
    cambio(T)
    cargas, avisos = adaptador.traducir(T)
    with transaccion(orgs["a"]) as c:
        return planificar(c, orgs["a"], adaptador.ORIGEN, cargas, avisos)


def test_las_26_tablas_tienen_los_mismos_registros(orgs, libro):
    with transaccion(orgs["a"]) as c:
        cargados = dict(c.execute(select(t.external_refs.c.entity, func.count()).group_by(t.external_refs.c.entity)).all())
    esperados = {k: len(v) for k, v in libro.items() if k not in adaptador.NO_SON_DATOS}
    assert len(esperados) == 26
    assert {k: cargados.get(k) for k in esperados} == esperados


def test_repetir_la_carga_no_cambia_nada(orgs, libro):
    p = plan_con(orgs, libro)
    assert p.errores == p.avisos == []
    assert sum(n["altas"] + n["cambios"] for n in p.conteos.values()) == 0


def test_un_cambio_se_detecta_y_un_ausente_no_se_borra(orgs, libro):
    def cambio(T):
        T["Riesgos"][0]["estado"] = "Cerrado"
        T["Riesgos"].pop()
    p = plan_con(orgs, libro, cambio)
    assert p.conteos["Riesgos"] == {"altas": 0, "cambios": 1, "iguales": len(libro["Riesgos"]) - 2}
    assert any("Riesgos: 1 registros" in a for a in p.avisos)


def test_errores_de_datos(orgs, libro):
    def cambio(T):
        T["Proyectores"][0]["modelo_id"] = "MOD-99"
        T["Cadenas"].append(dict(T["Cadenas"][0]))
        T["Riesgos"][0]["riesgo"] = None
        T["Fases_hist"][0]["estado_fase"] = "Alterada"
    errores = "\n".join(plan_con(orgs, libro, cambio).errores)
    for esperado in ["MOD-99, que no existe", "repetido", "falta title", "registro cerrado"]:
        assert esperado in errores


def test_las_discrepancias_se_reportan_sin_corregir(orgs, libro):
    def cambio(T):
        T["Inventarios"][0]["disponible"] += 1
        next(g for g in T["Garantias"] if g["estado_corte"] == "Vencida")["estado_corte"] = "Vigente"
    assert len(plan_con(orgs, libro, cambio).avisos) == 2


def test_el_nucleo_no_menciona_el_sector():
    raiz = Path(__file__).parent.parent
    archivos = [*raiz.glob("app/**/*.py"), *raiz.glob("migrations/**/*.py"), *(raiz.parent / "frontend/src").rglob("*.ts*")]
    assert len(archivos) > 15
    for a in archivos:
        assert not re.search(r"\b(cine|cinema|sala|proyector|projector)(s|es)?\b", a.read_text(encoding="utf-8"), re.I), a.name
