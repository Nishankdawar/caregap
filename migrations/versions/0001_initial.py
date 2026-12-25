"""Tables, restricted app role and Row-Level Security."""
import os

from alembic import op

from app.models import RLS_TABLES, Base

revision = "0001"
down_revision = None


def upgrade():
    Base.metadata.create_all(op.get_bind())
    password = os.environ["APP_DB_PASSWORD"].replace("'", "''")
    op.execute(f"""
        DO $$ BEGIN
          IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'caregap_app') THEN
            CREATE ROLE caregap_app LOGIN NOSUPERUSER NOBYPASSRLS PASSWORD '{password}';
          END IF;
        END $$""")
    op.execute("GRANT USAGE ON SCHEMA public TO caregap_app")
    op.execute("GRANT SELECT ON tenant, app_user TO caregap_app")
    # No DELETE, and source tables are insert-only.
    op.execute("GRANT SELECT, INSERT ON member_source, claim, outreach_outcome, "
               "ingest_checkpoint, ingest_reject TO caregap_app")
    op.execute("GRANT SELECT, INSERT, UPDATE ON golden_member, ingest_run TO caregap_app")
    op.execute("GRANT USAGE ON ALL SEQUENCES IN SCHEMA public TO caregap_app")
    for table in RLS_TABLES:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(f"CREATE POLICY tenant_isolation ON {table} "
                   "USING (tenant_id = current_setting('app.tenant_id', true)) "
                   "WITH CHECK (tenant_id = current_setting('app.tenant_id', true))")


def downgrade():
    Base.metadata.drop_all(op.get_bind())
