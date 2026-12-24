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
from zephyrex.extensions.rpg_core.LoreSearch import SHORT_QUERY, _any_embedded, _scope, _text_ranked  # type: ignore[import-not-found]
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


def test_several_workers_loops_embed_as_one(session: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """Zephyrex RPG, 2026-12-22: RUN_BACKGROUND_SERVICES starts the loop in each of eight workers,
    and each would have sent the same batch to the shared card. The framework's lock
    (once_per_server) picks the one, here on a real Postgres."""
    engine = session.get_bind()
    done: list[int] = []

    def embed(registry: Any, *_args: Any) -> int:
        done.append(registry.worker)
        return 0

    def holders() -> list[int]:
        with engine.connect() as watcher:
            return [row[0] for row in watcher.execute(text("SELECT pid FROM pg_locks WHERE locktype = 'advisory' AND granted"))]

    async def more_work() -> int:
        """The worker that embeds next, from now."""
        before = len(done)
        for _ in range(200):
            await asyncio.sleep(0.05)
            if len(done) > before:
                return done[-1]
        raise AssertionError("no worker embeds")

    async def settled(wanted: Any) -> bool:
        """Whether the lock's holders come to be as wanted: a closed connection's goes a moment later."""
        for _ in range(200):
            if wanted(holders()):
                return True
            await asyncio.sleep(0.05)
        return False

    monkeypatch.setenv("WIKI_EMBED_INTERVAL", "0")
    monkeypatch.setattr(LoreSearch, "_chunks", lambda _registry: SimpleNamespace(db=Session(engine)))
    monkeypatch.setattr(LoreSearch, "embedder", lambda: (lambda texts: [], "test"))
    monkeypatch.setattr(LoreSearch, "ensure_postgres_search", lambda _connection: [])
    monkeypatch.setattr(LoreSearch, "embed_pending", embed)
    monkeypatch.setattr(LoreSearch.LoreEmbeddingService, "once_per_server_retry_seconds", 0.0)
    manager = SimpleNamespace(get_session=lambda: Session(engine))
    loops = [LoreSearch.LoreEmbeddingService(requester_id="root", model_registry=SimpleNamespace(DB=SimpleNamespace(manager=manager), worker=one)) for one in range(4)]

    async def scenario() -> None:
        for loop in loops:
            loop.start()
        running = [asyncio.create_task(loop.run_service_loop()) for loop in loops]
        try:
            await more_work()
            await asyncio.sleep(0.5)
            assert len(set(done)) == 1 and len(holders()) == 1
            # Its connection cut, as when its process dies: the work goes on, still in one worker.
            [pid] = holders()
            with engine.connect() as watcher:
                assert watcher.execute(text("SELECT pg_terminate_backend(:pid, 5000)"), {"pid": pid}).scalar() is True
            assert await settled(lambda held: len(held) == 1 and held != [pid])
            # The one doing it stops: another carries on.
            leader = await more_work()
            loops[leader].stop()
            await running[leader]
            assert await more_work() != leader and len(holders()) == 1
        finally:
            for loop in loops:
                loop.stop()
            await asyncio.gather(*running)
        assert await settled(lambda held: held == [])

    asyncio.run(scenario())
    assert all(loop.failures == 0 and loop._backoff == 0.0 for loop in loops)


def test_no_transaction_waits_on_the_embedder(session: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """Zephyrex RPG, 2026-12-24: a gateway that never answers held the batch's read "idle in
    transaction" for the embedder's whole 60 s. A batch that fails stays waiting; the next takes it.
    Then lore_search: one failure, and the next search does not ask the embedder again."""
    from contextlib import contextmanager

    from zephyrex.extensions.rpg_core import BLL_RPGCore  # type: ignore[import-not-found]

    engine = session.get_bind()
    # pgvector's type and operator stood in for: only the statements around the embedder matter here.
    session.execute(text("CREATE DOMAIN vector AS text"))
    session.execute(text("ALTER TABLE lore_chunks ADD embedded_at timestamp, ADD embedded_model text, ADD created_at timestamp DEFAULT now()"))
    session.commit()
    held: list[int] = []
    asked: list[int] = []

    def waiting() -> int:
        with engine.connect() as watcher:
            return int(watcher.execute(text("SELECT count(*) FROM lore_chunks WHERE embedded_at IS NULL")).scalar_one())

    def watch(texts: list[str]) -> None:
        asked.append(len(texts))
        with engine.connect() as watcher:
            held.append(int(watcher.execute(text("SELECT count(*) FROM pg_stat_activity WHERE state LIKE 'idle in transaction%'")).scalar_one()))

    def silent(texts: list[str]) -> list[list[float]]:
        watch(texts)
        raise TimeoutError("timed out")

    def answering(texts: list[str]) -> list[list[float]]:
        watch(texts)
        return [[0.0] * LoreSearch.DIMENSION for _ in texts]

    @contextmanager
    def reading() -> Iterator[Any]:
        with Session(engine) as one:
            yield one

    monkeypatch.setitem(LoreSearch._rest, "until", 0.0)
    monkeypatch.setattr(LoreSearch, "_chunks", lambda _registry: SimpleNamespace(db=Session(engine), read_session=reading, list=lambda **_kwargs: [], Model=None))
    monkeypatch.setattr(LoreSearch, "embedder", lambda: (silent, "test"))
    with pytest.raises(TimeoutError):
        LoreSearch.embed_pending(None)
    assert held == [0] and waiting() == len(ROWS)
    monkeypatch.setattr(LoreSearch, "embedder", lambda: (answering, "test"))
    assert LoreSearch.embed_pending(None) == len(ROWS)
    assert held == [0, 0] and waiting() == 0

    campaign = SimpleNamespace(id="run", scenario_id=None, setting_id="coast", game_system_id=None)
    monkeypatch.setattr(BLL_RPGCore, "_manager", lambda *_args: SimpleNamespace(get=lambda **_kwargs: campaign))
    monkeypatch.setattr(BLL_RPGCore, "era_excluded", lambda *_args: frozenset())
    monkeypatch.setattr(BLL_RPGCore, "world_entities_matching", lambda *_args, **_kwargs: SimpleNamespace(world_entities=[]))
    monkeypatch.setattr(BLL_RPGCore, "visible_record_ids", lambda *_args: set())
    monkeypatch.setattr(BLL_RPGCore, "_gm_only", lambda *_args: set())
    monkeypatch.setattr("zephyrex.logic.AbstractLogicManager.models.FieldComparison", lambda *_args: None)
    monkeypatch.setattr(LoreSearch, "embedder", lambda: (silent, "test"))
    asked.clear()
    first = LoreSearch.lore_search(None, "root", "run", "harbour").methods
    second = LoreSearch.lore_search(None, "root", "run", "harbour").methods
    assert first["vector"] == "unavailable: the embedder failed (timed out)" and first["text"] == "used"
    assert second["vector"].startswith("skipped: the embedder failed") and second["text"] == "used"
    assert asked == [1] and held == [0, 0, 0]
