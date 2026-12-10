"""Create the relational fleet inventory and active assignments."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy import text

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "vehicles",
        sa.Column("id", sa.String(length=64), primary_key=True),
        sa.Column("plate", sa.String(length=24), nullable=False, unique=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )
    op.create_table(
        "drivers",
        sa.Column("id", sa.String(length=64), primary_key=True),
        sa.Column("full_name", sa.String(length=160), nullable=False),
        sa.Column(
            "employee_number", sa.String(length=64), nullable=False, unique=True
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )
    op.create_table(
        "assignments",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column(
            "vehicle_id",
            sa.String(length=64),
            sa.ForeignKey("vehicles.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "driver_id",
            sa.String(length=64),
            sa.ForeignKey("drivers.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "started_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index(
        "uq_assignments_active_vehicle",
        "assignments",
        ["vehicle_id"],
        unique=True,
        postgresql_where=text("ended_at IS NULL"),
    )
    op.create_index(
        "uq_assignments_active_driver",
        "assignments",
        ["driver_id"],
        unique=True,
        postgresql_where=text("ended_at IS NULL"),
    )


def downgrade():
    op.drop_index("uq_assignments_active_driver", table_name="assignments")
    op.drop_index("uq_assignments_active_vehicle", table_name="assignments")
    op.drop_table("assignments")
    op.drop_table("drivers")
    op.drop_table("vehicles")
