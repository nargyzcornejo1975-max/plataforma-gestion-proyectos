"""Esquema general. Ninguna tabla menciona un sector: lo específico vive en plantillas y atributos.

Toda tabla de negocio se crea con `negocio()`, que garantiza tres cosas:
- lleva `organization_id`;
- sus claves foráneas incluyen la organización, así la base impide enlazar datos de dos organizaciones;
- la migración le activa seguridad por fila (RLS).
"""
import uuid

from sqlalchemy import (
    Boolean, CheckConstraint, Column, Computed, Date, DateTime, Float, ForeignKey, ForeignKeyConstraint, Index, Integer, LargeBinary,
    MetaData, Numeric, String, Table, Text, UniqueConstraint, func, text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID, ExcludeConstraint

meta = MetaData(naming_convention={
    "pk": "pk_%(table_name)s", "uq": "uq_%(table_name)s_%(column_0_N_name)s", "ix": "ix_%(table_name)s_%(column_0_N_name)s",
    "fk": "fk_%(table_name)s_%(column_0_N_name)s", "ck": "ck_%(table_name)s_%(constraint_name)s",
})
NEGOCIO: list[str] = []  # Tablas con RLS.


def _id():
    return Column("id", UUID, primary_key=True, default=uuid.uuid4)


def _creado():
    return Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now())


def _json(nombre):
    return Column(nombre, JSONB, nullable=False, default=dict, server_default=text("'{}'::jsonb"))


def _dinero(nombre, **k):
    return Column(nombre, Numeric(16, 2), **k)


def negocio(nombre, *columnas, refs=None, unicas=()):
    """refs: {columna: tabla}. Un nombre terminado en «?» admite nulo."""
    claves = {c.rstrip("?"): (t, c.endswith("?")) for c, t in (refs or {}).items()}
    NEGOCIO.append(nombre)
    return Table(
        nombre, meta, _id(), Column("organization_id", UUID, ForeignKey("organizations.id"), nullable=False),
        *[Column(c, UUID, nullable=nulo) for c, (_, nulo) in claves.items()], *columnas, _creado(),
        UniqueConstraint("organization_id", "id"),
        *[UniqueConstraint("organization_id", *u) for u in unicas],
        *[ForeignKeyConstraint(["organization_id", c], [f"{t}.organization_id", f"{t}.id"]) for c, (t, _) in claves.items()],
        *[Index(None, "organization_id", c) for c in claves],
    )


# Identidad -------------------------------------------------------------------------------------------------
organizations = Table("organizations", meta, _id(), Column("name", String(160), nullable=False, unique=True), _creado())
users = Table(
    "users", meta, _id(), Column("email", String(254), nullable=False, unique=True), Column("name", String(160), nullable=False),
    Column("password_hash", Text, nullable=False), Column("active", Boolean, nullable=False, server_default=text("true")), _creado(),
    CheckConstraint("email = lower(email)", name="email_minusculas"),
)
roles = Table(
    "roles", meta, _id(), Column("organization_id", UUID, ForeignKey("organizations.id"), nullable=False),
    Column("name", String(80), nullable=False), Column("permissions", ARRAY(Text), nullable=False),
    UniqueConstraint("organization_id", "id"), UniqueConstraint("organization_id", "name"),
)
memberships = Table(
    "memberships", meta, Column("organization_id", UUID, ForeignKey("organizations.id"), primary_key=True),
    Column("user_id", UUID, ForeignKey("users.id"), primary_key=True), Column("role_id", UUID, nullable=False),
    Column("active", Boolean, nullable=False, server_default=text("true")),  # El acceso a esta organización; `users.active` es la cuenta entera.
    ForeignKeyConstraint(["organization_id", "role_id"], ["roles.organization_id", "roles.id"]), Index(None, "user_id"),
)
sessions = Table(
    "sessions", meta, Column("token_hash", String(64), primary_key=True), Column("user_id", UUID, nullable=False),
    Column("organization_id", UUID, nullable=False), Column("expires_at", DateTime(timezone=True), nullable=False), _creado(),
    ForeignKeyConstraint(["organization_id", "user_id"], ["memberships.organization_id", "memberships.user_id"], ondelete="CASCADE"),
    Index(None, "organization_id", "user_id"),
)
# Un código de un solo uso por persona, para que escriba su contraseña sin que nadie más la conozca.
access_codes = Table(
    "access_codes", meta, Column("token_hash", String(64), primary_key=True), Column("user_id", UUID, nullable=False, unique=True),
    Column("organization_id", UUID, nullable=False), Column("expires_at", DateTime(timezone=True), nullable=False), _creado(),
    ForeignKeyConstraint(["organization_id", "user_id"], ["memberships.organization_id", "memberships.user_id"], ondelete="CASCADE"),
)
login_failures = Table(
    "login_failures", meta, _id(), Column("email", String(254), nullable=False), Column("client", String(64), nullable=False), _creado(),
    Index(None, "email", "created_at"),
)

