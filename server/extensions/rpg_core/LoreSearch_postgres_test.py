# SPDX-License-Identifier: AGPL-3.0-or-later
"""lore_search's Postgres rankings, and the embedding loop's one worker, on a real Postgres: a throwaway cluster of the machine's own
binaries, on a socket only. Skipped without the binaries, pg_trgm and unaccent, or a driver (the
server's own tests run on SQLite, where these queries never run)."""

import asyncio
import glob
import shutil
import subprocess
import tempfile
from collections.abc import Iterator
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session
from zephyrex.extensions.rpg_core import LoreSearch  # type: ignore[import-not-found]
from zephyrex.extensions.rpg_core.LoreSearch import SHORT_QUERY, OneWorker, _any_embedded, _scope, _text_ranked  # type: ignore[import-not-found]
from zephyrex.extensions.wiki_shared.LoreSql import DDL  # type: ignore[import-not-found]

ROWS = (
    ("brannoc", "Brannoc Two-Fists", "A dockhand paid to start a brawl.", "run"),
    ("tavern", "The Leaning Lantern", "A harbour tavern of crooked beams.", "run"),
    ("ledger", "The Ledger", "Lists every harbour debt.", "run"),
    ("canon", "The Lighthouse", "Its keeper counts harbour boats: harbour pilots, harbour tugs.", None),
    ("other", "Brannoc Two-Fists", "A dockhand of the harbour tavern.", "another run"),
)
TURN = "She sets her cup down and listens to the rain on the shutters for a while. " * 3 + "The dockhand from the harbour glares at her."


@pytest.fixture(scope="module")
def session() -> Iterator[Any]:
    pytest.importorskip("psycopg")
    found = sorted(glob.glob("/usr/lib/postgresql/*/bin/initdb"))
    if not found:
        pytest.skip("no Postgres binaries on this machine")
    binaries = Path(found[-1]).parent
    home = Path(tempfile.mkdtemp(prefix="pg"))
    started = False
    try:
        subprocess.run([binaries / "initdb", "-D", home / "data", "-U", "lore", "-A", "trust", "-E", "UTF8", "--locale=C", "--no-sync"], check=True, capture_output=True)
        subprocess.run([binaries / "pg_ctl", "-D", home / "data", "-l", home / "log", "-w", "-o", f"-k {home} -c listen_addresses= -c fsync=off", "start"], check=True, stdout=subprocess.DEVNULL)
        started = True
        engine = create_engine(f"postgresql+psycopg://lore@/postgres?host={home}")
        with Session(engine) as connection:
            available = {row[0] for row in connection.execute(text("SELECT name FROM pg_available_extensions"))}
            if not {"pg_trgm", "unaccent"} <= available:
                pytest.skip("Postgres here has no pg_trgm or unaccent")
            for name in ("pg_trgm", "unaccent"):
                connection.execute(text(f"CREATE EXTENSION {name}"))
            # The vector column as plain text: only its presence is read here.
            connection.execute(text("CREATE TABLE lore_chunks (id text, name text, text text, campaign_id text, setting_id text, game_system_id text, target_entity_type text, embedding text, deleted_at timestamp)"))
            for statement in DDL:
                if "embedding" not in statement:
                    connection.execute(text(statement))
            for one, name, passage, campaign in ROWS:
                connection.execute(
                    text("INSERT INTO lore_chunks (id, name, text, campaign_id, setting_id, target_entity_type) VALUES (:id, :name, :text, :campaign, 'coast', 'person')"),
                    {"id": one, "name": name, "text": passage, "campaign": campaign},
                )
            yield connection
        engine.dispose()
    finally:
        if started:
            subprocess.run([binaries / "pg_ctl", "-D", home / "data", "-m", "immediate", "-w", "stop"], check=False, stdout=subprocess.DEVNULL)
        shutil.rmtree(home, ignore_errors=True)


def _scoped() -> tuple[str, dict[str, Any]]:
    clause, params = _scope(SimpleNamespace(id="run", scenario_id=None, setting_id="coast", game_system_id=None), True)
    return f"FROM lore_chunks WHERE deleted_at IS NULL AND {clause}", params


def _searched(session: Any, query: str) -> tuple[dict[str, list[str]], dict[str, str]]:
    base, params = _scoped()
    rankings: dict[str, list[str]] = {}
    methods: dict[str, str] = {}
    assert _text_ranked(session, base, params, query, rankings, methods) == {"tsv", "embedding"}
    return rankings, methods


