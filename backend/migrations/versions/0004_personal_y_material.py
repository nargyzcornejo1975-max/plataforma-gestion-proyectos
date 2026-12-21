"""asignación de personal, reservas y movimientos de existencias"""
import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None

APP = "project_operations_app"
PERMISOS = {
    "Administración": ["schedule.write", "people.write", "stock.reserve", "stock.write"],
    "Coordinación": ["schedule.write", "people.write", "stock.reserve", "stock.write"],
    "Operación": ["stock.reserve"],
}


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
    for c in ("created_by", "cancelled_by"):
        op.add_column("assignments", sa.Column(c, sa.UUID()))
        op.create_foreign_key(op.f(f"fk_assignments_{c}_users"), "assignments", "users", [c], ["id"])
    op.add_column("assignments", sa.Column("reason", sa.Text()))
    op.alter_column("people", "base_location_id", nullable=True)

    _tabla("stock_reservations", {"stock_level_id": ("stock_levels", False), "work_order_id": ("work_orders", False)},
           sa.Column("code", sa.String(60), nullable=False), sa.Column("quantity", sa.Integer(), nullable=False), sa.Column("status", sa.String(40), nullable=False), sa.Column("reason", sa.Text()),
           _usuario("created_by", False), _usuario("released_by"), sa.CheckConstraint("quantity > 0", name=op.f("ck_stock_reservations_cantidad")),
           sa.UniqueConstraint("organization_id", "code", name=op.f("uq_stock_reservations_organization_id_code")))
    op.create_index("uq_stock_reservations_activa", "stock_reservations", ["organization_id", "stock_level_id", "work_order_id"], unique=True, postgresql_where=sa.text("status = 'Activa'"))
    _tabla("stock_movements", {"stock_level_id": ("stock_levels", False), "reservation_id": ("stock_reservations", True), "work_order_id": ("work_orders", True)},
           sa.Column("kind", sa.String(40), nullable=False), sa.Column("quantity", sa.Integer(), nullable=False), sa.Column("on_hand_after", sa.Integer(), nullable=False), sa.Column("reserved_after", sa.Integer(), nullable=False),
           sa.Column("occurred_on", sa.Date(), nullable=False), sa.Column("reason", sa.Text(), nullable=False), _usuario("user_id", False))
    op.execute(f"REVOKE UPDATE, DELETE ON stock_movements FROM {APP}")
    for rol, p in PERMISOS.items():
        op.execute(sa.text("UPDATE roles SET permissions = permissions || CAST(:p AS text[]) WHERE name = :r").bindparams(p=p, r=rol))


def downgrade() -> None:
    for permiso in PERMISOS["Administración"]:
        op.execute(sa.text("UPDATE roles SET permissions = array_remove(permissions, :p)").bindparams(p=permiso))
    op.drop_table("stock_movements")
    op.drop_table("stock_reservations")
    op.alter_column("people", "base_location_id", nullable=False)  # Falla si ya hay personas sin base: no se inventa una.
    for c in ("reason", "cancelled_by", "created_by"):
        op.drop_column("assignments", c)
