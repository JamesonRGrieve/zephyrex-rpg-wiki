# SPDX-License-Identifier: AGPL-3.0-or-later
"""rpg_core 026: a campaign's overlay on a setting record (operator, 2026-11-30: "Build the
overlay").

``campaign_overlays``: one campaign's entry and links for one of its setting's canon records, canon
itself left as every campaign shares it. Inspector-guarded."""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "026_rpg_core_campaign_overlays"
down_revision: Union[str, None] = "025_rpg_core_item_owner_faction"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TABLE_INFO = {"extension": "rpg_core"}


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    if "campaign_overlays" not in set(inspector.get_table_names()):
        op.create_table(
            "campaign_overlays",
            sa.Column("campaign_id", sa.String(), sa.ForeignKey("campaigns.id"), nullable=True, comment="The campaign whose overlay it is"),
            sa.Column("target_entity_type", sa.String(), nullable=True, comment="The canon record's type: contract/wiki.json entity_types"),
            sa.Column("target_entity_id", sa.String(), nullable=True, comment="The canon record it overlays"),
            sa.Column("entry", sa.String(), nullable=True, comment="The record's entry as the campaign reads it (Plate JSON text); none: canon's"),
            sa.Column("description", sa.String(), nullable=True, comment="The overlay entry's plain-text copy"),
            sa.Column("links", sa.String(), nullable=True, comment="JSON [{name, target_entity_type, target_entity_id}]: the names the campaign resolves"),
            sa.Column("created_by_user_id", sa.String(), sa.ForeignKey("users.id"), nullable=True, comment="Optional foreign key to UserModel"),
            sa.Column("updated_by_user_id", sa.String(), sa.ForeignKey("users.id"), nullable=True, comment="Optional foreign key to UserModel"),
            sa.Column("id", sa.String(), nullable=False),
            sa.Column("created_at", sa.DateTime(), nullable=True),
            sa.Column("updated_at", sa.DateTime(), nullable=True),
            sa.Column("deleted_by_user_id", sa.String(), nullable=True),
            sa.Column("deleted_at", sa.DateTime(), nullable=True),
            sa.PrimaryKeyConstraint("id"),
            comment="A campaign's overlay on one of its setting's canon records: its entry and links as that campaign reads them.",
            info=TABLE_INFO,
        )
    indexes = {index["name"] for index in sa.inspect(op.get_bind()).get_indexes("campaign_overlays")}
    if "ix_campaign_overlays_campaign_id" not in indexes:
        op.create_index("ix_campaign_overlays_campaign_id", "campaign_overlays", ["campaign_id"])
    if "ix_campaign_overlays_target_entity_id" not in indexes:
        op.create_index("ix_campaign_overlays_target_entity_id", "campaign_overlays", ["target_entity_id"])


def downgrade() -> None:
    op.drop_index("ix_campaign_overlays_target_entity_id", table_name="campaign_overlays")
    op.drop_index("ix_campaign_overlays_campaign_id", table_name="campaign_overlays")
    op.drop_table("campaign_overlays")
