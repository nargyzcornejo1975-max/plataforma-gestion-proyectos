"""Errores que la persona puede corregir. `campos` permite señalar cada dato en el formulario."""


class ErrorDatos(Exception):
    def __init__(self, campos: dict[str, str]):
        self.campos = campos
        self.detalle = " ".join(dict.fromkeys(campos.values()))


# Restricciones únicas de la base. La base decide; comprobarlo antes en código fallaría con dos peticiones a la vez.
REPETIDOS = {
    "uq_assets_organization_id_serial": ("serie", "Ya existe un activo con esa serie."),
    "uq_assets_organization_id_code": ("clave", "Ya existe un activo con esa clave."),
    "uq_projects_organization_id_code": ("clave", "Ya existe un proyecto con esa clave."),
    "ex_assignments_solape": ("persona", "Esa persona ya tiene otra visita en ese horario."),
    "uq_stock_reservations_activa": ("material", "Esta orden ya tiene una reserva de ese material."),
    "uq_evidence_files_organization_id_evidence_id": ("archivo", "Esa evidencia ya tiene un archivo."),
    "uq_work_orders_abierta": ("activo", "Este activo ya tiene una orden abierta."),
    "uq_templates_organization_id_code": ("nombre", "Ya existe una plantilla con ese nombre."),
    "uq_template_versions_borrador": ("version", "Esta plantilla ya tiene un borrador."),
}