# Configuración ---------------------------------------------------------------------------------------------
templates = negocio("templates", Column("code", String(60), nullable=False), Column("name", String(160), nullable=False), unicas=[("code",)])
template_versions = negocio(
    "template_versions", Column("version", Integer, nullable=False), _json("config"), Column("status", String(12), nullable=False, server_default="draft"),
    CheckConstraint("status IN ('draft', 'published')", name="estado"), refs={"template_id": "templates"}, unicas=[("template_id", "version")],
)
# Como mucho un borrador por plantilla, aunque dos personas lo creen a la vez.
Index("uq_template_versions_borrador", template_versions.c.organization_id, template_versions.c.template_id, unique=True, postgresql_where=text("status = 'draft'"))
field_definitions = negocio(
    "field_definitions", Column("entity", String(20), nullable=False), Column("key", String(60), nullable=False), Column("label", String(120), nullable=False),
    Column("source", String(80), nullable=False), Column("data_type", String(20), nullable=False), Column("required", Boolean, nullable=False),
    Column("position", Integer, nullable=False), Column("options", ARRAY(Text), nullable=False, server_default="{}"),
    refs={"template_version_id": "template_versions"}, unicas=[("template_version_id", "entity", "key")],
)
workflows = negocio(
    "workflows", Column("name", String(120), nullable=False), Column("position", Integer, nullable=False),
    Column("replaces_asset", Boolean, nullable=False, server_default=text("false")),  # Termina con un activo nuevo en lugar del actual.
    Column("asset_status", String(120)),  # Estado que toma el activo mientras recorre este flujo.
    refs={"template_version_id": "template_versions"}, unicas=[("template_version_id", "name")],
)
workflow_states = negocio(
    "workflow_states", Column("code", String(40), nullable=False), Column("name", String(160), nullable=False), Column("position", Integer, nullable=False),
    Column("progress_on_close", Numeric(5, 4), nullable=False), Column("requires_authorization", Boolean, nullable=False, server_default=text("false")), CheckConstraint("progress_on_close BETWEEN 0 AND 1", name="avance"),
    refs={"workflow_id": "workflows"}, unicas=[("workflow_id", "position"), ("workflow_id", "code")],
)
workflow_transitions = negocio("workflow_transitions", refs={"from_state_id": "workflow_states", "to_state_id": "workflow_states"}, unicas=[("from_state_id", "to_state_id")])

# Catálogos y activos ---------------------------------------------------------------------------------------
partners = negocio("partners", Column("code", String(60), nullable=False), Column("name", String(160), nullable=False), unicas=[("code",)])
locations = negocio(
    "locations", Column("code", String(60), nullable=False), Column("level", String(40), nullable=False), Column("name", String(200), nullable=False),
    Column("label", String(120), nullable=False), Column("latitude", Float), Column("longitude", Float), Column("timezone", String(60)), _json("attributes"),
    refs={"parent_id?": "locations", "partner_id?": "partners"}, unicas=[("code",)],
)
asset_types = negocio("asset_types", Column("code", String(60), nullable=False), Column("name", String(160), nullable=False), unicas=[("code",)])
stock_items = negocio(
    "stock_items", Column("code", String(60), nullable=False), Column("name", String(200), nullable=False), Column("category", String(80), nullable=False),
    _dinero("unit_cost", nullable=False), Column("currency", String(3), nullable=False), unicas=[("code",)],
)
asset_models = negocio(
    "asset_models", Column("code", String(60), nullable=False), Column("manufacturer", String(160), nullable=False), Column("name", String(160), nullable=False),
    _json("attributes"), refs={"asset_type_id": "asset_types", "stock_item_id?": "stock_items"}, unicas=[("code",)],
)
assessment_rules = negocio(
    "assessment_rules", Column("code", String(60), nullable=False), Column("result", String(80), nullable=False), Column("source", Text, nullable=False),
    Column("fictional", Boolean, nullable=False), _json("attributes"),
    Column("decision", String(120)),  # Flujo que recomienda cuando se cumplen las condiciones.
    Column("conditions", JSONB, nullable=False, default=list, server_default=text("'[]'::jsonb")), Column("requires_inspection", Boolean, nullable=False, server_default=text("false")),
    refs={"asset_model_id": "asset_models"}, unicas=[("code",)],
)
assets = negocio(
    "assets", Column("code", String(60), nullable=False), Column("serial", String(120), nullable=False), Column("installed_on", Date), Column("retired_on", Date), _json("attributes"),
    refs={"asset_model_id": "asset_models", "location_id": "locations"}, unicas=[("code",), ("serial",)],
)
warranties = negocio(
    "warranties", Column("starts_on", Date), Column("ends_on", Date), Column("coverage", String(160)), Column("authorization", String(160)),
    Column("reference", String(120)), CheckConstraint("ends_on >= starts_on", name="fechas"), refs={"asset_id": "assets"},
)
stock_levels = negocio(
    "stock_levels", Column("on_hand", Integer, nullable=False), Column("reserved", Integer, nullable=False),
    Column("available", Integer, Computed("on_hand - reserved", persisted=True)), Column("as_of", Date, nullable=False),
    CheckConstraint("reserved >= 0 AND reserved <= on_hand", name="existencias"),
    refs={"location_id": "locations", "stock_item_id": "stock_items"}, unicas=[("location_id", "stock_item_id")],
)

