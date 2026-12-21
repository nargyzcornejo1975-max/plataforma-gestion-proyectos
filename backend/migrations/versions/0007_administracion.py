"""administración: acceso por organización, códigos para fijar la contraseña e índice de auditoría"""
import sqlalchemy as sa
from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("memberships", sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.text("true")))
    op.create_table(
        "access_codes",
        sa.Column("token_hash", sa.String(64), nullable=False), sa.Column("user_id", sa.UUID(), nullable=False), sa.Column("organization_id", sa.UUID(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False), sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.PrimaryKeyConstraint("token_hash", name=op.f("pk_access_codes")), sa.UniqueConstraint("user_id", name=op.f("uq_access_codes_user_id")),
        sa.ForeignKeyConstraint(["organization_id", "user_id"], ["memberships.organization_id", "memberships.user_id"], name=op.f("fk_access_codes_organization_id_user_id"), ondelete="CASCADE"),
    )
    op.create_index(op.f("ix_audit_log_organization_id_created_at"), "audit_log", ["organization_id", "created_at"])
    op.execute("UPDATE roles SET permissions = array_append(permissions, 'users.manage') WHERE name = 'Administración'")


def downgrade() -> None:
    op.execute("UPDATE roles SET permissions = array_remove(permissions, 'users.manage')")
    op.drop_index(op.f("ix_audit_log_organization_id_created_at"), "audit_log")
    op.drop_table("access_codes")
    op.drop_column("memberships", "active")
