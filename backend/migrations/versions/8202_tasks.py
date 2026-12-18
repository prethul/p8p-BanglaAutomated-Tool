"""Workspace tasks and durable Gmail polling state."""
import sqlalchemy as sa
from alembic import op
revision="8202"
down_revision="8201"

def upgrade():
    op.add_column("schedules",sa.Column("cursor",sa.String()))
    op.add_column("schedules",sa.Column("last_error",sa.String()))
    op.create_table("tasks",
        sa.Column("id",sa.Uuid(as_uuid=False),primary_key=True),
        sa.Column("created_at",sa.DateTime(timezone=True),nullable=False,index=True),
        sa.Column("workspace_id",sa.Uuid(as_uuid=False),sa.ForeignKey("workspaces.id"),nullable=False,index=True),
        sa.Column("execution_id",sa.Uuid(as_uuid=False),sa.ForeignKey("executions.id"),nullable=False,index=True),
        sa.Column("node_id",sa.String()),sa.Column("title",sa.String()),sa.Column("details",sa.String()),
        sa.Column("priority",sa.String()),sa.Column("done",sa.Boolean()),
        sa.UniqueConstraint("execution_id","node_id"))
    if op.get_bind().dialect.name=="postgresql":
        op.execute("ALTER TABLE tasks ENABLE ROW LEVEL SECURITY")
        op.execute("ALTER TABLE tasks FORCE ROW LEVEL SECURITY")
        op.execute("CREATE POLICY tenant ON tasks USING (current_setting('flowpilot.scope',true) IN ('system',workspace_id::text))")

def downgrade():
    op.drop_table("tasks")
    op.drop_column("schedules","last_error")
    op.drop_column("schedules","cursor")