# Proyectos -------------------------------------------------------------------------------------------------
projects = negocio(
    "projects", Column("code", String(60), nullable=False), Column("name", String(200), nullable=False), Column("starts_on", Date, nullable=False),
    Column("ends_on", Date, nullable=False), Column("cutoff_on", Date), Column("currency_label", String(40), nullable=False),
    Column("origin_note", Text, nullable=False, server_default=""), Column("modules", ARRAY(Text), nullable=False), _json("attributes"),
    CheckConstraint("ends_on >= starts_on", name="fechas"), refs={"template_version_id": "template_versions"}, unicas=[("code",)],
)
project_members = negocio(
    "project_members", Column("user_id", UUID, nullable=False),
    ForeignKeyConstraint(["organization_id", "user_id"], ["memberships.organization_id", "memberships.user_id"], ondelete="CASCADE"),
    refs={"project_id": "projects"}, unicas=[("project_id", "user_id")],
)
project_assets = negocio(
    "project_assets", Column("code", String(60), nullable=False), Column("status", String(60), nullable=False), Column("priority", String(40), nullable=False),
    Column("target_on", Date), refs={"project_id": "projects", "asset_id": "assets", "state_id": "workflow_states"}, unicas=[("project_id", "asset_id"), ("code",)],
)
assessments = negocio(
    "assessments", Column("code", String(60), nullable=False), Column("assessed_on", Date), Column("decision", String(80), nullable=False),
    Column("reason", Text, nullable=False), Column("assessed_by", UUID, ForeignKey("users.id")), _json("detail"), refs={"asset_id": "assets", "rule_id?": "assessment_rules"}, unicas=[("code",)],
)
approvals = negocio(
    "approvals", Column("status", String(60), nullable=False), Column("approver_role", String(120), nullable=False),
    Column("approved_by", UUID, ForeignKey("users.id")), Column("requested_by", UUID, ForeignKey("users.id")),
    Column("approved", Boolean), Column("reason", Text), Column("decided_on", Date),  # approved nulo: sin decidir.
    # Nadie aprueba su propia evaluación. La base lo impide aunque falle el código.
    CheckConstraint("approved_by <> requested_by", name="otra_persona"), refs={"assessment_id": "assessments"},
)
work_orders = negocio(
    "work_orders", Column("code", String(60), nullable=False), Column("status", String(40), nullable=False), Column("opened_on", Date, nullable=False),
    Column("scheduled_on", Date), Column("closed_on", Date), Column("estimated_hours", Numeric(6, 2)), Column("actual_hours", Numeric(6, 2)),
    Column("closing_evidence", String(60)),
    # Una orden trata de un activo o, si el proyecto no los usa, de lo que dice su título.
    Column("title", String(200)), Column("priority", String(40)), _json("attributes"),
    CheckConstraint("closed_on >= opened_on", name="fechas"), CheckConstraint("project_asset_id IS NOT NULL OR title IS NOT NULL", name="tema"),
    refs={"project_id": "projects", "project_asset_id?": "project_assets", "assessment_id?": "assessments", "workflow_id": "workflows", "state_id": "workflow_states"},
    unicas=[("code",)],
)
# Una sola orden abierta por activo y proyecto, aunque dos personas la abran a la vez.
Index("uq_work_orders_abierta", work_orders.c.organization_id, work_orders.c.project_asset_id, unique=True, postgresql_where=text("closed_on IS NULL"))
state_events = negocio(
    "state_events", Column("code", String(60), nullable=False), Column("status", String(40), nullable=False), Column("occurred_on", Date, nullable=False),
    Column("actor_role", String(120), nullable=False), Column("actor_id", UUID, ForeignKey("users.id")), Column("reason", Text),
    refs={"work_order_id": "work_orders", "state_id": "workflow_states", "from_state_id?": "workflow_states"}, unicas=[("code",)],
)
# Permiso expreso para intervenir. Es un registro aparte de la garantía: ni la vigencia ni la cobertura lo sustituyen. Vale el último.
authorizations = negocio(
    "authorizations", Column("granted", Boolean, nullable=False), Column("occurred_on", Date, nullable=False), Column("reference", String(200), nullable=False),
    Column("reason", Text, nullable=False), Column("user_id", UUID, ForeignKey("users.id"), nullable=False), refs={"work_order_id": "work_orders"},
)
evidence = negocio(
    "evidence", Column("code", String(60), nullable=False), Column("kind", String(120), nullable=False), Column("registered_on", Date, nullable=False),
    Column("reference", Text, nullable=False), Column("has_file", Boolean, nullable=False), Column("created_by", UUID, ForeignKey("users.id")), refs={"work_order_id": "work_orders"}, unicas=[("code",)],
)
# El contenido vive en la base: hereda el aislamiento por organización, se guarda en la misma transacción y entra en el mismo respaldo.
evidence_files = negocio(
    "evidence_files", Column("name", String(200), nullable=False), Column("media_type", String(80), nullable=False), Column("size", Integer, nullable=False), Column("sha256", String(64), nullable=False),
    Column("content", LargeBinary, nullable=False), CheckConstraint("size = octet_length(content) AND size BETWEEN 1 AND 10485760", name="tamano"), refs={"evidence_id": "evidence"}, unicas=[("evidence_id",)],
)
order_checks = negocio(
    "order_checks", Column("name", String(120), nullable=False), Column("passed", Boolean, nullable=False), Column("note", Text), Column("occurred_on", Date, nullable=False),
    Column("user_id", UUID, ForeignKey("users.id"), nullable=False), refs={"work_order_id": "work_orders"},
)
asset_replacements = negocio(
    "asset_replacements", Column("occurred_on", Date, nullable=False), Column("reason", Text, nullable=False), Column("user_id", UUID, ForeignKey("users.id"), nullable=False),
    CheckConstraint("old_asset_id <> new_asset_id", name="distintos"), refs={"old_asset_id": "assets", "new_asset_id": "assets", "work_order_id": "work_orders"}, unicas=[("old_asset_id",), ("new_asset_id",), ("work_order_id",)],
)

