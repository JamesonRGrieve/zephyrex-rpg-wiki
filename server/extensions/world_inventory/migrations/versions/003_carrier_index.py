# SPDX-License-Identifier: AGPL-3.0-or-later
"""world_inventory 003: ``entity_inventories`` by its carrier's id alone (Zephyrex RPG, 2026-12-24):
what people carry and what lies in a place are read so, and the index there leads with the type.
A database that has it already keeps it."""

from typing import Sequence, Union

from zephyrex.database.migrations.IndexOps import create_index, drop_index

revision: str = "003_world_inventory_carrier"
down_revision: Union[str, None] = "002_world_inventory_base_item"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    create_index("ix_entity_inventories_target_entity_id", "entity_inventories", ("target_entity_id",))


def downgrade() -> None:
    drop_index("ix_entity_inventories_target_entity_id", "entity_inventories")
