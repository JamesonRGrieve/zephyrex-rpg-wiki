# SPDX-License-Identifier: AGPL-3.0-or-later
"""A campaign's play state as a value, for in-chat forks (Zephyrex RPG, 2026-12-19, matrix scen292:
"Edit, fork and regenerate" started a branch from an earlier line with the records as the abandoned
branch left them). rpg-ai keeps one state per player turn and restores it when a fork starts there;
Zephyrex VTT takes the same shape for its side.

The framework keeps no history of updates, so the state is a snapshot, not a rewind by time. It
holds what play changes in place, of the campaign's own records only (never its scenario's or its
setting's canon): the campaign's clock; each person's place, death date and known_to_party; item
instances (item, place, owner, quantity, durability) and who holds them; dispositions' attitude
and note; hooks' resolution; party sightings. Lists are sorted by id and keys fixed, so an equal
state is an equal value.

A restore is ordinary updates, so it is itself a change and a later state taken after it holds the
restored branch. It never deletes a record. It puts each holding back as it was: a holding made
since is removed, one removed since is made again (as take_item and drop_item do), and an item
instance made since is left existing, held, carried and owned by no one of the campaign and lying
nowhere. An instance gone since
(spent, or merged into a stack) is made again with a new id: ``remade`` maps old to new. What it
cannot put back is named in ``not_restored``: people, places, item kinds, dispositions, known facts,
sightings, journals and moves made since stay. Restoring the same state twice changes nothing more.
"""

from datetime import datetime
from typing import Any, Callable, Optional

from fastapi import HTTPException
from pydantic import BaseModel as PlainModel
from pydantic import Field

STATE_VERSION = 1
BATCH = 500

PERSON_FIELDS = ("location_id", "death_date", "known_to_party")
INSTANCE_FIELDS = ("item_id", "location_id", "owner_person_id", "owner_faction_id", "quantity", "durability")
HOLDING_FIELDS = ("item_instance_id", "target_entity_type", "target_entity_id", "quantity")
DISPOSITION_FIELDS = ("attitude", "note")
HOOK_FIELDS = ("resolved_at", "resolved_journal_id")
SIGHTING_FIELDS = ("person_id", "location_id", "seen_at")
SECTIONS = {
    "people": PERSON_FIELDS,
    "items": INSTANCE_FIELDS,
    "holdings": HOLDING_FIELDS,
    "dispositions": DISPOSITION_FIELDS,
    "hooks": HOOK_FIELDS,
    "sightings": SIGHTING_FIELDS,
}
# Records play only adds, counted as made since when the state is restored.
MADE_SINCE = ("locations", "items_kinds", "known_facts", "journals", "person_moves")


class StateRestored(PlainModel):
    restored: dict[str, int] = Field(..., description="How many rows of each kind changed back")
    remade: dict[str, str] = Field(default_factory=dict, description="An item instance gone since, made again: old id → new id")
    not_restored: list[dict[str, Any]] = Field(default_factory=list, description="What stays as the later branch left it: {kind, ids, why}")


def _text(value: Any) -> Any:
    """A field as the state holds it: datetimes as ISO text, ids as text, numbers and flags as they are."""
    if value is None or isinstance(value, (bool, int, float)):
        return value
    if isinstance(value, datetime):
        return value.isoformat()
    return str(value)


def _row(row: Any, fields: tuple[str, ...]) -> dict[str, Any]:
    return {"id": str(row.id), **{name: _text(getattr(row, name, None)) for name in fields}}


def _in(manager: Any, field: str, ids: Any) -> list[Any]:
    """Live rows whose ``field`` is one of ``ids``, read in batches."""
    from zephyrex.extensions.rpg_core.BLL_RPGCore import _listed  # type: ignore[import-not-found]
    from zephyrex.logic.AbstractLogicManager.models import FieldComparison

    wanted = sorted({str(one) for one in ids if one})
    found: list[Any] = []
    for start in range(0, len(wanted), BATCH):
        found.extend(_listed(manager, [FieldComparison(manager.Model, field, "in", wanted[start : start + BATCH])]))
    return found


