# SPDX-License-Identifier: AGPL-3.0-or-later
"""The wiki's migrations, run the way production runs them: the app boots on a fresh database
(conftest's temp DATABASE_PATH), the framework runs every extension's migrations, and genealogy's
persons table ends up with the columns rpg_core injects, as the others with theirs (operator,
2026-11-20: keep real FKs)."""

import glob
import os
import sqlite3
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from rpg_wiki_app import create

INJECTED = {
    "persons": {"kind", "campaign_id", "user_id", "location_id", "entry", "setting_id", "canon_level", "is_template", "aliases", "keywords", "voice", "lore", "provenance", "source", "picture_url", "routine", "motivations"},
    "property_kits": {"campaign_id", "setting_id"},
    "campaigns": {"setting_id", "provenance", "source", "is_scenario", "scenario_id", "clock_minutes", "backend", "foundry_world_id"},
    "locations": {"campaign_id", "setting_id", "canon_level", "is_template", "aliases", "keywords", "lore", "provenance", "source", "picture_url"},
    "factions": {"campaign_id", "setting_id", "canon_level", "is_template", "aliases", "keywords", "lore", "provenance", "source", "picture_url"},
    "items": {"campaign_id", "setting_id", "canon_level", "is_template", "aliases", "keywords", "lore", "provenance", "source", "picture_url"},
    "journals": {"campaign_id", "setting_id", "canon_level", "is_template", "aliases", "keywords", "lore", "provenance", "source", "picture_url"},
    "hooks": {"campaign_id", "setting_id", "canon_level", "is_template", "aliases", "keywords", "lore", "provenance", "source", "picture_url"},
    "taxons": {"campaign_id", "setting_id", "canon_level"},
    "statuses": {"campaign_id", "setting_id", "canon_level"},
    "relationships": {"faction_id", "target_faction_id", "colour", "mirror_relationship_id"},
    "item_instances": {"owner_faction_id"},
}
FOREIGN_KEYS = {
    ("campaign_overlays", "campaign_id"): "campaigns",
    ("item_instances", "owner_faction_id"): "factions",
    ("persons", "setting_id"): "settings",
    ("locations", "setting_id"): "settings",
    ("factions", "setting_id"): "settings",
    ("items", "setting_id"): "settings",
    ("journals", "setting_id"): "settings",
    ("hooks", "setting_id"): "settings",
    ("taxons", "setting_id"): "settings",
    ("statuses", "setting_id"): "settings",
    ("campaigns", "setting_id"): "settings",
    ("campaigns", "scenario_id"): "campaigns",
    ("property_kits", "setting_id"): "settings",
    ("property_kits", "campaign_id"): "campaigns",
    ("persons", "campaign_id"): "campaigns",
    ("persons", "location_id"): "locations",
    ("persons", "user_id"): "users",
    ("locations", "campaign_id"): "campaigns",
    ("locations", "associated_person_id"): "persons",
    ("items", "campaign_id"): "campaigns",
    ("journals", "campaign_id"): "campaigns",
    ("journals", "author_person_id"): "persons",
    ("hooks", "campaign_id"): "campaigns",
    ("hooks", "giver_person_id"): "persons",
    ("hooks", "giver_faction_id"): "factions",
    ("hook_dependencies", "parent_hook_id"): "hooks",
    ("hook_dependencies", "child_hook_id"): "hooks",
    ("person_hooks", "person_id"): "persons",
    ("person_hooks", "hook_id"): "hooks",
    ("faction_hooks", "faction_id"): "factions",
    ("faction_hooks", "hook_id"): "hooks",
    ("taxons", "campaign_id"): "campaigns",
    ("hooks", "resolved_journal_id"): "journals",
    ("dispositions", "person_id"): "persons",
    ("dispositions", "trigger_hook_id"): "hooks",
    ("relation_influences", "relationship_id"): "relationships",
    ("relation_influences", "hook_id"): "hooks",
    ("taxons", "parent_id"): "taxons",
    ("entity_taxons", "taxon_id"): "taxons",
    ("statuses", "campaign_id"): "campaigns",
    ("entity_statuses", "status_id"): "statuses",
    ("relationships", "faction_id"): "factions",
    ("relationships", "target_faction_id"): "factions",
    ("relationships", "mirror_relationship_id"): "relationships",
}


# The wiki's own extensions: each directory beside this one with a manifest (wiki_shared is a plain
# package; rpg_log stays in the repo, unloaded).
EXTENSIONS_ROOT = Path(__file__).parents[1]
OWN = sorted(path.parent.name for path in EXTENSIONS_ROOT.glob("*/manifest.toml") if path.parent.name != "rpg_log")
DECLARED: dict[str, dict[str, set[str]]] = {}


