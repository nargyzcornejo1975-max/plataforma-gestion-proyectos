"""Motor de importación genérico. No sabe de qué sector son los datos: recibe tablas ya traducidas por un adaptador.

1. Planifica sin escribir: resuelve referencias, valida y calcula altas, cambios y filas iguales.
2. Si hay errores o es una simulación, termina ahí.
3. Aplica todo en la transacción del llamador: entra completo o no entra nada.
"""
import uuid
from collections import Counter
from dataclasses import dataclass, field
from decimal import Decimal
from typing import NamedTuple

from sqlalchemy import Connection, Numeric, Table, bindparam, insert, select, update

from .tables import audit_log, external_refs, import_runs


class Ref(NamedTuple):
    """Referencia a una fila de otra entidad por su identificador externo."""
    entidad: str
    externo: str


@dataclass
class Carga:
    entidad: str  # Nombre en el origen; identifica la fila junto con su ID externo.
    tabla: Table
    filas: list[tuple[str, dict]]
    inmutable: bool = False  # Una fila ya importada no puede cambiar (historial, versión publicada).


@dataclass
class Plan:
    errores: list[str] = field(default_factory=list)
    avisos: list[str] = field(default_factory=list)
    conteos: dict[str, dict[str, int]] = field(default_factory=dict)
    altas: list[tuple[Table, list[dict]]] = field(default_factory=list)
    cambios: list[tuple[Table, list[dict]]] = field(default_factory=list)
    refs: list[dict] = field(default_factory=list)

    def informe(self) -> dict:
        return {"errores": self.errores, "avisos": self.avisos, "conteos": self.conteos}


def _normal(columna, valor):
    if valor is not None and isinstance(columna.type, Numeric):
        return Decimal(str(valor)).quantize(Decimal(1).scaleb(-columna.type.scale))
    return valor


def planificar(c: Connection, organizacion_id, origen: str, cargas: list[Carga], avisos=()) -> Plan:
    plan = Plan(avisos=list(avisos))
    previos = {(r.entity, r.external_id): r.record_id for r in c.execute(select(external_refs).where(external_refs.c.organization_id == organizacion_id, external_refs.c.source == origen))}
    ids: dict[tuple[str, str], uuid.UUID] = {}
    for carga in cargas:
        tabla, conteo = carga.tabla, Counter(altas=0, cambios=0, iguales=0)
        obligatorias = [k.name for k in tabla.c if not k.nullable and k.server_default is None and k.default is None and k.name != "organization_id"]
        hay_previos = any(e == carga.entidad for e, _ in previos)
        actuales = {r["id"]: r for r in c.execute(select(tabla).where(tabla.c.organization_id == organizacion_id)).mappings()} if hay_previos else {}
        altas, cambios, vistos = [], [], set()
        for externo, datos in carga.filas:
            clave, sitio = (carga.entidad, externo), f"{carga.entidad} {externo}"
            if not externo or externo in vistos:
                plan.errores.append(f"{sitio}: identificador vacío o repetido.")
                continue
            vistos.add(externo)
            fila = {}
            for k, v in datos.items():
                if isinstance(v, Ref):
                    if v not in ids:
                        plan.errores.append(f"{sitio}: {k} apunta a {v.entidad} {v.externo}, que no existe.")
                        continue
                    v = ids[v]
                fila[k] = _normal(tabla.c[k], v)
            plan.errores += [f"{sitio}: falta {k}." for k in obligatorias if fila.get(k) is None and not isinstance(datos.get(k), Ref)]
            ids[clave] = previos.get(clave) or uuid.uuid4()
            actual = actuales.get(ids[clave])
            if actual is None:
                if clave in previos:
                    plan.errores.append(f"{sitio}: se importó antes, pero su registro ya no existe.")
                altas.append({"id": ids[clave], "organization_id": organizacion_id, **fila})
                plan.refs.append({"organization_id": organizacion_id, "source": origen, "entity": carga.entidad, "external_id": externo, "record_id": ids[clave]})
                conteo["altas"] += 1
            elif distintos := [k for k, v in fila.items() if actual[k] != v]:
                if carga.inmutable:
                    plan.errores.append(f"{sitio}: no se puede cambiar {', '.join(distintos)} en un registro cerrado.")
                cambios.append({"_id": ids[clave], **fila})
                conteo["cambios"] += 1
            else:
                conteo["iguales"] += 1
        if ausentes := sum(1 for e, x in previos if e == carga.entidad and x not in vistos):
            plan.avisos.append(f"{carga.entidad}: {ausentes} registros importados antes no están en el archivo. No se borran.")
        plan.conteos[carga.entidad] = dict(conteo)
        plan.altas.append((tabla, altas))
        plan.cambios.append((tabla, cambios))
    return plan


def aplicar(c: Connection, organizacion_id, origen: str, sha256: str, plan: Plan, usuario_id=None) -> None:
    if plan.errores:
        raise ValueError("El plan tiene errores; no se aplica.")
    for (tabla, altas), (_, cambios) in zip(plan.altas, plan.cambios, strict=True):
        if altas:
            c.execute(insert(tabla), altas)
        if cambios:
            c.execute(update(tabla).where(tabla.c.id == bindparam("_id"), tabla.c.organization_id == organizacion_id), cambios)
    if plan.refs:
        c.execute(insert(external_refs), plan.refs)
    c.execute(insert(import_runs), {"organization_id": organizacion_id, "source": origen, "file_sha256": sha256, "user_id": usuario_id, "report": plan.informe()})
    c.execute(insert(audit_log), {"organization_id": organizacion_id, "user_id": usuario_id, "action": "importacion", "detail": {"origen": origen, "archivo": sha256}})
