# SPDX-License-Identifier: AGPL-3.0-or-later
"""rpg_core 029: a person who fights with only the weapons they carry (operator, 2026-12-22, via
Zephyrex VTT, for fights such as The Tavern Start's fists-only brawl): combat leaves out their stat
block's manufactured weapons. Inspector-guarded."""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "029_rpg_core_weapons_carried"
down_revision: Union[str, None] = "028_rpg_core_party_sightings"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    if "weapons_carried_only" not in {column["name"] for column in sa.inspect(op.get_bind()).get_columns("persons")}:
        with op.batch_alter_table("persons") as batch:
            batch.add_column(sa.Column("weapons_carried_only", sa.Boolean(), nullable=True, comment="In combat they have only the weapons they carry, none of their stat block's manufactured ones; none is no"))


def downgrade() -> None:
    with op.batch_alter_table("persons") as batch:
        batch.drop_column("weapons_carried_only")