@pytest.fixture(scope="module")
def database() -> Iterator[sqlite3.Connection]:
    app = create()
    with TestClient(app):
        pass
    # Every table and column the wiki's models declare, by owning extension.
    for table in app.state.model_registry.database_manager.Base.metadata.sorted_tables:
        owner = table.info.get("extension")
        if owner in OWN:
            DECLARED.setdefault(owner, {})[table.name] = {column.name for column in table.columns}
    name = os.environ["DATABASE_NAME"]
    files = glob.glob(os.path.join(os.environ["DATABASE_PATH"], f"{name}*.db"))
    assert files, f"no database file for {name} in {os.environ['DATABASE_PATH']}"
    connection = sqlite3.connect(files[0])
    yield connection
    connection.close()


def test_the_injected_columns_are_on_their_tables(database: sqlite3.Connection) -> None:
    for table, columns in INJECTED.items():
        present = {row[1] for row in database.execute(f"PRAGMA table_info({table})")}
        assert columns <= present, (table, columns - present)


def test_the_injected_references_are_real_foreign_keys(database: sqlite3.Connection) -> None:
    for (table, column), target in FOREIGN_KEYS.items():
        keys = {(row[3], row[2]) for row in database.execute(f"PRAGMA foreign_key_list({table})")}
        assert (column, target) in keys, (table, column, target, keys)


def test_what_a_scope_reads_by_is_indexed(database: sqlite3.Connection) -> None:
    """Zephyrex RPG, 2026-12-24: dev read whole tables for want of these."""
    scoped = ("persons", "locations", "factions", "items", "journals", "hooks", "taxons", "statuses", "property_kits")
    wanted = {(table, (column,)) for table in scoped for column in ("campaign_id", "setting_id")}
    wanted |= {("taxons", ("kind",)), ("world_keys", ("campaign_id",)), ("world_keys", ("setting_id", "campaign_id")), ("world_keys", ("key", "campaign_id")), ("hook_dependencies", ("child_hook_id",)), ("entity_inventories", ("target_entity_id",)), ("item_instances", ("owner_faction_id",)), ("known_facts", ("campaign_id",)), ("person_moves", ("campaign_id",))}
    held = {
        (table, tuple(column[2] for column in database.execute(f"PRAGMA index_info({index[1]})")))
        for table in {name for name, _columns in wanted}
        for index in database.execute(f"PRAGMA index_list({table})")
    }
    assert wanted <= held, wanted - held


def test_every_wiki_extension_ships_migrations() -> None:
    """The framework builds tables from the models only for an extension with no migration files at
    all (create_unmigrated_extension_tables), and soon refuses to boot outside tests when a table has
    none: every wiki extension has its own Alembic history."""
    missing = [name for name in OWN if not list((EXTENSIONS_ROOT / name / "migrations" / "versions").glob("*.py"))]
    assert not missing, f"extensions without migrations: {missing}"


def test_the_migrations_build_every_declared_table_and_column(database: sqlite3.Connection) -> None:
    """With migrations in every extension (above), no table comes from the models: so every table
    and column a wiki model declares (injected columns included) exists only if a migration made it."""
    assert DECLARED, "no wiki tables found in the models' metadata"
    gaps: list[str] = []
    for owner, tables in sorted(DECLARED.items()):
        for table, columns in sorted(tables.items()):
            present = {row[1] for row in database.execute(f"PRAGMA table_info({table})")}
            if not present:
                gaps.append(f"{owner}: no table {table}")
            elif columns - present:
                gaps.append(f"{owner}: {table} lacks {sorted(columns - present)}")
    assert not gaps, gaps


