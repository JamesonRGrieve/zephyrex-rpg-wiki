# SPDX-License-Identifier: AGPL-3.0-or-later
"""rpg_core 030: world_keys is read by key within a campaign (Zephyrex RPG, 2026-12-22: a name every
playthrough copies has a key per campaign). An index on key and campaign_id takes the place of the
one on key alone, which it also serves. Inspector-guarded."""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "030_rpg_core_world_key_scope"
down_revision: Union[str, None] = "029_rpg_core_weapons_carried"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _indexes() -> set[str]:
    return {str(index["name"]) for index in sa.inspect(op.get_bind()).get_indexes("world_keys")}


def upgrade() -> None:
    held = _indexes()
    if "ix_world_keys_key_campaign_id" not in held:
        op.create_index("ix_world_keys_key_campaign_id", "world_keys", ["key", "campaign_id"])
    if "ix_world_keys_key" in held:
        op.drop_index("ix_world_keys_key", table_name="world_keys")


def downgrade() -> None:
    held = _indexes()
    if "ix_world_keys_key" not in held:
        op.create_index("ix_world_keys_key", "world_keys", ["key"])
    if "ix_world_keys_key_campaign_id" in held:
        op.drop_index("ix_world_keys_key_campaign_id", table_name="world_keys")