def _managers() -> dict[str, Any]:
    from zephyrex.extensions.rpg_core.BLL_RPGCore import (  # type: ignore[import-not-found]
        CampaignManager,
        ItemManager,
        KnownFactManager,
        LocationManager,
        PartySightingManager,
        PersonManager,
        PersonMoveManager,
    )
    from zephyrex.extensions.world_inventory.BLL_WorldInventory import EntityInventoryManager, ItemInstanceManager  # type: ignore[import-not-found]
    from zephyrex.extensions.world_narrative.BLL_WorldNarrative import DispositionManager, HookManager, JournalManager  # type: ignore[import-not-found]

    return {
        "campaign": CampaignManager,
        "people": PersonManager,
        "locations": LocationManager,
        "items_kinds": ItemManager,
        "items": ItemInstanceManager,
        "holdings": EntityInventoryManager,
        "dispositions": DispositionManager,
        "hooks": HookManager,
        "sightings": PartySightingManager,
        "known_facts": KnownFactManager,
        "journals": JournalManager,
        "person_moves": PersonMoveManager,
    }


def _gm_campaign(model_registry: Any, requester_id: str, campaign_id: str, verb: str) -> Any:
    """The campaign, for its GM or SYSTEM; 403 for anyone else who sees it."""
    from zephyrex.extensions.rpg_core.BLL_RPGCore import CampaignManager, _manager  # type: ignore[import-not-found]
    from zephyrex.lib.Environment import env
    from zephyrex.lib.RecordTarget import can_edit

    if str(requester_id) == str(env("SYSTEM_ID")):
        return CampaignManager.trusted(model_registry).get(id=campaign_id)
    campaign = _manager(model_registry, requester_id, CampaignManager).get(id=campaign_id)
    if not can_edit(model_registry, requester_id, "campaign", campaign_id):
        raise HTTPException(status_code=403, detail=f"Only the campaign's GM {verb} its state")
    return campaign


def _read(model_registry: Any, campaign_id: str) -> dict[str, list[Any]]:
    """The campaign's own rows of each kind the state holds, read trusted (the access check is the
    caller's). Item instances are those of the campaign's people, factions or places, or held by
    one of its records."""
    from zephyrex.extensions.rpg_core.BLL_RPGCore import FactionManager, _listed  # type: ignore[import-not-found]

    kinds = _managers()
    trusted = {name: manager.trusted(model_registry) for name, manager in kinds.items()}
    people = [row for row in _listed(trusted["people"], campaign_id=campaign_id) if not getattr(row, "is_template", None)]
    places = _listed(trusted["locations"], campaign_id=campaign_id)
    factions = _listed(FactionManager.trusted(model_registry), campaign_id=campaign_id)
    own = {str(row.id) for row in [*people, *places, *factions]}
    holdings = _in(trusted["holdings"], "target_entity_id", own)
    instances: dict[str, Any] = {}
    for field in ("owner_person_id", "owner_faction_id", "location_id"):
        instances.update({str(row.id): row for row in _in(trusted["items"], field, own)})
    instances.update({str(row.id): row for row in _in(trusted["items"], "id", {row.item_instance_id for row in holdings} - set(instances))})
    holdings_by_id = {str(row.id): row for row in holdings}
    holdings_by_id.update({str(row.id): row for row in _in(trusted["holdings"], "item_instance_id", instances)})
    return {
        "people": people,
        "items": list(instances.values()),
        "holdings": list(holdings_by_id.values()),
        "dispositions": _in(trusted["dispositions"], "person_id", {str(row.id) for row in people}),
        "hooks": _listed(trusted["hooks"], campaign_id=campaign_id),
        "sightings": _listed(trusted["sightings"], campaign_id=campaign_id),
    }


def _latest(model_registry: Any, campaign_id: str) -> dict[str, Optional[str]]:
    """The newest created_at of each kind play only adds, so a restore can name what was made since."""
    from zephyrex.extensions.rpg_core.BLL_RPGCore import _listed  # type: ignore[import-not-found]

    kinds = _managers()
    marks: dict[str, Optional[str]] = {}
    for name in MADE_SINCE:
        rows = _listed(kinds[name].trusted(model_registry), campaign_id=campaign_id)
        marks[name] = max((_text(row.created_at) for row in rows if getattr(row, "created_at", None)), default=None)
    return marks


def export_state(model_registry: Any, requester_id: str, campaign_id: str) -> dict[str, Any]:
    """The campaign's play state as a value (the module's docstring says what it holds). The
    campaign's GM or SYSTEM only."""
    campaign = _gm_campaign(model_registry, requester_id, campaign_id, "reads")
    rows = _read(model_registry, str(campaign.id))
    state: dict[str, Any] = {"version": STATE_VERSION, "campaign_id": str(campaign.id), "clock_minutes": _text(getattr(campaign, "clock_minutes", None))}
    for section, fields in SECTIONS.items():
        state[section] = sorted((_row(row, fields) for row in rows[section]), key=lambda one: one["id"])
    state["latest"] = _latest(model_registry, str(campaign.id))
    return state