def test_a_turns_text_finds_passages_by_its_longest_words(session: Any) -> None:
    """Every word joined by AND, a turn's text could match nothing (Zephyrex RPG, 2026-12-22)."""
    assert len(TURN) > SHORT_QUERY
    rankings, methods = _searched(session, TURN)
    # The campaign's own first, however well the setting's canon matches.
    assert set(rankings["text"]) == {"brannoc", "tavern", "ledger", "canon"} and rankings["text"][-1] == "canon"
    assert "trigram" not in rankings and methods["trigram"].startswith("skipped:")


def test_a_short_text_wants_every_word_then_any(session: Any) -> None:
    assert _searched(session, "harbour tavern")[0]["text"] == ["tavern"]
    assert set(_searched(session, "harbour zeppelin")[0]["text"]) == {"tavern", "ledger", "canon"}
    assert _searched(session, "zeppelin")[0]["text"] == []
    # Nothing but short words is no search, not an error.
    assert _searched(session, "is it so?")[0]["text"] == []


def test_a_misspelt_name_is_found_in_a_short_text(session: Any) -> None:
    rankings, methods = _searched(session, "Where is Branoc Two Fists?")
    assert rankings["trigram"] == ["brannoc"] and methods["trigram"] == "used"


def test_whether_anything_in_scope_is_embedded(session: Any) -> None:
    base, params = _scoped()
    session.execute(text("UPDATE lore_chunks SET embedding = 'v' WHERE id = 'other'"))
    assert _any_embedded(session, base, params) is False
    session.execute(text("UPDATE lore_chunks SET embedding = 'v' WHERE id = 'canon'"))
    assert _any_embedded(session, base, params) is True


def test_one_worker_holds_the_job_until_its_connection_ends(session: Any) -> None:
    engine = session.get_bind()
    first, second = OneWorker("test:job"), OneWorker("test:job")
    other = OneWorker("test:another job")
    try:
        assert [first.held(engine), second.held(engine), first.held(engine), second.held(engine)] == [True, False, True, False]
        assert other.held(engine) is True
        # Between its turns it sits idle, in no transaction.
        pid = first._connection.execute(text("SELECT pg_backend_pid()")).scalar()
        with engine.connect() as watcher:
            assert watcher.execute(text("SELECT state FROM pg_stat_activity WHERE pid = :pid"), {"pid": pid}).scalar() == "idle"
            # Its connection cut, as when its process dies: the next to ask takes over.
            assert watcher.execute(text("SELECT pg_terminate_backend(:pid, 5000)"), {"pid": pid}).scalar() is True
        assert [second.held(engine), first.held(engine)] == [True, False]
        # Let go in good order, it is free at once.
        second.release()
        assert first.held(engine) is True
    finally:
        for one in (first, second, other):
            one.release()


def test_several_workers_loops_embed_as_one(session: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """Zephyrex RPG, 2026-12-22: RUN_BACKGROUND_SERVICES starts the loop in each of eight workers,
    and each would have sent the same batch to the shared card."""
    engine = session.get_bind()
    done: list[str] = []
    monkeypatch.setattr(LoreSearch, "_chunks", lambda _registry: SimpleNamespace(db=Session(engine)))
    monkeypatch.setattr(LoreSearch, "embedder", lambda: (lambda texts: [], "test"))
    monkeypatch.setattr(LoreSearch, "ensure_postgres_search", lambda _connection: done.append("prepared") or [])
    monkeypatch.setattr(LoreSearch, "embed_pending", lambda *_args: done.append("batch") or 0)
    loops = [LoreSearch.LoreEmbeddingService(requester_id="root", model_registry=None) for _ in range(4)]

    async def turn() -> None:
        await asyncio.gather(*(loop.update() for loop in loops))

    try:
        for _ in range(3):
            asyncio.run(turn())
        assert done == ["prepared", "batch", "batch", "batch"]
        # The one doing it stops: another carries on.
        [leader] = [loop for loop in loops if loop._prepared]
        leader.cleanup()
        loops.remove(leader)
        asyncio.run(turn())
        assert done[4:] == ["prepared", "batch"]
        assert all(loop._backoff == 0.0 for loop in loops)
    finally:
        for loop in loops:
            loop.cleanup()
