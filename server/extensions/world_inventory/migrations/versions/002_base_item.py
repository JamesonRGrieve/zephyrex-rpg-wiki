# SPDX-License-Identifier: AGPL-3.0-or-later
"""world_inventory 002: ``items.base_item_id``, the plain item a named one is (Grull's Morningstar is
a Morningstar), so rules that know only the plain one can use it (Zephyrex VTT, 2026-12-07).
Inspector-guarded."""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "002_world_inventory_base_item"
down_revision: Union[str, None] = "001_world_inventory_initial"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    columns = {column["name"] for column in sa.inspect(op.get_bind()).get_columns("items")}
    if "base_item_id" not in columns:
        op.add_column("items", sa.Column("base_item_id", sa.String(), nullable=True, comment="FK → items.id; the plain item it is one of (Grull's Morningstar: a Morningstar), for rules that know only the plain one"))


def downgrade() -> None:
    op.drop_column("items", "base_item_id")
