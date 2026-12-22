# SPDX-License-Identifier: AGPL-3.0-or-later
"""rpg_core 031: a start can be asked for again safely (Zephyrex RPG, 2026-12-22: a gateway's 504
lost the answer while the copy ran on).

``campaign_starts`` gains ``start_key``, the starter's own key for the start, unique per person; the
starts already made have none and don't clash. Inspector-guarded."""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "031_rpg_core_campaign_start_key"
down_revision: Union[str, None] = "030_rpg_core_world_key_scope"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

INDEX = "ix_campaign_starts_creator_key"


def _held() -> tuple[set[str], set[str]]:
    inspector = sa.inspect(op.get_bind())
    columns = {str(column["name"]) for column in inspector.get_columns("campaign_starts")}
    return columns, {str(index["name"]) for index in inspector.get_indexes("campaign_starts")}


def upgrade() -> None:
    columns, indexes = _held()
    if "start_key" not in columns:
        op.add_column("campaign_starts", sa.Column("start_key", sa.String(), nullable=True, comment="The starter's own key for it, so a repeated request finds it; unique per person"))
    if INDEX not in indexes:
        op.create_index(INDEX, "campaign_starts", ["created_by_user_id", "start_key"], unique=True)


def downgrade() -> None:
    columns, indexes = _held()
    if INDEX in indexes:
        op.drop_index(INDEX, table_name="campaign_starts")
    if "start_key" in columns:
        op.drop_column("campaign_starts", "start_key")
