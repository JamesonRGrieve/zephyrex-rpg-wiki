# SPDX-License-Identifier: AGPL-3.0-or-later
"""rpg_core 028: where a campaign's party last saw each person (operator, 2026-12-04, via Zephyrex
VTT: last known location only, and people never seen not shown at all).

``party_sightings``: one row per campaign and person, the latest sighting. Inspector-guarded."""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "028_rpg_core_party_sightings"
down_revision: Union[str, None] = "027_rpg_core_campaign_start_job"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TABLE_INFO = {"extension": "rpg_core"}


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    if "party_sightings" not in set(inspector.get_table_names()):
        op.create_table(
            "party_sightings",
            sa.Column("campaign_id", sa.String(), sa.ForeignKey("campaigns.id"), nullable=True, comment="FK → campaigns.id; the party's campaign"),
            sa.Column("person_id", sa.String(), sa.ForeignKey("persons.id"), nullable=True, comment="FK → persons.id; who was seen"),
            sa.Column("location_id", sa.String(), sa.ForeignKey("locations.id"), nullable=True, comment="FK → locations.id; where they were last seen"),
            sa.Column("seen_at", sa.DateTime(), nullable=True, comment="When the party last saw them (UTC)"),
            sa.Column("created_by_user_id", sa.String(), sa.ForeignKey("users.id"), nullable=True, comment="Optional foreign key to UserModel"),
            sa.Column("updated_by_user_id", sa.String(), sa.ForeignKey("users.id"), nullable=True, comment="Optional foreign key to UserModel"),
            sa.Column("id", sa.String(), nullable=False),
            sa.Column("created_at", sa.DateTime(), nullable=True),
            sa.Column("updated_at", sa.DateTime(), nullable=True),
            sa.Column("deleted_by_user_id", sa.String(), nullable=True),
            sa.Column("deleted_at", sa.DateTime(), nullable=True),
            sa.PrimaryKeyConstraint("id"),
            comment="Where a campaign's party last saw a person: one row per campaign and person.",
            info=TABLE_INFO,
        )
    indexes = {index["name"] for index in sa.inspect(op.get_bind()).get_indexes("party_sightings")}
    if "ix_party_sightings_campaign_id" not in indexes:
        op.create_index("ix_party_sightings_campaign_id", "party_sightings", ["campaign_id"])
    if "ix_party_sightings_person_id" not in indexes:
        op.create_index("ix_party_sightings_person_id", "party_sightings", ["person_id"])


def downgrade() -> None:
    op.drop_index("ix_party_sightings_person_id", table_name="party_sightings")
    op.drop_index("ix_party_sightings_campaign_id", table_name="party_sightings")
    op.drop_table("party_sightings")
