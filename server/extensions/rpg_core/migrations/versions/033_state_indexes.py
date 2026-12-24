# SPDX-License-Identifier: AGPL-3.0-or-later
"""rpg_core 033: indexes for what a campaign's state is read by (Zephyrex RPG, 2026-12-24:
export_state runs as each turn starts). Its items by the faction that owns them, and what its people
learned and where they moved by campaign; removing a campaign reads the same.

Built without a write lock on Postgres; each is left alone where it is there already."""

from typing import Sequence, Union

from zephyrex.database.migrations.IndexOps import create_index, drop_index

revision: str = "033_rpg_core_state_indexes"
down_revision: Union[str, None] = "032_rpg_core_scope_indexes"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

INDEXES: tuple[tuple[str, str, tuple[str, ...]], ...] = (
    ("ix_item_instances_owner_faction_id", "item_instances", ("owner_faction_id",)),
    ("ix_known_facts_campaign_id", "known_facts", ("campaign_id",)),
    ("ix_person_moves_campaign_id", "person_moves", ("campaign_id",)),
)


def upgrade() -> None:
    for name, table, columns in INDEXES:
        create_index(name, table, columns)


def downgrade() -> None:
    for name, table, _columns in reversed(INDEXES):
        drop_index(name, table)
