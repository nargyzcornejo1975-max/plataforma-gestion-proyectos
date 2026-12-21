"""evidencias con archivo, pruebas, sustitución de activos y cierre"""
import sqlalchemy as sa
from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None

APP = "project_operations_app"


def _tabla(nombre, refs, *columnas):
    """refs: {columna: (tabla, admite nulo)}"""
    op.create_table(
        nombre, sa.Column("id", sa.UUID(), nullable=False), sa.Column("organization_id", sa.UUID(), nullable=False), *[sa.Column(c, sa.UUID(), nullable=nulo) for c, (_, nulo) in refs.items()], *columnas,
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], name=op.f(f"fk_{nombre}_organization_id_organizations")),
        *[sa.ForeignKeyConstraint(["organization_id", c], [f"{t}.organization_id", f"{t}.id"], name=op.f(f"fk_{nombre}_organization_id_{c}_{t}"[:63])) for c, (t, _) in refs.items()],
        sa.PrimaryKeyConstraint("id", name=op.f(f"pk_{nombre}")), sa.UniqueConstraint("organization_id", "id", name=op.f(f"uq_{nombre}_organization_id_id")),
    )
    for c in refs:
        op.create_index(op.f(f"ix_{nombre}_organization_id_{c}"), nombre, ["organization_id", c])
    op.execute(f"ALTER TABLE {nombre} ENABLE ROW LEVEL SECURITY")
    op.execute(f"CREATE POLICY organizacion ON {nombre} USING (organization_id = (SELECT NULLIF(current_setting('app.org_id', true), '')::uuid))")


def _usuario(c, nulo=True):
    return sa.Column(c, sa.UUID(), sa.ForeignKey("users.id"), nullable=nulo)


def upgrade() -> None:
    op.add_column("workflows", sa.Column("replaces_asset", sa.Boolean(), nullable=False, server_default=sa.text("false")))
    op.add_column("assets", sa.Column("retired_on", sa.Date()))
    op.add_column("evidence", sa.Column("created_by", sa.UUID()))
    op.create_foreign_key(op.f("fk_evidence_created_by_users"), "evidence", "users", ["created_by"], ["id"])
    _tabla("evidence_files", {"evidence_id": ("evidence", False)},
           sa.Column("name", sa.String(200), nullable=False), sa.Column("media_type", sa.String(80), nullable=False), sa.Column("size", sa.Integer(), nullable=False), sa.Column("sha256", sa.String(64), nullable=False),
           sa.Column("content", sa.LargeBinary(), nullable=False), sa.CheckConstraint("size = octet_length(content) AND size BETWEEN 1 AND 10485760", name=op.f("ck_evidence_files_tamano")),
           sa.UniqueConstraint("organization_id", "evidence_id", name=op.f("uq_evidence_files_organization_id_evidence_id")))
    _tabla("order_checks", {"work_order_id": ("work_orders", False)},
           sa.Column("name", sa.String(120), nullable=False), sa.Column("passed", sa.Boolean(), nullable=False), sa.Column("note", sa.Text()), sa.Column("occurred_on", sa.Date(), nullable=False), _usuario("user_id", False))
    _tabla("asset_replacements", {"old_asset_id": ("assets", False), "new_asset_id": ("assets", False), "work_order_id": ("work_orders", False)},
           sa.Column("occurred_on", sa.Date(), nullable=False), sa.Column("reason", sa.Text(), nullable=False), _usuario("user_id", False),
           sa.CheckConstraint("old_asset_id <> new_asset_id", name=op.f("ck_asset_replacements_distintos")),
           *[sa.UniqueConstraint("organization_id", c, name=op.f(f"uq_asset_replacements_organization_id_{c}")) for c in ("old_asset_id", "new_asset_id", "work_order_id")])
    for tabla in ("evidence_files", "order_checks", "asset_replacements"):
        op.execute(f"REVOKE UPDATE, DELETE ON {tabla} FROM {APP}")
    # El flujo «Sustituir» del piloto importado termina con un equipo nuevo.
    op.execute("UPDATE workflows w SET replaces_asset = true FROM external_refs r WHERE r.record_id = w.id AND r.entity = 'plantilla.flujo' AND r.external_id = 'Sustituir'")
    op.execute("UPDATE roles SET permissions = permissions || ARRAY['orders.close'] WHERE name IN ('Administración', 'Coordinación')")


def downgrade() -> None:
    op.execute("UPDATE roles SET permissions = array_remove(permissions, 'orders.close')")
    for tabla in ("asset_replacements", "order_checks", "evidence_files"):
        op.drop_table(tabla)
    op.drop_column("evidence", "created_by")
    op.drop_column("assets", "retired_on")
    op.drop_column("workflows", "replaces_asset")