# Personal y agenda -----------------------------------------------------------------------------------------
people = negocio(
    "people", Column("code", String(60), nullable=False), Column("name", String(160), nullable=False), Column("level", String(60), nullable=False),
    Column("active", Boolean, nullable=False), Column("max_hours_day", Numeric(4, 2), nullable=False), refs={"base_location_id?": "locations"}, unicas=[("code",)],
)
person_skills = negocio("person_skills", Column("skill", String(160), nullable=False), Column("valid_until", Date), refs={"person_id": "people"})
assignments = negocio(
    "assignments", Column("code", String(60), nullable=False), Column("starts_at", DateTime(timezone=True), nullable=False),
    Column("ends_at", DateTime(timezone=True), nullable=False), Column("timezone", String(60), nullable=False), Column("status", String(40), nullable=False),
    Column("created_by", UUID, ForeignKey("users.id")), Column("cancelled_by", UUID, ForeignKey("users.id")), Column("reason", Text), CheckConstraint("ends_at > starts_at", name="horario"),
    # La base rechaza dos visitas solapadas de la misma persona, incluso si llegan a la vez.
    ExcludeConstraint(("organization_id", "="), ("person_id", "="), (text("tstzrange(starts_at, ends_at)"), "&&"), name="ex_assignments_solape", using="gist", where=text("status <> 'Cancelada'")),
    refs={"work_order_id": "work_orders", "person_id": "people"}, unicas=[("code",)],
)
# Material de una orden. La base admite una sola reserva activa por orden y existencia.
stock_reservations = negocio(
    "stock_reservations", Column("code", String(60), nullable=False), Column("quantity", Integer, nullable=False), Column("status", String(40), nullable=False), Column("reason", Text),
    Column("created_by", UUID, ForeignKey("users.id"), nullable=False), Column("released_by", UUID, ForeignKey("users.id")), CheckConstraint("quantity > 0", name="cantidad"),
    refs={"stock_level_id": "stock_levels", "work_order_id": "work_orders"}, unicas=[("code",)],
)
Index("uq_stock_reservations_activa", stock_reservations.c.organization_id, stock_reservations.c.stock_level_id, stock_reservations.c.work_order_id, unique=True, postgresql_where=text("status = 'Activa'"))
# Libro de movimientos: cada cambio de una existencia con el saldo que dejó.
stock_movements = negocio(
    "stock_movements", Column("kind", String(40), nullable=False), Column("quantity", Integer, nullable=False), Column("on_hand_after", Integer, nullable=False), Column("reserved_after", Integer, nullable=False),
    Column("occurred_on", Date, nullable=False), Column("reason", Text, nullable=False), Column("user_id", UUID, ForeignKey("users.id"), nullable=False),
    refs={"stock_level_id": "stock_levels", "reservation_id?": "stock_reservations", "work_order_id?": "work_orders"},
)
routes = negocio(
    "routes", Column("code", String(60), nullable=False), Column("travel_on", Date, nullable=False), Column("status", String(40), nullable=False),
    Column("estimated_km", Numeric(9, 2)), Column("estimated_minutes", Integer), Column("method_note", Text, nullable=False),
    refs={"person_id": "people", "location_id": "locations"}, unicas=[("code",)],
)
route_stops = negocio(
    "route_stops", Column("position", Integer, nullable=False), refs={"route_id": "routes", "work_order_id": "work_orders", "location_id": "locations"}, unicas=[("route_id", "position")],
)

