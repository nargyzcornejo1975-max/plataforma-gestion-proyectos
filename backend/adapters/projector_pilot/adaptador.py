"""Traduce el libro del piloto al modelo general. Es el único código que conoce sus tablas y su vocabulario."""
import json
from datetime import datetime
from itertools import pairwise
from pathlib import Path
from zoneinfo import ZoneInfo

from openpyxl import load_workbook

from app import tables as t
from app.importador import Carga, Ref
from app.plantillas import Config, vigencia

ORIGEN = "piloto-proyectores"
PLANTILLA = json.loads((Path(__file__).parent / "plantilla.json").read_text(encoding="utf-8"))
NO_SON_DATOS = {"Diccionario", "Validacion", "START_HERE"}


def leer(ruta) -> dict[str, list[dict]]:
    libro = load_workbook(ruta, data_only=True)
    tablas = {}
    for hoja in libro:
        for nombre, rango in hoja.tables.items():
            encabezado, *filas = [[c.value for c in f] for f in hoja[rango]]
            tablas[nombre.removeprefix("T_")] = [dict(zip(encabezado, f, strict=True)) for f in filas]
    return tablas


def _dia(v):
    return v.date() if isinstance(v, datetime) else v


def _si(v):
    return v == "Sí"


def traducir(T: dict) -> tuple[list[Carga], list[str]]:
    """Devuelve las cargas en orden de dependencia y los avisos. No corrige ningún dato del origen."""
    config = Config.model_validate(PLANTILLA["config"])
    ix = lambda n, k: {r[k]: r for r in T[n]}
    ciudades, cines, ordenes, alcances, fases = ix("Ciudades", "ciudad_id"), ix("Cines", "cine_id"), ix("Ordenes", "orden_id"), ix("Proyecto_activos", "alcance_id"), ix("Fases", "fase_id")
    proyectores, salas = ix("Proyectores", "proyector_id"), ix("Salas", "sala_id")
    version, codigo = Ref("plantilla.version", "1"), PLANTILLA["codigo"]
    cargas = []

    def carga(entidad, tabla, clave, fn, filas=None, inmutable=False):
        filas = T[entidad] if filas is None else filas
        cargas.append(Carga(entidad, tabla, [(str(clave(r)) if callable(clave) else r[clave], fn(r)) for r in filas], inmutable))

    # Plantilla: una versión publicada no se edita.
    carga("plantilla", t.templates, lambda r: codigo, lambda r: {"code": codigo, "name": PLANTILLA["nombre"]}, [0])
    carga("plantilla.version", t.template_versions, lambda r: 1, lambda r: {"template_id": Ref("plantilla", codigo), "version": 1, "status": "published", "config": PLANTILLA["config"]}, [0], True)
    campos = [(e, i, f) for e, fs in PLANTILLA["campos"].items() for i, f in enumerate(fs, 1)]
    carga("plantilla.campo", t.field_definitions, lambda r: f"{r[0]}.{r[2][0]}", lambda r: {
        "template_version_id": version, "entity": r[0], "position": r[1], "key": r[2][0], "label": r[2][1], "source": r[2][2], "data_type": r[2][3], "required": r[2][4]}, campos, True)
    flujos = list(dict.fromkeys(f["flujo"] for f in T["Fases"]))
    carga("plantilla.flujo", t.workflows, lambda r: r, lambda r: {"template_version_id": version, "name": r, "position": flujos.index(r) + 1, "asset_status": PLANTILLA["estado_por_flujo"][r], "replaces_asset": r in PLANTILLA["flujos_que_sustituyen"]}, flujos, True)
    carga("Fases", t.workflow_states, "fase_id", lambda r: {
        "workflow_id": Ref("plantilla.flujo", r["flujo"]), "code": r["fase_id"], "name": r["nombre"], "position": r["secuencia"], "progress_on_close": r["avance_al_cerrar"],
        "requires_authorization": r["fase_id"] in PLANTILLA["fases_con_autorizacion"]}, inmutable=True)
    # El origen solo trae la secuencia: cada fase avanza a la siguiente de su flujo.
    pasos = [(a["fase_id"], b["fase_id"]) for f in flujos for a, b in pairwise(sorted((x for x in T["Fases"] if x["flujo"] == f), key=lambda x: x["secuencia"]))]
    carga("plantilla.transicion", t.workflow_transitions, lambda r: "-".join(r), lambda r: {"from_state_id": Ref("Fases", r[0]), "to_state_id": Ref("Fases", r[1])}, pasos, True)

    # Catálogos y ubicaciones: cuatro tablas del libro, un solo árbol.
    carga("Cadenas", t.partners, "cadena_id", lambda r: {"code": r["cadena_id"], "name": r["nombre"]})
    carga("Paises", t.locations, "pais_id", lambda r: {"code": r["pais_id"], "level": "pais", "name": r["nombre"], "label": r["nombre"], "attributes": {"moneda": r["moneda"], "idioma": r["idioma"]}})
    carga("Ciudades", t.locations, "ciudad_id", lambda r: {
        "code": r["ciudad_id"], "level": "ciudad", "name": r["ciudad"], "label": r["ciudad"], "parent_id": Ref("Paises", r["pais_id"]), "latitude": r["lat_ref"], "longitude": r["lon_ref"],
        "timezone": r["zona_horaria"], "attributes": {"region": r["region"]}})
    carga("Cines", t.locations, "cine_id", lambda r: {
        "code": r["cine_id"], "level": "sitio", "name": r["nombre"], "label": "Sitio " + r["cine_id"][-3:], "parent_id": Ref("Ciudades", r["ciudad_id"]), "partner_id": Ref("Cadenas", r["cadena_id"]),
        "latitude": r["lat_demo"], "longitude": r["lon_demo"], "attributes": {"direccion": r["direccion_demo"], "ventana_servicio": r["ventana_servicio"], "contacto": r["contacto_rol"]}})
    carga("Salas", t.locations, "sala_id", lambda r: {
        "code": r["sala_id"], "level": "sala", "name": f"Sala {r['numero_sala']}", "label": f"Sala {r['numero_sala']}", "parent_id": Ref("Cines", r["cine_id"]), "attributes": {"numero": r["numero_sala"], "capacidad": r["capacidad"]}})
    carga("Refacciones", t.stock_items, "refaccion_id", lambda r: {"code": r["refaccion_id"], "name": r["descripcion"], "category": r["categoria"], "unit_cost": r["costo_unit_mxn"], "currency": "MXN"})
    tipo = {"codigo": PLANTILLA["tipo_activo"], "nombre": PLANTILLA["config"]["tipo_activo"]}
    carga("plantilla.tipo", t.asset_types, lambda r: tipo["codigo"], lambda r: {"code": tipo["codigo"], "name": tipo["nombre"]}, [0])
    carga("Modelos", t.asset_models, "modelo_id", lambda r: {
        "code": r["modelo_id"], "manufacturer": r["fabricante_demo"], "name": r["modelo"], "asset_type_id": Ref("plantilla.tipo", tipo["codigo"]),
        "stock_item_id": Ref("Refacciones", r["kit_id"]) if r["kit_id"] else None, "attributes": {"tecnologia_origen": r["tecnologia_origen"], "compatibilidad": r["compatibilidad_demo"]}})
    carga("Compatibilidad", t.assessment_rules, "regla_id", lambda r: {
        "code": r["regla_id"], "asset_model_id": Ref("Modelos", r["modelo_id"]), "result": r["resultado_demo"], "source": r["fuente"], "fictional": True, "decision": PLANTILLA["decision_por_resultado"].get(r["resultado_demo"]),
        "conditions": [{"campo": "firmware", "minimo": r["firmware_min_demo"]}] if r["firmware_min_demo"] not in (None, "N/A") else [], "requires_inspection": _si(r["requiere_inspeccion"]),
        "attributes": {"firmware_minimo": r["firmware_min_demo"], "requiere_inspeccion": _si(r["requiere_inspeccion"])}})
    carga("Proyectores", t.assets, "proyector_id", lambda r: {
        "code": r["proyector_id"], "serial": r["serie_demo"], "installed_on": _dia(r["fecha_instalacion"]), "asset_model_id": Ref("Modelos", r["modelo_id"]), "location_id": Ref("Salas", r["sala_id"]),
        "attributes": {"horas": r["horas_operacion"], "firmware": r["firmware_demo"], "condicion": r["condicion"]}})
    carga("Garantias", t.warranties, "garantia_id", lambda r: {
        "asset_id": Ref("Proyectores", r["proyector_id"]), "starts_on": _dia(r["fecha_inicio"]), "ends_on": _dia(r["fecha_fin"]), "coverage": r["cobertura"], "authorization": r["autoriza_intervencion"], "reference": r["folio_demo"]})

    # Proyecto
    corte = _dia(T["Proyectos"][0]["fecha_corte"])
    carga("Proyectos", t.projects, "proyecto_id", lambda r: {
        "code": r["proyecto_id"], "name": r["nombre"], "starts_on": _dia(r["fecha_inicio"]), "ends_on": _dia(r["fecha_fin"]), "cutoff_on": _dia(r["fecha_corte"]), "currency_label": r["moneda_reporte"],
        "template_version_id": version, "modules": PLANTILLA["config"]["modulos"], "origin_note": "Datos ficticios del piloto, importados del Excel."})
    carga("Proyecto_activos", t.project_assets, "alcance_id", lambda r: {
        "code": r["alcance_id"], "project_id": Ref("Proyectos", r["proyecto_id"]), "asset_id": Ref("Proyectores", r["proyector_id"]), "state_id": Ref("Fases", r["fase_actual_id"]),
        "status": r["estado"], "priority": r["prioridad"], "target_on": _dia(r["fecha_objetivo"])})
    carga("Diagnosticos", t.assessments, "diagnostico_id", lambda r: {
        "code": r["diagnostico_id"], "asset_id": Ref("Proyectores", r["proyector_id"]), "rule_id": Ref("Compatibilidad", r["regla_id"]), "assessed_on": _dia(r["fecha_diagnostico"]), "decision": r["decision"], "reason": r["motivo"]})
    carga("Diagnosticos.aprobacion", t.approvals, "diagnostico_id", lambda r: {"assessment_id": Ref("Diagnosticos", r["diagnostico_id"]), "status": r["aprobacion"], "approver_role": r["validador_rol"], "approved": True if r["aprobacion"].startswith("Aprobad") else None}, T["Diagnosticos"])
    carga("Ordenes", t.work_orders, "orden_id", lambda r: {
        "code": r["orden_id"], "project_id": Ref("Proyectos", alcances[r["alcance_id"]]["proyecto_id"]), "project_asset_id": Ref("Proyecto_activos", r["alcance_id"]), "assessment_id": Ref("Diagnosticos", r["diagnostico_id"]),
        "workflow_id": Ref("plantilla.flujo", fases[r["fase_actual_id"]]["flujo"]), "state_id": Ref("Fases", r["fase_actual_id"]), "status": r["estado_orden"], "opened_on": _dia(r["fecha_apertura"]),
        "scheduled_on": _dia(r["fecha_programada"]), "closed_on": _dia(r["fecha_cierre"]), "estimated_hours": r["duracion_estimada_h"], "actual_hours": r["duracion_real_h"], "closing_evidence": r["evidencia_cierre"]})
    carga("Fases_hist", t.state_events, "evento_id", lambda r: {
        "code": r["evento_id"], "work_order_id": Ref("Ordenes", r["orden_id"]), "state_id": Ref("Fases", r["fase_id"]), "status": r["estado_fase"], "occurred_on": _dia(r["fecha_evento"]), "actor_role": r["responsable_rol"]}, inmutable=True)
    carga("Evidencias", t.evidence, "evidencia_id", lambda r: {
        "code": r["evidencia_id"], "work_order_id": Ref("Ordenes", r["orden_id"]), "kind": r["tipo"], "registered_on": _dia(r["fecha_registro"]), "reference": r["referencia_demo"], "has_file": False})

    # Personal y agenda
    carga("Tecnicos", t.people, "tecnico_id", lambda r: {
        "code": r["tecnico_id"], "name": r["nombre_demo"], "base_location_id": Ref("Ciudades", r["ciudad_base_id"]), "level": r["nivel"], "active": _si(r["activo"]), "max_hours_day": r["horas_max_dia"]})
    carga("Certificaciones", t.person_skills, "certificacion_id", lambda r: {"person_id": Ref("Tecnicos", r["tecnico_id"]), "skill": r["competencia"], "valid_until": _dia(r["vigencia_hasta"])})

    def zona(r):
        cine = salas[proyectores[alcances[ordenes[r["orden_id"]]["alcance_id"]]["proyector_id"]]["sala_id"]]["cine_id"]
        return ciudades[cines[cine]["ciudad_id"]]["zona_horaria"]

    carga("Asignaciones", t.assignments, "asignacion_id", lambda r: {
        "code": r["asignacion_id"], "work_order_id": Ref("Ordenes", r["orden_id"]), "person_id": Ref("Tecnicos", r["tecnico_id"]), "timezone": zona(r), "status": r["estado"],
        "starts_at": datetime.combine(r["fecha_visita"], r["hora_inicio"], ZoneInfo(zona(r))), "ends_at": datetime.combine(r["fecha_visita"], r["hora_fin"], ZoneInfo(zona(r)))})
    carga("Rutas", t.routes, "ruta_id", lambda r: {
        "code": r["ruta_id"], "person_id": Ref("Tecnicos", r["tecnico_id"]), "location_id": Ref("Ciudades", r["ciudad_id"]), "travel_on": _dia(r["fecha"]), "status": r["estado"],
        "estimated_km": r["km_estimados_demo"], "estimated_minutes": r["traslado_min_demo"], "method_note": r["metodo"]})
    carga("Paradas_ruta", t.route_stops, "parada_id", lambda r: {"route_id": Ref("Rutas", r["ruta_id"]), "work_order_id": Ref("Ordenes", r["orden_id"]), "location_id": Ref("Cines", r["cine_id"]), "position": r["secuencia"]})

    # Existencias, dinero y riesgos
    carga("Inventarios", t.stock_levels, "inventario_id", lambda r: {
        "location_id": Ref("Paises", r["pais_id"]), "stock_item_id": Ref("Refacciones", r["refaccion_id"]), "on_hand": r["stock_fisico"], "reserved": r["reservado"], "as_of": _dia(r["fecha_corte"])})
    carga("Presupuestos", t.budgets, "presupuesto_id", lambda r: {
        "project_id": Ref("Proyectos", r["proyecto_id"]), "location_id": Ref("Paises", r["pais_id"]), "amount": r["presupuesto_mxn"], "currency": "MXN", "based_on": _dia(r["fecha_base"])})
    carga("Costos", t.cost_entries, "costo_id", lambda r: {
        "project_id": Ref("Proyectos", alcances[ordenes[r["orden_id"]]["alcance_id"]]["proyecto_id"]), "work_order_id": Ref("Ordenes", r["orden_id"]), "location_id": Ref("Paises", r["pais_id"]),
        "concept": r["concepto"], "estimated": r["estimado_mxn"], "actual": r["real_mxn"], "currency": "MXN", "as_of": _dia(r["fecha_corte"])})
    carga("Riesgos", t.risks, "riesgo_id", lambda r: {
        "code": r["riesgo_id"], "project_id": Ref("Proyectos", r["proyecto_id"]), "location_id": Ref("Paises", r["pais_id"]), "title": r["riesgo"], "probability": r["probabilidad"], "impact": r["impacto"],
        "mitigation": r["mitigacion"], "owner_role": r["responsable_rol"], "status": r["estado"]})

    # Valores que el sistema calcula y el libro también trae: se comparan, no se corrigen.
    avisos = [f"Garantías {r['garantia_id']}: el libro dice «{r['estado_corte']}» y las fechas dan «{v}»." for r in T["Garantias"]
              if (v := vigencia(_dia(r["fecha_fin"]), corte, config.dias_por_vencer)) != r["estado_corte"]]
    avisos += [f"Inventarios {r['inventario_id']}: disponible {r['disponible']} no es físico menos reservado." for r in T["Inventarios"] if r["stock_fisico"] - r["reservado"] != r["disponible"]]
    if faltan := set(T) - NO_SON_DATOS - {c.entidad for c in cargas}:
        avisos.append(f"Tablas del libro sin destino: {', '.join(sorted(faltan))}.")
    return cargas, avisos
