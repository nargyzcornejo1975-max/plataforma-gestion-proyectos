"""plantillas editables y módulos por proyecto"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

NUEVOS = {"Administración": ["projects.write", "assets.write", "templates.write"], "Coordinación": ["projects.write", "assets.write"]}
LISTA = postgresql.ARRAY(sa.Text())


def upgrade() -> None:
    op.add_column("template_versions", sa.Column("status", sa.String(12), nullable=False, server_default="draft"))
    op.execute("UPDATE template_versions SET status = 'published'")  # Las que existían ya estaban en uso.
    op.create_check_constraint(op.f("ck_template_versions_estado"), "template_versions", "status IN ('draft', 'published')")
    op.create_index("uq_template_versions_borrador", "template_versions", ["organization_id", "template_id"], unique=True, postgresql_where=sa.text("status = 'draft'"))
    op.add_column("field_definitions", sa.Column("options", LISTA, nullable=False, server_default="{}"))
    # El nombre del tipo de activo pasa a la configuración; se toma de los activos que ya usa cada versión.
    op.execute("""
        UPDATE template_versions v SET config = v.config || jsonb_build_object('tipo_activo', COALESCE((
            SELECT ty.name FROM projects p JOIN project_assets pa ON pa.project_id = p.id JOIN assets a ON a.id = pa.asset_id
            JOIN asset_models m ON m.id = a.asset_model_id JOIN asset_types ty ON ty.id = m.asset_type_id WHERE p.template_version_id = v.id LIMIT 1), 'Activo'))""")
    op.add_column("projects", sa.Column("modules", LISTA))
    op.execute("UPDATE projects p SET modules = ARRAY(SELECT jsonb_array_elements_text(v.config -> 'modulos')) FROM template_versions v WHERE v.id = p.template_version_id")
    op.alter_column("projects", "modules", nullable=False)
    op.add_column("projects", sa.Column("attributes", postgresql.JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")))
    op.alter_column("projects", "cutoff_on", nullable=True)
    for rol, permisos in NUEVOS.items():
        op.execute(sa.text("UPDATE roles SET permissions = permissions || CAST(:p AS text[]) WHERE name = :r").bindparams(p=permisos, r=rol))


def downgrade() -> None:
    for rol, permisos in NUEVOS.items():
        for permiso in permisos:
            op.execute(sa.text("UPDATE roles SET permissions = array_remove(permissions, :p) WHERE name = :r").bindparams(p=permiso, r=rol))
    op.execute("UPDATE projects SET cutoff_on = current_date WHERE cutoff_on IS NULL")
    op.alter_column("projects", "cutoff_on", nullable=False)
    op.drop_column("projects", "attributes")
    op.drop_column("projects", "modules")
    op.execute("UPDATE template_versions SET config = config - 'tipo_activo'")
    op.drop_column("field_definitions", "options")
    op.drop_index("uq_template_versions_borrador", "template_versions")
    op.drop_constraint(op.f("ck_template_versions_estado"), "template_versions")
    op.drop_column("template_versions", "status")