# Dinero y riesgos ------------------------------------------------------------------------------------------
budgets = negocio(
    "budgets", _dinero("amount", nullable=False), Column("currency", String(40), nullable=False), Column("based_on", Date, nullable=False),
    refs={"project_id": "projects", "location_id?": "locations"},
)
# Uno por lugar. Sin lugar es de todo el proyecto, y de ese también hay uno solo.
budgets.append_constraint(UniqueConstraint("organization_id", "project_id", "location_id", name="uq_budgets_organization_id_project_id", postgresql_nulls_not_distinct=True))
cost_entries = negocio(
    "cost_entries", Column("concept", String(160), nullable=False), _dinero("estimated", nullable=False), _dinero("actual"), Column("currency", String(40), nullable=False),
    Column("as_of", Date, nullable=False), Column("note", Text), Column("void_reason", Text),  # Un costo anulado no suma.
    refs={"project_id": "projects", "work_order_id?": "work_orders", "location_id?": "locations"},
)
risks = negocio(
    "risks", Column("code", String(60), nullable=False), Column("title", Text, nullable=False), Column("probability", String(40), nullable=False),
    Column("impact", String(40), nullable=False), Column("mitigation", Text, nullable=False), Column("owner_role", String(120), nullable=False),
    Column("status", String(40), nullable=False), Column("closed_on", Date), Column("closed_reason", Text), refs={"project_id": "projects", "location_id?": "locations"}, unicas=[("code",)],
)

# Trazabilidad ----------------------------------------------------------------------------------------------
external_refs = negocio(
    "external_refs", Column("source", String(60), nullable=False), Column("entity", String(60), nullable=False), Column("external_id", String(120), nullable=False),
    Column("record_id", UUID, nullable=False), unicas=[("source", "entity", "external_id")],
)
import_runs = negocio("import_runs", Column("source", String(60), nullable=False), Column("file_sha256", String(64), nullable=False), Column("user_id", UUID, ForeignKey("users.id")), _json("report"))
audit_log = negocio("audit_log", Column("user_id", UUID, ForeignKey("users.id")), Column("action", String(80), nullable=False), _json("detail"))
Index(None, audit_log.c.organization_id, audit_log.c.created_at)

# La aplicación puede agregar filas aquí, pero nunca editarlas ni borrarlas.
SOLO_AGREGAR = ["state_events", "authorizations", "stock_movements", "evidence_files", "order_checks", "asset_replacements", "audit_log", "import_runs"]
