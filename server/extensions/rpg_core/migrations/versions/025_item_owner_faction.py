# SPDX-License-Identifier: AGPL-3.0-or-later
"""rpg_core 025: an item owned by a faction (operator, 2026-11-29: "the system should model item
ownership so that theft is appropriately reacted to"): owner_faction_id on world_inventory's
``item_instances``, with its real foreign key. Inspector-guarded."""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "025_rpg_core_item_owner_faction"
down_revision: Union[str, None] = "024_rpg_core_invariants"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    if "owner_faction_id" not in {column["name"] for column in sa.inspect(op.get_bind()).get_columns("item_instances")}:
        with op.batch_alter_table("item_instances") as batch:
            batch.add_column(sa.Column("owner_faction_id", sa.String(), nullable=True, comment="Optional foreign key to FactionModel"))
            batch.create_foreign_key("fk_item_instances_owner_faction_id_factions", "factions", ["owner_faction_id"], ["id"])


def downgrade() -> None:
    with op.batch_alter_table("item_instances") as batch:
        batch.drop_constraint("fk_item_instances_owner_faction_id_factions", type_="foreignkey")
        batch.drop_column("owner_faction_id")
