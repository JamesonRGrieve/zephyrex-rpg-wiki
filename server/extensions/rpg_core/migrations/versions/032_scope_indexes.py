# SPDX-License-Identifier: AGPL-3.0-or-later
"""rpg_core 032: indexes for what a campaign's or a setting's reads filter by (Zephyrex RPG,
2026-12-24: dev's database read taxons and world_keys whole, billions of rows).

- ``campaign_id`` and ``setting_id`` on every world table rpg_core scopes. Some databases have
  some of them already, under these names: those stay.
- ``taxons.kind``: era_excluded reads the eras.
- ``world_keys`` by campaign, and by setting then campaign (a campaign's copies carry its setting
  too, so the setting alone would not pick out its canon): find_items looks for a word inside a
  key, which no index on the key serves.

Built without a write lock on Postgres; each is left alone where it is there already."""

from typing import Sequence, Union

from zephyrex.database.migrations.IndexOps import create_index, drop_index

revision: str = "032_rpg_core_scope_indexes"
down_revision: Union[str, None] = "031_rpg_core_campaign_start_key"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

SCOPED = ("persons", "locations", "factions", "items", "journals", "hooks", "taxons", "statuses", "property_kits")
INDEXES: tuple[tuple[str, str, tuple[str, ...]], ...] = (
    *((f"ix_{table}_{column}", table, (column,)) for table in SCOPED for column in ("campaign_id", "setting_id")),
    ("ix_taxons_kind", "taxons", ("kind",)),
    ("ix_world_keys_campaign_id", "world_keys", ("campaign_id",)),
    ("ix_world_keys_setting_id_campaign_id", "world_keys", ("setting_id", "campaign_id")),
)


def upgrade() -> None:
    for name, table, columns in INDEXES:
        create_index(name, table, columns)


def downgrade() -> None:
    for name, table, _columns in reversed(INDEXES):
        drop_index(name, table)
