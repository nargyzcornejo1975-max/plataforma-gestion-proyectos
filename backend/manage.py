"""Tareas de administración. Uso: python manage.py importar [--simular] | crear-usuario CORREO NOMBRE [--rol ROL]"""
import argparse
import getpass
import hashlib
import sys
from pathlib import Path

from sqlalchemy import func, select

from adapters.projector_pilot import adaptador
from app import tables as t
from app.config import obligatorio
from app.cuentas import ROLES, asegurar_organizacion, crear_usuario
from app.db import fijar_organizacion, transaccion
from app.importador import aplicar, planificar


def trabajo_propio(c) -> int:
    """Decisiones y movimientos hechos en la plataforma. Volver a importar los devolvería a lo que dice el archivo."""
    return sum(c.scalar(select(func.count()).select_from(tabla).where(columna.is_not(None))) for tabla, columna in [
        (t.state_events, t.state_events.c.actor_id), (t.assessments, t.assessments.c.assessed_by), (t.approvals, t.approvals.c.approved_by),
        (t.assignments, t.assignments.c.created_by), (t.assignments, t.assignments.c.cancelled_by), (t.stock_movements, t.stock_movements.c.user_id),
        (t.asset_replacements, t.asset_replacements.c.user_id)]) + c.scalar(select(func.count()).select_from(t.audit_log).where(t.audit_log.c.action == "visita_realizada"))


def importar(organizacion: str, libro: str, simular: bool, sobrescribir: bool) -> int:
    cargas, avisos = adaptador.traducir(adaptador.leer(libro))
    with transaccion() as c:
        org = asegurar_organizacion(c, organizacion)
        fijar_organizacion(c, org)
        plan = planificar(c, org, adaptador.ORIGEN, cargas, avisos)
        print(f"{'Entidad':<26}{'Altas':>8}{'Cambios':>9}{'Iguales':>9}")
        for e, n in plan.conteos.items():
            print(f"{e:<26}{n['altas']:>8}{n['cambios']:>9}{n['iguales']:>9}")
        print("\n".join([f"Aviso: {a}" for a in plan.avisos] + [f"ERROR: {e}" for e in plan.errores[:50]]) or "Sin avisos ni errores.")
        propios = trabajo_propio(c)
        if propios and not simular and not sobrescribir and any(n["cambios"] for n in plan.conteos.values()):
            c.rollback()
            print(f"Hay {propios} movimientos o decisiones hechos en la plataforma y esta importación los revertiría.\nNo se escribió nada. Si es lo que quieres, repite con --sobrescribir.")
            return 1
        if plan.errores or simular:
            c.rollback()
            print("No se escribió nada.")
            return 1 if plan.errores else 0
        aplicar(c, org, adaptador.ORIGEN, hashlib.sha256(Path(libro).read_bytes()).hexdigest(), plan)
    print("Importación aplicada.")
    return 0


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--organizacion", default="Organización piloto")
    s = p.add_subparsers(dest="orden", required=True)
    i = s.add_parser("importar")
    i.add_argument("libro", nargs="?")
    i.add_argument("--simular", action="store_true")
    i.add_argument("--sobrescribir", action="store_true")
    u = s.add_parser("crear-usuario")
    u.add_argument("correo")
    u.add_argument("nombre")
    u.add_argument("--rol", choices=ROLES, default="Administración")
    a = p.parse_args()
    if a.orden == "importar":
        return importar(a.organizacion, a.libro or obligatorio("LIBRO_XLSX"), a.simular, a.sobrescribir)
    # La contraseña se pide aquí: nunca como argumento, porque quedaría en el historial de la consola.
    clave = getpass.getpass("Contraseña: ") if sys.stdin.isatty() else sys.stdin.readline().rstrip("\n")
    with transaccion() as c:
        crear_usuario(c, asegurar_organizacion(c, a.organizacion), a.correo, a.nombre, clave, a.rol)
    print("Usuario creado.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
