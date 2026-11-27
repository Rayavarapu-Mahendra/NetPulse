"""add optional location to devices

Revision ID: 0002_add_device_location
Revises: 0001_create_devices_alerts
"""
from alembic import op
import sqlalchemy as sa

revision = "0002_add_device_location"
down_revision = "0001_create_devices_alerts"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("devices", sa.Column("location", sa.String(length=255), nullable=True))


def downgrade() -> None:
    op.drop_column("devices", "location")
