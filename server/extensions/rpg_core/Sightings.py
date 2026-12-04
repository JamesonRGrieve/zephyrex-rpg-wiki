# SPDX-License-Identifier: AGPL-3.0-or-later
"""Where the party last saw each person (operator, 2026-12-04, via Zephyrex VTT: "True locations of
npcs should never be shown on the area maps etc unless they are known. Last known location only
(indicated with a different cloudy token border), and people never seen shouldn't be shown at
all.").

- record_sightings: rpg-ai writes, as scenes change, the latest place the party saw each person; a
  person's row keeps the newest seen_at. The campaign's GM or SYSTEM only.
- party_sightings: anyone who sees the campaign reads them all (the party's knowledge is shared at
  the table, as known_names.party is). People since deleted are left out.

A person is the campaign's own or its setting's canon; so is a place. A start copies none of them
(PartySightingModel is no scenario record), and a campaign's delete removes them
(remove_campaign_records)."""

from datetime import datetime, timezone
from typing import Any, Optional

from fastapi import HTTPException
from pydantic import BaseModel as PlainModel
from pydantic import Field

MAX_SIGHTINGS = 500


class Sighting(PlainModel):
    person_id: str
    location_id: str
    seen_at: datetime


class PartySightings(PlainModel):
    sightings: list[Sighting]


class SightingsRecorded(PlainModel):
    recorded: int = Field(..., description="People whose last sighting changed")


def _utc(value: Any) -> Optional[datetime]:
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        moment = value
    else:
        try:
            moment = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        except ValueError as error:
            raise HTTPException(status_code=422, detail=f"seen_at is an ISO 8601 time: {value!r}") from error
    return moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)


def _system(model_registry: Any) -> Any:
    from zephyrex.extensions.rpg_core.BLL_RPGCore import PartySightingManager  # type: ignore[import-not-found]
    from zephyrex.lib.Environment import env

    return PartySightingManager(requester_id=env("SYSTEM_ID"), model_registry=model_registry)


def _in_reach(manager_class: Any, model_registry: Any, ids: list[str], campaign: Any) -> set[str]:
    """Of ``ids``, the live records of the campaign or of its setting's canon."""
    from zephyrex.logic.AbstractLogicManager.models import FieldComparison

    if not ids:
        return set()
    from zephyrex.extensions.rpg_core.BLL_RPGCore import _every  # type: ignore[import-not-found]

    manager = manager_class.trusted(model_registry)
    setting = str(getattr(campaign, "setting_id", None) or "")
    found: set[str] = set()
    for row in _every(manager, [FieldComparison(manager.Model, "id", "in", ids)]):
        own = str(getattr(row, "campaign_id", None) or "")
        if own == str(campaign.id) or (not own and setting and str(getattr(row, "setting_id", None) or "") == setting):
            found.add(str(row.id))
    return found


def record_sightings(model_registry: Any, requester_id: str, campaign_id: str, sightings: list[dict[str, Any]]) -> SightingsRecorded:
    """Each person's latest sighting by the campaign's party: {person_id, location_id, seen_at?}
    (now when none), kept only when newer than the one held. The campaign's GM or SYSTEM only; 422
    for a person or place outside the campaign and its setting's canon."""
    from zephyrex.extensions.rpg_core.BLL_RPGCore import CampaignManager, PersonManager, _every, _manager  # type: ignore[import-not-found]
    from zephyrex.extensions.world_spatial.BLL_WorldSpatial import LocationManager  # type: ignore[import-not-found]
    from zephyrex.lib.Environment import env
    from zephyrex.lib.RecordTarget import can_edit
    from zephyrex.logic.AbstractLogicManager.models import FieldComparison

    if not isinstance(sightings, list) or len(sightings) > MAX_SIGHTINGS:
        raise HTTPException(status_code=422, detail=f"sightings is a list of at most {MAX_SIGHTINGS}")
    if str(requester_id) == str(env("SYSTEM_ID")):
        campaign = CampaignManager.trusted(model_registry).get(id=campaign_id)
    else:
        campaign = _manager(model_registry, requester_id, CampaignManager).get(id=campaign_id)
        if not can_edit(model_registry, requester_id, "campaign", campaign_id):
            raise HTTPException(status_code=403, detail="Only the campaign's GM records what the party saw")
    latest: dict[str, tuple[str, datetime]] = {}
    now = datetime.now(timezone.utc)
    for one in sightings:
        if not isinstance(one, dict) or not str(one.get("person_id") or "").strip() or not str(one.get("location_id") or "").strip():
            raise HTTPException(status_code=422, detail="A sighting is {person_id, location_id, seen_at?}")
        person, place, seen = str(one["person_id"]).strip(), str(one["location_id"]).strip(), _utc(one.get("seen_at")) or now
        if person not in latest or seen > latest[person][1]:
            latest[person] = (place, seen)
    people = sorted(latest)
    places = sorted({place for place, _seen in latest.values()})
    missing = [one for one in people if one not in _in_reach(PersonManager, model_registry, people, campaign)]
    missing += [one for one in places if one not in _in_reach(LocationManager, model_registry, places, campaign)]
    if missing:
        raise HTTPException(status_code=422, detail=f"Not this campaign's or its setting's: {', '.join(missing[:5])}")
    rows = _system(model_registry)
    held = {str(row.person_id): row for row in _every(rows, [FieldComparison(rows.Model, "campaign_id", "eq", str(campaign.id)), FieldComparison(rows.Model, "person_id", "in", people)])} if people else {}
    recorded = 0
    for person in people:
        place, seen = latest[person]
        row = held.get(person)
        if row is None:
            rows.create(campaign_id=str(campaign.id), person_id=person, location_id=place, seen_at=seen)
        elif (_utc(row.seen_at) or datetime.min.replace(tzinfo=timezone.utc)) < seen:
            rows.update(id=str(row.id), location_id=place, seen_at=seen)
        else:
            continue
        recorded += 1
    return SightingsRecorded(recorded=recorded)


def party_sightings(model_registry: Any, requester_id: str, campaign_id: str) -> PartySightings:
    """Where the campaign's party last saw each person, for anyone who sees the campaign; people
    since deleted are left out. Newest first."""
    from zephyrex.extensions.rpg_core.BLL_RPGCore import CampaignManager, PersonManager, _every, _manager  # type: ignore[import-not-found]
    from zephyrex.logic.AbstractLogicManager.models import FieldComparison

    campaign = _manager(model_registry, requester_id, CampaignManager).get(id=campaign_id)
    rows = _system(model_registry)
    held = _every(rows, [FieldComparison(rows.Model, "campaign_id", "eq", str(campaign.id))])
    live = _in_reach(PersonManager, model_registry, sorted({str(row.person_id) for row in held}), campaign)
    found = [Sighting(person_id=str(row.person_id), location_id=str(row.location_id), seen_at=_utc(row.seen_at)) for row in held if str(row.person_id) in live and row.seen_at]
    found.sort(key=lambda one: (one.seen_at, one.person_id), reverse=True)
    return PartySightings(sightings=found)