def _checked(state: Any, campaign_id: str) -> dict[str, Any]:
    """The state, refused whole (422) unless it is one export_state made for this campaign."""
    def bad(why: str) -> HTTPException:
        return HTTPException(status_code=422, detail=f"Not a state this wiki can restore: {why}")

    if not isinstance(state, dict):
        raise bad("not an object")
    if state.get("version") != STATE_VERSION:
        raise bad(f"version {state.get('version')!r}, not {STATE_VERSION}")
    if str(state.get("campaign_id") or "") != str(campaign_id):
        raise bad("it is another campaign's")
    clock = state.get("clock_minutes")
    if clock is not None and (not isinstance(clock, int) or isinstance(clock, bool)):
        raise bad("clock_minutes")
    for section, fields in SECTIONS.items():
        rows = state.get(section)
        if not isinstance(rows, list):
            raise bad(f"{section} is not a list")
        for row in rows:
            if not isinstance(row, dict) or not str(row.get("id") or "") or set(row) != {"id", *fields}:
                raise bad(f"a row of {section}")
    latest = state.get("latest")
    if not isinstance(latest, dict) or set(latest) != set(MADE_SINCE) or not all(one is None or isinstance(one, str) for one in latest.values()):
        raise bad("latest")
    for one in ("items", "holdings"):
        for row in state[one]:
            if not isinstance(row.get("quantity"), int) or isinstance(row.get("quantity"), bool) or row["quantity"] < 1:
                raise bad(f"a quantity in {one}")
    return state


def _same(row: Any, wanted: dict[str, Any], fields: tuple[str, ...]) -> dict[str, Any]:
    """The fields of ``wanted`` that differ from the live row's."""
    return {name: wanted[name] for name in fields if _text(getattr(row, name, None)) != wanted[name]}


