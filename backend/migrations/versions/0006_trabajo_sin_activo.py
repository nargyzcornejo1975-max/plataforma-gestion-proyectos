"""órdenes sin activo: título, prioridad y campos propios"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("work_orders", sa.Column("title", sa.String(200)))
    op.add_column("work_orders", sa.Column("priority", sa.String(40)))
    op.add_column("work_orders", sa.Column("attributes", JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")))
    # Una orden sin activo que ya existiera toma su clave como título.
    op.execute("UPDATE work_orders SET title = code, priority = 'Media' WHERE project_asset_id IS NULL")
    op.create_check_constraint(op.f("ck_work_orders_tema"), "work_orders", "project_asset_id IS NOT NULL OR title IS NOT NULL")


def downgrade() -> None:
    op.drop_constraint(op.f("ck_work_orders_tema"), "work_orders", type_="check")
    for columna in ("attributes", "priority", "title"):
        op.drop_column("work_orders", columna)
