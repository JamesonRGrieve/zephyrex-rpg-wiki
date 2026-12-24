# SPDX-License-Identifier: AGPL-3.0-or-later
"""The scope indexes (rpg_core 032 and 033, world_narrative 004) on a real Postgres: the migrations run as
Alembic runs them, and the planner stops reading taxons, world_keys and hook_dependencies whole
(Zephyrex RPG, 2026-12-24: billions of rows on dev). Skipped where LoreSearch_postgres_test is."""

import importlib.util
from collections.abc import Iterator
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import MetaData, Table, create_engine, or_, select, text
from zephyrex.extensions.rpg_core.BLL_RPGCore import KEY_BATCH, keys_within  # type: ignore[import-not-found]
from zephyrex.extensions.rpg_core.LoreSearch_postgres_test import session  # type: ignore[import-not-found]  # noqa: F401 - its cluster

EXTENSIONS = Path(__file__).parents[1]
MIGRATIONS = ("rpg_core/migrations/versions/032_scope_indexes.py", "rpg_core/migrations/versions/033_state_indexes.py", "world_narrative/migrations/versions/004_hook_edge_index.py")
AUDIT = "id text PRIMARY KEY DEFAULT gen_random_uuid()::text, created_at timestamp DEFAULT now(), updated_at timestamp, deleted_at timestamp"
# 600 playthroughs of one setting, each with its copies of the same names, beside the setting's canon.
TABLES = (
    f"CREATE TABLE world_keys ({AUDIT}, key text, target_entity_type text, target_entity_id text, campaign_id text, setting_id text)",
    "INSERT INTO world_keys (key, target_entity_type, target_entity_id, campaign_id, setting_id) SELECT 'name ' || k, 'item', gen_random_uuid()::text, 'campaign ' || c, 'setting' FROM generate_series(1, 600) c, generate_series(1, 130) k",
    "INSERT INTO world_keys (key, target_entity_type, target_entity_id, setting_id) SELECT 'canon ' || k, 'item', gen_random_uuid()::text, 'setting' FROM generate_series(1, 3000) k",
    "INSERT INTO world_keys (key, target_entity_type, target_entity_id, setting_id) SELECT 'canon ' || k, 'item', gen_random_uuid()::text, 'another setting' FROM generate_series(1, 5000) k",
    "CREATE INDEX ix_world_keys_key_campaign_id ON world_keys (key, campaign_id)",
    f"CREATE TABLE taxons ({AUDIT}, name text, kind text, campaign_id text, setting_id text)",
    "INSERT INTO taxons (name, kind, campaign_id, setting_id) SELECT 'tag ' || t, 'tag', 'campaign ' || c, 'setting' FROM generate_series(1, 600) c, generate_series(1, 35) t",
    "INSERT INTO taxons (name, kind, setting_id) SELECT 'era ' || t, 'era', 'setting' FROM generate_series(1, 8) t",
    f"CREATE TABLE item_instances ({AUDIT}, owner_person_id text, owner_faction_id text)",
    "INSERT INTO item_instances (owner_person_id, owner_faction_id) SELECT CASE WHEN i % 50 > 0 THEN 'person ' || i % 5000 END, CASE WHEN i % 50 = 0 THEN 'faction ' || i % 300 END FROM generate_series(1, 75000) i",
    f"CREATE TABLE known_facts ({AUDIT}, person_id text, campaign_id text)",
    "INSERT INTO known_facts (person_id, campaign_id) SELECT 'person ' || f, 'campaign ' || f % 600 FROM generate_series(1, 20000) f",
    # As a hook table grows: at dev's 168 rows a whole read is the cheaper one.
    f"CREATE TABLE hook_dependencies ({AUDIT}, parent_hook_id text, child_hook_id text, UNIQUE (parent_hook_id, child_hook_id))",
    "INSERT INTO hook_dependencies (parent_hook_id, child_hook_id) SELECT 'parent ' || h, 'child ' || h FROM generate_series(1, 20000) h",
)


