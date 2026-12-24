# SPDX-License-Identifier: AGPL-3.0-or-later
"""world_narrative 004: ``hook_dependencies`` by its child (Zephyrex RPG, 2026-12-24): what a hook
waits on is read by the child, and the table's unique edge leads with the parent."""

from typing import Sequence, Union

from zephyrex.database.migrations.IndexOps import create_index, drop_index

revision: str = "004_world_narrative_hook_edge"
down_revision: Union[str, None] = "003_world_narrative_state"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    create_index("ix_hook_dependencies_child_hook_id", "hook_dependencies", ("child_hook_id",))


def downgrade() -> None:
    drop_index("ix_hook_dependencies_child_hook_id", "hook_dependencies")