def restore_state(model_registry: Any, requester_id: str, campaign_id: str, state: Any) -> StateRestored:
    """Put the campaign's play state back as ``state`` holds it (the module's docstring says how).
    The campaign's GM or SYSTEM only; a state that isn't one export_state made for this campaign is
    refused (422) before anything is written."""
    from zephyrex.extensions.rpg_core.BLL_RPGCore import _listed, _manager  # type: ignore[import-not-found]
    from zephyrex.lib.Environment import env

    campaign = _gm_campaign(model_registry, requester_id, campaign_id, "restores")
    wanted = _checked(state, str(campaign.id))
    rows = _read(model_registry, str(campaign.id))
    kinds = _managers()
    write: Callable[[str], Any] = lambda name: _manager(model_registry, requester_id, kinds[name])  # noqa: E731
    restored = {section: 0 for section in ("campaign", *SECTIONS)}
    not_restored: list[dict[str, Any]] = []

    if _text(getattr(campaign, "clock_minutes", None)) != wanted["clock_minutes"]:
        # clock_minutes isn't a client's to set: a trusted update under the EDIT check, as advance_clock's.
        write("campaign").update_trusted(str(campaign.id), clock_minutes=wanted["clock_minutes"])
        restored["campaign"] += 1

    # People, dispositions, hooks and sightings: the rows still here, changed back field by field.
    for section in ("people", "dispositions", "hooks", "sightings"):
        live = {str(row.id): row for row in rows[section]}
        # Sightings are SYSTEM's rows (record_sightings writes them so); the GM check is above.
        manager = kinds[section](requester_id=env("SYSTEM_ID"), model_registry=model_registry) if section == "sightings" else write(section)
        for one in wanted[section]:
            row = live.get(one["id"])
            if row is None:
                continue
            changed = _same(row, one, SECTIONS[section])
            if section == "sightings":
                changed.pop("person_id", None)
            if changed:
                manager.update(id=one["id"], **changed)
                restored[section] += 1

    # Item instances: put back; one gone since is made again, or an instance an earlier restore made
    # for it (the same item and owner, not in the state) is taken for it, so restoring twice makes
    # nothing twice; any other instance not in the state is left held by no one and lying nowhere
    # (and owned by none of the campaign's people).
    instances = write("items")
    live_items = {str(row.id): row for row in rows["items"]}
    kept = {one["id"] for one in wanted["items"]}
    spare = sorted(one for one in live_items if one not in kept)
    remade: dict[str, str] = {}
    for one in wanted["items"]:
        row = live_items.get(one["id"])
        if row is None:
            owner = (one["item_id"], one["owner_person_id"], one["owner_faction_id"])
            match = next((other for other in spare if (_text(live_items[other].item_id), _text(live_items[other].owner_person_id), _text(getattr(live_items[other], "owner_faction_id", None))) == owner), None)
            if match is None:
                fresh = instances.create(**{name: one[name] for name in INSTANCE_FIELDS if one[name] is not None})
                remade[one["id"]] = str(fresh.id)
                restored["items"] += 1
                continue
            spare.remove(match)
            remade[one["id"]] = match
            row = live_items[match]
        changed = _same(row, one, INSTANCE_FIELDS)
        changed.pop("item_id", None)
        if changed:
            if "owner_person_id" in changed or "owner_faction_id" in changed:
                changed.update(owner_person_id=one["owner_person_id"], owner_faction_id=one["owner_faction_id"])
            instances.update(id=str(row.id), **changed)
            restored["items"] += 1
    # items_carried counts what a person owns that nothing holds and lies nowhere as theirs to
    # carry, so one of the campaign's people stops owning it too: it exists, and no one has it.
    people = {str(row.id) for row in rows["people"]}
    for item_id in spare:
        row = live_items[item_id]
        changed = {"location_id": None} if getattr(row, "location_id", None) else {}
        if str(getattr(row, "owner_person_id", None) or "") in people:
            changed["owner_person_id"] = None
        if changed:
            instances.update(id=item_id, **changed)
            restored["items"] += 1

    # Holdings: exactly the state's. A holding still here is kept (or one made for the same instance
    # and holder by an earlier restore); one missing is made again; every other is removed.
    holdings = write("holdings")
    live_holdings = {str(row.id): row for row in rows["holdings"]}
    key = lambda instance_id, kind, target: (str(instance_id), str(kind), str(target))  # noqa: E731
    used: set[str] = set()
    for one in wanted["holdings"]:
        instance_id = remade.get(one["item_instance_id"], one["item_instance_id"])
        wanted_key = key(instance_id, one["target_entity_type"], one["target_entity_id"])
        row = live_holdings.get(one["id"])
        if row is None or key(row.item_instance_id, row.target_entity_type, row.target_entity_id) != wanted_key:
            row = next((other for other_id, other in sorted(live_holdings.items()) if other_id not in used and key(other.item_instance_id, other.target_entity_type, other.target_entity_id) == wanted_key), None)
        if row is None:
            holdings.create(item_instance_id=instance_id, target_entity_type=one["target_entity_type"], target_entity_id=one["target_entity_id"], quantity=one["quantity"])
            restored["holdings"] += 1
            continue
        used.add(str(row.id))
        if _text(row.quantity) != one["quantity"]:
            holdings.update(id=str(row.id), quantity=one["quantity"])
            restored["holdings"] += 1
    for holding_id in sorted(set(live_holdings) - used):
        holdings.delete(id=holding_id)
        restored["holdings"] += 1

    # What play only adds, made since: named, never deleted.
    snap_ids = {section: {one["id"] for one in wanted[section]} for section in ("people", "sightings")}
    since = {
        "people": sorted(str(row.id) for row in rows["people"] if str(row.id) not in snap_ids["people"]),
        "dispositions": sorted(str(row.id) for row in rows["dispositions"] if str(row.id) not in {one["id"] for one in wanted["dispositions"]}),
        "sightings": sorted(str(row.id) for row in rows["sightings"] if str(row.id) not in snap_ids["sightings"]),
        "items": spare,
    }
    marks = wanted["latest"]
    for name in MADE_SINCE:
        mark = marks.get(name)
        since[name] = sorted(
            str(row.id)
            for row in _listed(kinds[name].trusted(model_registry), campaign_id=str(campaign.id))
            if getattr(row, "created_at", None) and (mark is None or _text(row.created_at) > mark)
        )
    why = {
        "people": "made since; never deleted",
        "locations": "made since; never deleted",
        "items_kinds": "made since; never deleted",
        "items": "not in the state (made since, or brought in since): kept, held by no one, owned by none of the campaign's people, lying nowhere",
        "dispositions": "made since; never deleted (the person's attitude may read from it)",
        "known_facts": "made since; never deleted (a name learned since stays known)",
        "sightings": "made since; never deleted (a person first seen since stays seen)",
        "journals": "made since; never deleted",
        "person_moves": "made since; a person's place is restored, their move history is not",
    }
    for name, ids in since.items():
        if ids:
            not_restored.append({"kind": name, "ids": ids, "why": why[name]})
    return StateRestored(restored=restored, remade=remade, not_restored=not_restored)