def _upgrade(connection: Any, path: str) -> None:
    """The migration's upgrade, in a transaction of its own as the framework runs it."""
    spec = importlib.util.spec_from_file_location("migration", EXTENSIONS / path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    context = MigrationContext.configure(connection, opts={"transaction_per_migration": True})
    with context.begin_transaction(_per_migration=True), Operations.context(context):
        module.upgrade()


@pytest.fixture(scope="module")
def plans(session: Any) -> Iterator[tuple[dict[str, str], dict[str, str], Any]]:  # noqa: F811 - the fixture
    """Each read's plan before the migrations and after them, and the engine."""
    cluster = session.get_bind().engine
    with cluster.connect().execution_options(isolation_level="AUTOCOMMIT") as connection:
        connection.execute(text("CREATE DATABASE scopes"))
    engine = create_engine(cluster.url.set(database="scopes"))
    try:
        with engine.begin() as connection:
            for statement in TABLES:
                connection.execute(text(statement))
        with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as connection:
            connection.execute(text("VACUUM ANALYZE"))
        metadata = MetaData()
        keys, taxons, edges, instances, facts = (Table(name, metadata, autoload_with=engine) for name in ("world_keys", "taxons", "hook_dependencies", "item_instances", "known_facts"))
        reach = keys_within(SimpleNamespace(DB=keys.c), ["campaign 7", "the scenario"], "setting", unset=True)
        reads = {
            "a word inside a key": select(keys).where(or_(keys.c.key.contains("lamp"), keys.c.key.contains("cup")), keys.c.target_entity_type == "item", reach),
            "a long text's words": select(keys).where(keys.c.key.in_([f"name {one}" for one in range(KEY_BATCH)]), reach),
            "the eras": select(taxons).where(taxons.c.kind == "era"),
            "a campaign's tags": select(taxons).where(taxons.c.campaign_id == "campaign 7"),
            "what hooks wait on": select(edges).where(edges.c.child_hook_id.in_(["child 7", "child 8"])),
            "what factions own": select(instances).where(instances.c.owner_faction_id.in_(["faction 50", "faction 100"])),
            "what a campaign learned": select(facts).where(facts.c.campaign_id == "campaign 7"),
        }

        def explained() -> dict[str, str]:
            with engine.connect() as connection:
                return {
                    name: "\n".join(row[0] for row in connection.exec_driver_sql(f"EXPLAIN {read.where(read.selected_columns.deleted_at.is_(None)).compile(engine, compile_kwargs={'literal_binds': True})}"))
                    for name, read in reads.items()
                }

        before = explained()
        for path in MIGRATIONS * 2:  # and again: what is there is left alone
            with engine.connect() as connection:
                _upgrade(connection, path)
        yield before, explained(), engine
    finally:
        engine.dispose()


def test_no_scoped_read_reads_its_table_whole(plans: Any) -> None:
    before, after, _engine = plans
    # The reads were whole ones until now (the long text's may already have used the key's index).
    for name in ("a word inside a key", "the eras", "a campaign's tags", "what hooks wait on", "what factions own", "what a campaign learned"):
        assert "Seq Scan" in before[name], (name, before[name])
    for name, plan in after.items():
        assert "Seq Scan" not in plan, (name, plan)


def test_the_indexes_are_built_and_valid(plans: Any) -> None:
    _before, _after, engine = plans
    with engine.connect() as connection:
        held = {row[0]: row[1] for row in connection.execute(text("SELECT indexrelid::regclass::text, indisvalid FROM pg_index WHERE indrelid::regclass::text IN ('world_keys', 'taxons', 'hook_dependencies')"))}
    assert all(held.values()), held
    assert {"ix_world_keys_campaign_id", "ix_world_keys_setting_id_campaign_id", "ix_taxons_kind", "ix_taxons_campaign_id", "ix_taxons_setting_id", "ix_hook_dependencies_child_hook_id"} <= set(held)