def test_each_extension_owns_its_tables(database: sqlite3.Connection) -> None:
    tables = {row[0] for row in database.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
    assert {"campaigns", "locations", "factions", "items", "item_instances", "entity_inventories", "journals", "entity_posts", "hooks", "hook_dependencies", "person_hooks", "faction_hooks", "taxons", "entity_taxons", "statuses", "entity_statuses", "dispositions", "relation_influences", "settings", "property_kits", "campaign_overlays"} <= tables


def test_settings_006_indexes_unique_slugs_and_seeds_the_systems_settings(database: sqlite3.Connection) -> None:
    from zephyrex.extensions.wiki_shared.Contract import SEED_SETTINGS  # type: ignore[import-not-found]

    unique = {row[1]: row[2] for row in database.execute("PRAGMA index_list('settings')")}
    assert unique.get("ix_settings_slug") == 1
    rows = dict(database.execute("SELECT slug, created_by_user_id FROM settings WHERE slug IS NOT NULL").fetchall())
    assert {one["slug"] for one in SEED_SETTINGS} <= set(rows)
    from zephyrex.lib.Environment import env

    assert {rows[one["slug"]] for one in SEED_SETTINGS} == {env("SYSTEM_ID")}


def test_hooks_002_keeps_a_create_all_table_and_adds_its_missing_columns() -> None:
    """vtt's rpg_state made ``hooks`` by create_all, without entry or giver_person_id: 002 keeps its
    rows and adds those columns, and creates only the tables that aren't there."""
    import importlib.util
    from pathlib import Path

    import sqlalchemy as sa
    from alembic.migration import MigrationContext
    from alembic.operations import Operations

    path = Path(__file__).parents[1] / "world_narrative" / "migrations" / "versions" / "002_hooks.py"
    spec = importlib.util.spec_from_file_location("world_narrative_002_hooks", path)
    assert spec is not None and spec.loader is not None
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)

    engine = sa.create_engine("sqlite://")
    with engine.begin() as connection:
        connection.execute(sa.text("CREATE TABLE hooks (id VARCHAR PRIMARY KEY, name VARCHAR, kind VARCHAR, giver_faction_id VARCHAR, deleted_at DATETIME)"))
        connection.execute(sa.text("INSERT INTO hooks (id, name, kind) VALUES ('h1', 'Slay the wyrm', 'major_quest')"))
        with Operations.context(MigrationContext.configure(connection)):
            migration.upgrade()
        inspector = sa.inspect(connection)
        assert {"entry", "giver_person_id"} <= {column["name"] for column in inspector.get_columns("hooks")}
        assert {"hook_dependencies", "person_hooks", "faction_hooks"} <= set(inspector.get_table_names())
        assert connection.execute(sa.text("SELECT name, kind FROM hooks")).all() == [("Slay the wyrm", "major_quest")]


def test_reality_019_renames_the_seeded_modern_in_place_and_keeps_every_other_setting() -> None:
    """Operator, 2026-11-23: Reality replaces Modern, and no instance loses a row: Modern becomes
    Reality with its id kept."""
    import importlib.util
    from pathlib import Path

    import sqlalchemy as sa
    from alembic.migration import MigrationContext
    from alembic.operations import Operations
    from zephyrex.lib.Environment import env

    path = Path(__file__).parent / "migrations" / "versions" / "019_reality.py"
    spec = importlib.util.spec_from_file_location("rpg_core_019_reality", path)
    assert spec is not None and spec.loader is not None
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)

    def settings_after(rows: list[tuple[str, str, str, str]]) -> list[tuple[str, str, str]]:
        engine = sa.create_engine("sqlite://")
        with engine.begin() as connection:
            connection.execute(sa.text("CREATE TABLE settings (id VARCHAR PRIMARY KEY, name VARCHAR, slug VARCHAR, created_by_user_id VARCHAR, created_at DATETIME, updated_at DATETIME)"))
            for row in rows:
                connection.execute(sa.text("INSERT INTO settings (id, name, slug, created_by_user_id) VALUES (:id, :name, :slug, :owner)"), dict(zip(("id", "name", "slug", "owner"), row)))
            with Operations.context(MigrationContext.configure(connection)):
                migration.upgrade()
                migration.upgrade()  # again: nothing more
            return sorted((str(one.id) if one.slug != "reality" or one.id in {r[0] for r in rows} else "new", one.slug, one.name) for one in connection.execute(sa.text("SELECT id, slug, name FROM settings")))

    system = env("SYSTEM_ID")
    assert settings_after([("m1", "Modern", "modern", system), ("w1", "Other", "other-ip", system)]) == [("m1", "reality", "Reality"), ("w1", "other-ip", "Other")]
    # A user's own "modern" is theirs: Reality is made beside it.
    assert settings_after([("u1", "Modern", "modern", "someone")]) == [("new", "reality", "Reality"), ("u1", "modern", "Modern")]
    assert settings_after([]) == [("new", "reality", "Reality")]


def test_an_empty_database_boots_with_foreign_keys_enforced(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """The private instance's first boot: a database file that has never existed, no seed data, and
    SQLite enforcing foreign keys (the framework turns them on per connection). The framework makes
    ROOT, SYSTEM and TEMPLATE before the extensions' migrations, so 006's settings, written as
    SYSTEM's, point at a real user, and no row anywhere breaks a reference."""
    from zephyrex.lib.Environment import env

    monkeypatch.setenv("DATABASE_PATH", str(tmp_path))
    monkeypatch.setenv("DATABASE_NAME", "first_boot")
    monkeypatch.setenv("SEED_DATA", "false")
    with TestClient(create()):
        pass
    files = glob.glob(str(tmp_path / "first_boot*.db"))
    assert files, f"no database file for first_boot in {tmp_path}"
    connection = sqlite3.connect(files[0])
    try:
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []
        users = {row[0] for row in connection.execute("SELECT id FROM users")}
        assert {env("ROOT_ID"), env("SYSTEM_ID"), env("TEMPLATE_ID")} <= users
        creators = {row[0] for row in connection.execute("SELECT DISTINCT created_by_user_id FROM settings")}
        assert creators and creators <= users
    finally:
        connection.close()
