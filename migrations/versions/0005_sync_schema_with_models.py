"""sync schema with models: drop duplicate unique constraints

`alembic check` reported drift: users.email, sessions.token_hash and
connector_configurations.connector_id each had a unique constraint *and* an
equivalent (unique) index; the connector_configurations index was not unique at all.
The models declare a single unique index per column, which is what remains.

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-26
"""

from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_constraint("uq_users_email", "users", type_="unique")
    op.drop_constraint("uq_sessions_token_hash", "sessions", type_="unique")
    op.drop_constraint("uq_connector_configurations_connector_id", "connector_configurations", type_="unique")
    op.drop_index("ix_connector_configurations_connector_id", table_name="connector_configurations")
    op.create_index(
        "ix_connector_configurations_connector_id", "connector_configurations", ["connector_id"], unique=True
    )


def downgrade() -> None:
    op.drop_index("ix_connector_configurations_connector_id", table_name="connector_configurations")
    op.create_index("ix_connector_configurations_connector_id", "connector_configurations", ["connector_id"])
    op.create_unique_constraint(
        "uq_connector_configurations_connector_id", "connector_configurations", ["connector_id"]
    )
    op.create_unique_constraint("uq_sessions_token_hash", "sessions", ["token_hash"])
    op.create_unique_constraint("uq_users_email", "users", ["email"])
