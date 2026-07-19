"""add position to user

Revision ID: a1b2c3d4e5f6
Revises: 93addb3dc4cd
Create Date: 2026-07-19 12:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "a1b2c3d4e5f6"
down_revision: Union[str, None] = "93addb3dc4cd"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("users", sa.Column("position", sa.String(100), nullable=False, server_default=""))


def downgrade() -> None:
    op.drop_column("users", "position")
