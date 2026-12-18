"""Database fences for scoped API transactions."""

from alembic import op

revision = "8201"
down_revision = "5b08aa5b73bc"
branch_labels = None
depends_on = None

policies = {
    name: "workspace_id"
    for name in (
        "workflows",
        "credentials",
        "executions",
        "usage_logs",
        "audit_logs",
        "ai_generation_history",
        "oauth_states",
    )
}
for name in ("execution_steps", "execution_events"):
    policies[name] = "(SELECT workspace_id FROM executions WHERE id = execution_id)"
for name in ("workflow_versions", "webhooks", "schedules"):
    policies[name] = "(SELECT workspace_id FROM workflows WHERE id = workflow_id)"


def upgrade():
    if op.get_bind().dialect.name != "postgresql":
        return
    for table, expr in policies.items():
        check = f"current_setting('flowpilot.scope',true) IN ('system', ({expr})::text)"
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(f"CREATE POLICY tenant ON {table} USING ({check}) WITH CHECK ({check})")


def downgrade():
    if op.get_bind().dialect.name != "postgresql":
        return
    for table in policies:
        op.execute(f"DROP POLICY tenant ON {table}")
        op.execute(f"ALTER TABLE {table} NO FORCE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY")
