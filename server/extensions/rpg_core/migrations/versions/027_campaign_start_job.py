# SPDX-License-Identifier: AGPL-3.0-or-later
"""rpg_core 027: a campaign start is a framework background job (server-framework fb98c3b's
BackgroundJobMixinModel, under the operator's framework-first rule, 2026-12-04).

``campaign_starts`` gains ``heartbeat_at`` (when the job last showed it was alive) and ``result``
(what it made, as JSON). Its state, done, total, step and error columns are the mixin's already.
Inspector-guarded."""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "027_rpg_core_campaign_start_job"
down_revision: Union[str, None] = "026_rpg_core_campaign_overlays"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    columns = {column["name"] for column in sa.inspect(op.get_bind()).get_columns("campaign_starts")}
    if "heartbeat_at" not in columns:
        op.add_column("campaign_starts", sa.Column("heartbeat_at", sa.DateTime(), nullable=True, comment="When the job last showed it was alive"))
    if "result" not in columns:
        op.add_column("campaign_starts", sa.Column("result", sa.JSON(), nullable=True, comment="What the job made, once done"))


def downgrade() -> None:
    op.drop_column("campaign_starts", "result")
    op.drop_column("campaign_starts", "heartbeat_at")
