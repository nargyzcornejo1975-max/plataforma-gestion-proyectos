"""evaluación, autorización y movimiento de órdenes"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None

APP = "project_operations_app"
FLUJO = ["orders.write", "assessments.write", "assessments.approve", "interventions.authorize"]
OPERACION = ["projects.read", "projects.read_all", "orders.write", "assessments.write"]
LISTA = sa.text("'[]'::jsonb")


def _usuario(tabla, columna):
    op.add_column(tabla, sa.Column(columna, sa.UUID()))
    op.create_foreign_key(op.f(f"fk_{tabla}_{columna}_users"), tabla, "users", [columna], ["id"])


def upgrade() -> None:
    op.add_column("workflows", sa.Column("asset_status", sa.String(120)))
    op.add_column("workflow_states", sa.Column("requires_authorization", sa.Boolean(), nullable=False, server_default=sa.text("false")))
    op.add_column("assessment_rules", sa.Column("decision", sa.String(120)))
    op.add_column("assessment_rules", sa.Column("conditions", postgresql.JSONB(), nullable=False, server_default=LISTA))
    op.add_column("assessment_rules", sa.Column("requires_inspection", sa.Boolean(), nullable=False, server_default=sa.text("false")))
    _usuario("assessments", "assessed_by")
    op.add_column("assessments", sa.Column("detail", postgresql.JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")))
    _usuario("approvals", "requested_by")
    op.add_column("approvals", sa.Column("approved", sa.Boolean()))
    op.add_column("approvals", sa.Column("reason", sa.Text()))
    op.add_column("approvals", sa.Column("decided_on", sa.Date()))
    op.create_check_constraint(op.f("ck_approvals_otra_persona"), "approvals", "approved_by <> requested_by")
    op.add_column("state_events", sa.Column("reason", sa.Text()))
    op.add_column("state_events", sa.Column("from_state_id", sa.UUID()))
    op.create_foreign_key(op.f("fk_state_events_organization_id_from_state_id_workflow_states"), "state_events", "workflow_states", ["organization_id", "from_state_id"], ["organization_id", "id"])
    op.create_index(op.f("ix_state_events_organization_id_from_state_id"), "state_events", ["organization_id", "from_state_id"])
    op.create_index("uq_work_orders_abierta", "work_orders", ["organization_id", "project_asset_id"], unique=True, postgresql_where=sa.text("closed_on IS NULL"))

    op.create_table(
        "authorizations", sa.Column("id", sa.UUID(), nullable=False), sa.Column("organization_id", sa.UUID(), nullable=False), sa.Column("work_order_id", sa.UUID(), nullable=False),
        sa.Column("granted", sa.Boolean(), nullable=False), sa.Column("occurred_on", sa.Date(), nullable=False), sa.Column("reference", sa.String(200), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False), sa.Column("user_id", sa.UUID(), nullable=False), sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["organization_id", "work_order_id"], ["work_orders.organization_id", "work_orders.id"], name=op.f("fk_authorizations_organization_id_work_order_id_work_orders")),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], name=op.f("fk_authorizations_organization_id_organizations")),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name=op.f("fk_authorizations_user_id_users")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_authorizations")), sa.UniqueConstraint("organization_id", "id", name=op.f("uq_authorizations_organization_id_id")),
    )
    op.create_index(op.f("ix_authorizations_organization_id_work_order_id"), "authorizations", ["organization_id", "work_order_id"])
    op.execute("ALTER TABLE authorizations ENABLE ROW LEVEL SECURITY")
    op.execute("CREATE POLICY organizacion ON authorizations USING (organization_id = (SELECT NULLIF(current_setting('app.org_id', true), '')::uuid))")
    op.execute(f"REVOKE UPDATE, DELETE ON authorizations FROM {APP}")

    # Datos que ya existían. Lo demás llega al volver a importar.
    op.execute("UPDATE approvals SET approved = true WHERE status LIKE 'Aprobad%'")
    op.execute("""
        UPDATE workflows w SET asset_status = x.estado FROM (
            SELECT o.workflow_id, min(pa.status) AS estado FROM work_orders o JOIN project_assets pa ON pa.id = o.project_asset_id
            WHERE o.closed_on IS NULL GROUP BY o.workflow_id HAVING count(DISTINCT pa.status) = 1) x
        WHERE x.workflow_id = w.id AND EXISTS (SELECT 1 FROM external_refs r WHERE r.record_id = w.id)""")
    # Dos fases del piloto importado implican intervenir el equipo.
    op.execute("UPDATE workflow_states s SET requires_authorization = true FROM external_refs r WHERE r.record_id = s.id AND r.entity = 'Fases' AND r.external_id IN ('T06', 'S05')")
    for rol in ("Administración", "Coordinación"):
        op.execute(sa.text("UPDATE roles SET permissions = permissions || CAST(:p AS text[]) WHERE name = :r").bindparams(p=FLUJO, r=rol))
    op.execute(sa.text("INSERT INTO roles (id, organization_id, name, permissions) SELECT gen_random_uuid(), id, 'Operación', CAST(:p AS text[]) FROM organizations").bindparams(p=OPERACION))


def downgrade() -> None:
    op.execute("UPDATE memberships m SET role_id = c.id FROM roles r, roles c WHERE r.id = m.role_id AND r.name = 'Operación' AND c.organization_id = m.organization_id AND c.name = 'Consulta'")
    op.execute("DELETE FROM roles WHERE name = 'Operación'")
    for permiso in FLUJO:
        op.execute(sa.text("UPDATE roles SET permissions = array_remove(permissions, :p)").bindparams(p=permiso))
    op.drop_table("authorizations")
    op.drop_index("uq_work_orders_abierta", "work_orders")
    for tabla, columnas in {
        "state_events": ["from_state_id", "reason"], "approvals": ["decided_on", "reason", "approved", "requested_by"], "assessments": ["detail", "assessed_by"],
        "assessment_rules": ["requires_inspection", "conditions", "decision"], "workflow_states": ["requires_authorization"], "workflows": ["asset_status"],
    }.items():
        for c in columnas:
            op.drop_column(tabla, c)
