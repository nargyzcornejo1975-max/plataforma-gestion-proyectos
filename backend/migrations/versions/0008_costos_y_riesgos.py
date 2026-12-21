"""costos y riesgos: nota y anulación de costos, un presupuesto por lugar, cierre de riesgos y permisos"""
import sqlalchemy as sa
from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None
PERMISOS = {"costs.write": ["Administración", "Coordinación"], "risks.write": ["Administración", "Coordinación", "Operación"]}


def upgrade() -> None:
    op.add_column("cost_entries", sa.Column("note", sa.Text()))
    op.add_column("cost_entries", sa.Column("void_reason", sa.Text()))
    op.add_column("risks", sa.Column("closed_on", sa.Date()))
    op.add_column("risks", sa.Column("closed_reason", sa.Text()))
    for tabla in ("cost_entries", "budgets"):
        op.alter_column(tabla, "currency", type_=sa.String(40), existing_type=sa.String(3), existing_nullable=False)
    op.create_unique_constraint(op.f("uq_budgets_organization_id_project_id"), "budgets", ["organization_id", "project_id", "location_id"], postgresql_nulls_not_distinct=True)
    for permiso, nombres in PERMISOS.items():
        op.execute(sa.text("UPDATE roles SET permissions = array_append(permissions, :p) WHERE name = ANY(:n)").bindparams(sa.bindparam("p", permiso, sa.Text()), sa.bindparam("n", nombres, sa.ARRAY(sa.Text()))))


def downgrade() -> None:
    for permiso in PERMISOS:
        op.execute(sa.text("UPDATE roles SET permissions = array_remove(permissions, :p)").bindparams(sa.bindparam("p", permiso, sa.Text())))
    op.drop_constraint(op.f("uq_budgets_organization_id_project_id"), "budgets")
    for tabla in ("cost_entries", "budgets"):
        op.alter_column(tabla, "currency", type_=sa.String(3), existing_type=sa.String(40), existing_nullable=False)
    for tabla, columna in (("risks", "closed_reason"), ("risks", "closed_on"), ("cost_entries", "void_reason"), ("cost_entries", "note")):
        op.drop_column(tabla, columna)
