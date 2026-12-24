# SPDX-License-Identifier: AGPL-3.0-or-later
"""Items in play (Zephyrex RPG, 2026-11-28, for the operator's story checks; split with Zephyrex
VTT: the wiki keeps an item's existence and whereabouts, the VTT its rules effect, its sheet gear
and where it is drawn on a scene).

- An ItemInstance's location_id is where it lies; an EntityInventory row is who carries it now (de
  facto); owner_person_id (or owner_faction_id, an organisation's) is whose it is (de jure).
  Taking, spending and dropping never change the owner; every read and take names the owner, so
  rpg-ai can react to a theft (operator, 2026-11-29).
- An instance owned by a person with no carry row and no location (a sheet's gear made before the
  VTT read EntityInventory) counts as carried by its owner; the first take, spend or drop that
  touches it writes the carry row.
- What a holder carries of an instance is the carry row's quantity, which these moves keep equal
  to the instance's own: a partial move splits the instance.
- A stackable item (stack_size above 1) merges into the stack of the same item and owner already
  carried by the taker, or already lying at the place it is dropped.

Each runs as the requester: the framework's EDIT on the rows is the guard (the campaign's GM).
"""

from typing import Any, Optional

from fastapi import HTTPException
from pydantic import BaseModel as PlainModel
from pydantic import Field

# Holders that leave an item free to take: it lies in or on them (a place, a chest).
OPEN_HOLDERS = ("location", "item")


class ItemHere(PlainModel):
    item_instance_id: str
    item_id: Optional[str]
    name: str
    kind: Optional[str]
    quantity: int
    owner_person_id: Optional[str]
    owner_faction_id: Optional[str] = Field(None, description="The owning organisation, when one owns it")
    owner_name: Optional[str] = Field(None, description="The owner's name (the person's or the faction's), as the requester sees it")
    held_by: Optional[dict[str, str]] = Field(None, description="{type, id} of the record carrying it, if any")
    base_name: Optional[str] = Field(None, description="The plain item's name when it is a named one (Grull's Morningstar: Morningstar), for rules that know only the plain one")


class ItemsAt(PlainModel):
    items: list[ItemHere]


class ItemsCarried(PlainModel):
    items: dict[str, list[ItemHere]] = Field(..., description="Each person asked for: what they carry")


class ItemTaken(PlainModel):
    item_instance_id: str = Field(..., description="The instance the person now carries (a merged stack's, when it merged)")
    taken: int
    left: int = Field(..., description="How many stayed where it was")
    owner_person_id: Optional[str] = Field(None, description="Whose it is, unchanged by the take")
    owner_faction_id: Optional[str] = Field(None, description="The owning organisation, unchanged by the take")
    owner_name: Optional[str] = None


class ItemSpent(PlainModel):
    item_instance_id: str
    spent: int
    left: int = Field(..., description="How many the person still carries of it (0: the instance is gone)")


class ItemDropped(PlainModel):
    item_instance_id: str = Field(..., description="The instance now lying there (a merged stack's, when it merged)")
    dropped: int
    location_id: str


def _faction_manager(model_registry: Any, requester_id: str) -> Any:
    from zephyrex.extensions.rpg_core.BLL_RPGCore import _manager  # type: ignore[import-not-found]
    from zephyrex.extensions.world_social.BLL_WorldSocial import FactionManager  # type: ignore[import-not-found]

    return _manager(model_registry, requester_id, FactionManager)


def _managers(model_registry: Any, requester_id: str) -> tuple[Any, Any, Any, Any]:
    from zephyrex.extensions.rpg_core.BLL_RPGCore import _manager  # type: ignore[import-not-found]
    from zephyrex.extensions.genealogy.BLL_Genealogy import PersonManager
    from zephyrex.extensions.world_inventory.BLL_WorldInventory import (  # type: ignore[import-not-found]
        EntityInventoryManager,
        ItemInstanceManager,
        ItemManager,
    )

    return (
        _manager(model_registry, requester_id, ItemInstanceManager),
        _manager(model_registry, requester_id, EntityInventoryManager),
        _manager(model_registry, requester_id, ItemManager),
        _manager(model_registry, requester_id, PersonManager),
    )


def _live(manager: Any, filters: Optional[list[Any]] = None, **kwargs: Any) -> list[Any]:
    """A list's rows without soft-deleted ones, whoever reads (ROOT's reads include them)."""
    from zephyrex.extensions.rpg_core.BLL_RPGCore import _listed  # type: ignore[import-not-found]

    return _listed(manager, filters, **kwargs)


def _one(manager: Any, row_id: Any) -> Any:
    """A row by id, 404 when it is soft-deleted too (a get as ROOT answers a tombstone)."""
    from zephyrex.logic.AbstractLogicManager.models import FieldComparison

    rows = _live(manager, [FieldComparison(manager.Model, "id", "in", [str(row_id)])])
    if not rows:
        raise HTTPException(status_code=404, detail=f"{manager.Model.__name__} not found")
    return rows[0]


def _quantity(value: Any) -> int:
    return int(value) if value else 1


def _wanted(quantity: Optional[int], have: int, verb: str) -> int:
    if quantity is None:
        return have
    if not isinstance(quantity, int) or isinstance(quantity, bool) or quantity < 1:
        raise HTTPException(status_code=422, detail="quantity is a whole number from 1")
    if quantity > have:
        raise HTTPException(status_code=422, detail=f"Only {have} to {verb}")
    return quantity


def _holding(holdings: Any, instance_id: str) -> Optional[Any]:
    rows = _live(holdings, item_instance_id=instance_id)
    return rows[0] if rows else None


def _by_id(manager: Any, ids: Any) -> dict[str, Any]:
    """Live rows by id, read in one list (Zephyrex RPG, 2026-12-14: a read per row held the event
    loop in synchronous DB reads); one the requester can't see is absent."""
    from zephyrex.logic.AbstractLogicManager.models import FieldComparison

    wanted = sorted({str(one) for one in ids if one})
    if not wanted:
        return {}
    return {str(row.id): row for row in _live(manager, [FieldComparison(manager.Model, "id", "in", wanted)])}


def _holdings_of(holdings: Any, instance_ids: Any) -> dict[str, Any]:
    """Each instance's carry row, as _holding finds it (the first listed), in one list."""
    from zephyrex.logic.AbstractLogicManager.models import FieldComparison

    wanted = sorted({str(one) for one in instance_ids if one})
    found: dict[str, Any] = {}
    if wanted:
        for row in _live(holdings, [FieldComparison(holdings.Model, "item_instance_id", "in", wanted)]):
            found.setdefault(str(row.item_instance_id), row)
    return found


def _catalogue(items: Any, instances: Any) -> dict[str, Any]:
    """The items the instances are of, and the plain items those named ones are made from: two lists."""
    found = _by_id(items, (instance.item_id for instance in instances))
    found.update(_by_id(items, (getattr(item, "base_item_id", None) for item in list(found.values()) if str(getattr(item, "base_item_id", None) or "") not in found)))
    return found


def _carried_by(instance: Any, holding: Optional[Any], person_id: str) -> Optional[int]:
    """How many of ``instance`` the person carries, or none when they don't carry it."""
    if holding is not None:
        if holding.target_entity_type == "person" and str(holding.target_entity_id) == person_id:
            return _quantity(holding.quantity)
        return None
    if str(instance.owner_person_id or "") == person_id and not instance.location_id:
        return _quantity(instance.quantity)
    return None


def _owner_of(instance: Any) -> tuple[str, str]:
    """(person id, faction id) of whose it is, "" for none: two instances stack only when equal."""
    return str(instance.owner_person_id or ""), str(getattr(instance, "owner_faction_id", None) or "")


class Owners:
    """Owners' names by id, each read once as the requester (one they can't see has none)."""

    def __init__(self, people: Any, factions: Any) -> None:
        self.people, self.factions = people, factions
        self.names: dict[tuple[str, str], Optional[str]] = {}

    def read(self, instances: Any) -> None:
        """Every owner of ``instances`` named in one list per kind, not one read each."""
        owners = [_owner_of(instance) for instance in instances]
        # A person owner is the one name reads, as in name().
        wanted = {"person": {person for person, _ in owners if person}, "faction": {faction for person, faction in owners if faction and not person}}
        for kind, manager in (("person", self.people), ("faction", self.factions)):
            ids = {one for one in wanted[kind] if (kind, one) not in self.names}
            rows = _by_id(manager, ids)
            for one in ids:
                self.names[(kind, one)] = (str(rows[one].name or "") or None) if one in rows else None

    def name(self, instance: Any) -> Optional[str]:
        person, faction = _owner_of(instance)
        key = ("person", person) if person else ("faction", faction) if faction else None
        if key is None:
            return None
        if key not in self.names:
            try:
                self.names[key] = str(_one(self.people if key[0] == "person" else self.factions, key[1]).name or "") or None
            except HTTPException:
                self.names[key] = None
        return self.names[key]


def _stackable(items: Any, item_id: Optional[str]) -> bool:
    if not item_id:
        return False
    try:
        return _quantity(_one(items, item_id).stack_size) > 1
    except HTTPException:
        return False


def _shown(instance: Any, catalogue: dict[str, Any], holding: Optional[Any], owners: Owners) -> ItemHere:
    """``catalogue`` is _catalogue's: the items, read once for the whole answer."""
    name, kind, base_name = "", None, None
    item = catalogue.get(str(instance.item_id)) if instance.item_id else None
    if item is not None:
        name, kind = str(item.name or ""), item.kind
        base = catalogue.get(str(getattr(item, "base_item_id", None) or ""))
        if base is not None:
            base_name = str(base.name or "") or None
    held = {"type": str(holding.target_entity_type), "id": str(holding.target_entity_id)} if holding is not None else None
    amount = _quantity(holding.quantity) if holding is not None else _quantity(instance.quantity)
    return ItemHere(
        item_instance_id=str(instance.id),
        item_id=instance.item_id,
        name=name,
        kind=kind,
        quantity=amount,
        owner_person_id=instance.owner_person_id,
        owner_faction_id=getattr(instance, "owner_faction_id", None),
        owner_name=owners.name(instance),
        held_by=held,
        base_name=base_name,
    )


def items_at(model_registry: Any, requester_id: str, location_id: str, include_inside: bool = False) -> ItemsAt:
    """What lies at a place, nobody carrying it: instances whose location_id is the place (or, with
    include_inside, a place inside it) and no one holds, and those the place itself holds."""
    from zephyrex.extensions.rpg_core.BLL_RPGCore import _manager  # type: ignore[import-not-found]
    from zephyrex.extensions.world_spatial.BLL_WorldSpatial import LocationManager  # type: ignore[import-not-found]
    from zephyrex.logic.AbstractLogicManager.models import FieldComparison

    instances, holdings, items, people = _managers(model_registry, requester_id)
    owners = Owners(people, _faction_manager(model_registry, requester_id))
    places = _manager(model_registry, requester_id, LocationManager)
    _one(places, location_id)
    wanted = [location_id]
    if include_inside:
        frontier = [location_id]
        while frontier:
            children = [str(row.id) for row in _live(places, [FieldComparison(places.Model, "parent_id", "in", frontier)]) if str(row.id) not in wanted]
            wanted.extend(children)
            frontier = children
    lying = _live(instances, [FieldComparison(instances.Model, "location_id", "in", wanted)])
    held_here = _live(holdings, [FieldComparison(holdings.Model, "target_entity_id", "in", wanted)])
    # Each kind of row read once for the whole answer, not once per instance.
    carried = _holdings_of(holdings, (row.id for row in lying))
    here: dict[str, tuple[Any, Optional[Any]]] = {}
    for instance in lying:
        holding = carried.get(str(instance.id))
        if holding is None or holding.target_entity_type in OPEN_HOLDERS:
            here[str(instance.id)] = (instance, holding)
    placed = [holding for holding in held_here if holding.target_entity_type == "location" and str(holding.item_instance_id) not in here]
    more = _by_id(instances, (holding.item_instance_id for holding in placed))
    for holding in placed:
        instance = more.get(str(holding.item_instance_id))
        if instance is not None and str(instance.id) not in here:
            here[str(instance.id)] = (instance, holding)
    catalogue = _catalogue(items, [instance for instance, _ in here.values()])
    owners.read([instance for instance, _ in here.values()])
    shown = [_shown(instance, catalogue, holding, owners) for instance, holding in here.values()]
    return ItemsAt(items=sorted(shown, key=lambda one: (one.name.casefold(), one.item_instance_id)))


def items_carried(model_registry: Any, requester_id: str, person_ids: list[str]) -> ItemsCarried:
    """What each person carries: their carry rows, and what they own that nothing holds and lies
    nowhere (gear from before carry rows)."""
    from zephyrex.logic.AbstractLogicManager.models import FieldComparison

    wanted = sorted({str(one).strip() for one in person_ids if str(one).strip()})
    if len(wanted) > 100:
        raise HTTPException(status_code=422, detail="At most 100 people")
    instances, holdings, items, people = _managers(model_registry, requester_id)
    if not wanted:
        return ItemsCarried(items={})
    owners = Owners(people, _faction_manager(model_registry, requester_id))
    visible = {str(row.id) for row in _live(people, [FieldComparison(people.Model, "id", "in", wanted)])}
    found: dict[str, list[ItemHere]] = {one: [] for one in wanted if one in visible}
    rows = [row for row in _live(holdings, [FieldComparison(holdings.Model, "target_entity_id", "in", sorted(visible))]) if row.target_entity_type == "person"] if visible else []
    # Each kind of row read once for the whole answer, not once per instance.
    held = _by_id(instances, (holding.item_instance_id for holding in rows))
    pairs = [(str(holding.target_entity_id), held[str(holding.item_instance_id)], holding) for holding in rows if str(holding.item_instance_id) in held]
    owned = _live(instances, [FieldComparison(instances.Model, "owner_person_id", "in", sorted(visible))]) if visible else []
    unplaced = [instance for instance in owned if not instance.location_id]
    carry = _holdings_of(holdings, (instance.id for instance in unplaced))
    pairs += [(str(instance.owner_person_id), instance, None) for instance in unplaced if str(instance.id) not in carry]
    catalogue = _catalogue(items, [instance for _, instance, _ in pairs])
    owners.read([instance for _, instance, _ in pairs])
    for person, instance, holding in pairs:
        found[person].append(_shown(instance, catalogue, holding, owners))
    for one in found.values():
        one.sort(key=lambda item: (item.name.casefold(), item.item_instance_id))
    return ItemsCarried(items=found)


def _split(instances: Any, instance: Any, amount: int) -> Any:
    """``amount`` of ``instance`` as an instance of its own (the original keeps the rest)."""
    return instances.create(
        item_id=instance.item_id,
        owner_person_id=instance.owner_person_id,
        owner_faction_id=getattr(instance, "owner_faction_id", None),
        quantity=amount,
        durability=instance.durability,
    )


def take_item(model_registry: Any, requester_id: str, person_id: str, item_instance_id: str, quantity: Optional[int] = None) -> ItemTaken:
    """The person picks up an item lying somewhere (or in a place or container holding it): all of
    it, or ``quantity`` split off its stack. Refused (409) when another person or an organisation
    carries it; the owner never changes, and the answer names it (someone else's: a theft)."""
    instances, holdings, items, people = _managers(model_registry, requester_id)
    _one(people, person_id)
    instance = _one(instances, item_instance_id)
    owner_name = Owners(people, _faction_manager(model_registry, requester_id)).name(instance)

    def taken(instance_id: str, amount: int, left: int) -> ItemTaken:
        return ItemTaken(
            item_instance_id=instance_id,
            taken=amount,
            left=left,
            owner_person_id=instance.owner_person_id,
            owner_faction_id=getattr(instance, "owner_faction_id", None),
            owner_name=owner_name,
        )

    holding = _holding(holdings, item_instance_id)
    if _carried_by(instance, holding, person_id) is not None:
        # Already theirs to hand: nothing moves.
        return taken(item_instance_id, 0, 0)
    if holding is not None and holding.target_entity_type not in OPEN_HOLDERS:
        raise HTTPException(status_code=409, detail=f"Carried by a {holding.target_entity_type}: not lying free to take")
    if holding is None and _carried_by(instance, None, str(instance.owner_person_id or "")) is not None and str(instance.owner_person_id) != person_id:
        raise HTTPException(status_code=409, detail="Carried by its owner: not lying free to take")
    have = _quantity(holding.quantity) if holding is not None else _quantity(instance.quantity)
    amount = _wanted(quantity, have, "take")
    left = have - amount
    if left:
        instances.update(id=item_instance_id, quantity=left)
        if holding is not None:
            holdings.update(id=str(holding.id), quantity=left)
        moving = _split(instances, instance, amount)
    else:
        if holding is not None:
            holdings.delete(id=str(holding.id))
        moving = instances.update(id=item_instance_id, location_id=None) if instance.location_id else instance
    # A stack of the same item and owner the person already carries takes it in.
    if _stackable(items, instance.item_id):
        for row in _live(holdings, target_entity_type="person", target_entity_id=person_id):
            if str(row.item_instance_id) == str(moving.id):
                continue
            try:
                stack = _one(instances, row.item_instance_id)
            except HTTPException:
                continue
            if str(stack.item_id) == str(instance.item_id) and _owner_of(stack) == _owner_of(instance):
                total = _quantity(row.quantity) + amount
                instances.update(id=str(stack.id), quantity=total)
                holdings.update(id=str(row.id), quantity=total)
                instances.delete(id=str(moving.id))
                return taken(str(stack.id), amount, left)
    if moving.location_id:
        moving = instances.update(id=str(moving.id), location_id=None)
    holdings.create(item_instance_id=str(moving.id), target_entity_type="person", target_entity_id=person_id, quantity=amount)
    return taken(str(moving.id), amount, left)


def _carried_or_refused(instances: Any, holdings: Any, person_id: str, item_instance_id: str) -> tuple[Any, Optional[Any], int]:
    instance = _one(instances, item_instance_id)
    holding = _holding(holdings, item_instance_id)
    have = _carried_by(instance, holding, person_id)
    if have is None:
        raise HTTPException(status_code=409, detail="They don't carry it")
    return instance, holding, have


def spend_item(model_registry: Any, requester_id: str, person_id: str, item_instance_id: str, quantity: int = 1) -> ItemSpent:
    """The person uses up ``quantity`` of an item they carry (a potion drunk, an arrow loosed): at 0
    the carry row and the instance are removed."""
    instances, holdings, _items, people = _managers(model_registry, requester_id)
    _one(people, person_id)
    instance, holding, have = _carried_or_refused(instances, holdings, person_id, item_instance_id)
    amount = _wanted(quantity, have, "spend")
    left = have - amount
    if left:
        instances.update(id=item_instance_id, quantity=left)
        if holding is not None:
            holdings.update(id=str(holding.id), quantity=left)
    else:
        if holding is not None:
            holdings.delete(id=str(holding.id))
        instances.delete(id=str(instance.id))
    return ItemSpent(item_instance_id=item_instance_id, spent=amount, left=left)


def drop_item(
    model_registry: Any, requester_id: str, person_id: str, item_instance_id: str, quantity: Optional[int] = None, location_id: Optional[str] = None
) -> ItemDropped:
    """The person puts down an item they carry, all of it or ``quantity``, at ``location_id`` or
    where they are (422 when neither is known); the owner never changes."""
    from zephyrex.extensions.rpg_core.BLL_RPGCore import _manager  # type: ignore[import-not-found]
    from zephyrex.extensions.world_spatial.BLL_WorldSpatial import LocationManager  # type: ignore[import-not-found]

    instances, holdings, items, people = _managers(model_registry, requester_id)
    person = _one(people, person_id)
    place = location_id or getattr(person, "location_id", None)
    if not place:
        raise HTTPException(status_code=422, detail="Name the place: they are nowhere")
    _one(_manager(model_registry, requester_id, LocationManager), place)
    instance, holding, have = _carried_or_refused(instances, holdings, person_id, item_instance_id)
    amount = _wanted(quantity, have, "drop")
    left = have - amount
    if left:
        instances.update(id=item_instance_id, quantity=left)
        if holding is not None:
            holdings.update(id=str(holding.id), quantity=left)
        else:
            holdings.create(item_instance_id=item_instance_id, target_entity_type="person", target_entity_id=person_id, quantity=left)
        moving = _split(instances, instance, amount)
    else:
        if holding is not None:
            holdings.delete(id=str(holding.id))
        moving = instance
    # A stack of the same item and owner already lying free there takes it in.
    if _stackable(items, instance.item_id):
        for stack in _live(instances, location_id=place):
            if str(stack.id) == str(moving.id) or str(stack.item_id) != str(instance.item_id) or _owner_of(stack) != _owner_of(instance):
                continue
            if _holding(holdings, str(stack.id)) is not None:
                continue
            instances.update(id=str(stack.id), quantity=_quantity(stack.quantity) + amount)
            instances.delete(id=str(moving.id))
            return ItemDropped(item_instance_id=str(stack.id), dropped=amount, location_id=place)
    instances.update(id=str(moving.id), location_id=place)
    return ItemDropped(item_instance_id=str(moving.id), dropped=amount, location_id=place)


class ItemGiven(PlainModel):
    item_instance_id: str = Field(..., description="The instance the person now owns and carries (their stack's, when it merged)")
    quantity: int = Field(..., description="How many of it they carry now")


def give_item(model_registry: Any, requester_id: str, person_id: str, item_id: str, quantity: int = 1) -> ItemGiven:
    """``quantity`` of a kind of item made for the person, theirs and carried by them (Zephyrex RPG,
    2026-11-28: pregens and the party carried nothing; the VTT builder grants starting equipment,
    the vault a person's `carries:`). A stackable item merges into the stack of it they own and
    carry."""
    instances, holdings, items, people = _managers(model_registry, requester_id)
    _one(people, person_id)
    item = _one(items, item_id)
    if not isinstance(quantity, int) or isinstance(quantity, bool) or quantity < 1:
        raise HTTPException(status_code=422, detail="quantity is a whole number from 1")
    amount = quantity
    if _quantity(item.stack_size) > 1:
        for row in _live(holdings, target_entity_type="person", target_entity_id=person_id):
            try:
                stack = _one(instances, row.item_instance_id)
            except HTTPException:
                continue
            if str(stack.item_id) == str(item_id) and _owner_of(stack) == (person_id, ""):
                total = _quantity(row.quantity) + amount
                instances.update(id=str(stack.id), quantity=total)
                holdings.update(id=str(row.id), quantity=total)
                return ItemGiven(item_instance_id=str(stack.id), quantity=total)
    made = instances.create(item_id=item_id, owner_person_id=person_id, quantity=amount)
    holdings.create(item_instance_id=str(made.id), target_entity_type="person", target_entity_id=person_id, quantity=amount)
    return ItemGiven(item_instance_id=str(made.id), quantity=amount)


class ItemFound(PlainModel):
    id: str
    name: str
    kind: Optional[str]
    stack_size: int
    summary: Optional[str] = Field(None, description="The first sentence of the item's description, at most SUMMARY_LETTERS characters; none when it has none")


class ItemsFound(PlainModel):
    items: list[ItemFound]


FIND_LIMIT = 50
SUMMARY_LETTERS = 160


def _summary(description: Any) -> Optional[str]:
    """An item's description as one line for a chooser (Zephyrex RPG, 2026-12-09: rpg-ai's decider
    reads "a sling stone" as none of "Sling bullets" from the names alone): its first sentence, cut
    to SUMMARY_LETTERS by the shared summary rule (wiki_shared/Summary.py); none when it is empty."""
    from zephyrex.extensions.wiki_shared.LoreIndex import SENTENCE  # type: ignore[import-not-found]
    from zephyrex.extensions.wiki_shared.Summary import summary  # type: ignore[import-not-found]

    first = SENTENCE.split(" ".join(str(description or "").split()), maxsplit=1)[0]
    return summary(first, SUMMARY_LETTERS) or None


def find_items(model_registry: Any, requester_id: str, campaign_id: str, text: str, limit: int = 8) -> ItemsFound:
    """The kinds of item (Item rows, never invented) a line of play could mean ("grabs a tankard
    off the table"), for rpg-ai to give_item when its decision says the thing is there (Zephyrex
    RPG, 2026-12-03). Read through the key index (names and aliases, as world_entities_matching),
    from what the campaign sees: its own items and its scenario's, its setting's canon (the
    compendium's) and items of no setting, each of no game system or the campaign's, canon another
    era holds left out. Ranked whole name first, then singular or plural, then a shared word
    (wiki_shared/ItemWords.py); then the longer name, the campaign's own before canon, and name.
    At most ``limit`` (1 to 50). Each row carries its description's first sentence as ``summary``,
    for the decider to tell a sling stone from sling bullets."""
    from sqlalchemy import or_
    from zephyrex.extensions.rpg_core.BLL_RPGCore import KEY_BATCH, CampaignManager, WorldKeyManager, _manager, era_excluded, keys_within  # type: ignore[import-not-found]
    from zephyrex.extensions.wiki_shared.ItemWords import PARTIAL_LETTERS, content_words, inflected_grams, key_tier  # type: ignore[import-not-found]
    from zephyrex.extensions.wiki_shared.WorldKeys import text_grams  # type: ignore[import-not-found]
    from zephyrex.lib.Environment import env
    from zephyrex.logic.AbstractLogicManager.models import FieldComparison

    if not isinstance(limit, int) or isinstance(limit, bool):
        raise HTTPException(status_code=422, detail="limit is a whole number from 1 to 50")
    limit = max(1, min(limit, FIND_LIMIT))
    campaign = _manager(model_registry, requester_id, CampaignManager).get(id=campaign_id)
    owners = {one for one in (str(campaign.id), str(getattr(campaign, "scenario_id", None) or "")) if one}
    setting_id = str(getattr(campaign, "setting_id", None) or "")
    system_id = str(getattr(campaign, "game_system_id", None) or "")
    grams, inflected, words = text_grams(text or ""), inflected_grams(text or ""), content_words(text or "")
    if not grams:
        return ItemsFound(items=[])
    keys = WorldKeyManager(requester_id=env("SYSTEM_ID"), model_registry=model_registry)
    items_within = [FieldComparison(keys.Model, "target_entity_type", "eq", "item"), keys_within(keys, owners, setting_id, unset=True)]
    rows: list[Any] = []
    exact = sorted(grams | inflected)
    for start in range(0, len(exact), KEY_BATCH):
        rows.extend(keys.list(filters=[FieldComparison(keys.Model, "key", "in", exact[start : start + KEY_BATCH]), *items_within]) or [])
    partial = sorted(one for one in words if len(one) >= PARTIAL_LETTERS)
    if partial:
        # Every word in one read: a word inside a key is looked for in each key within reach.
        rows.extend(keys.list(filters=[or_(*(keys.DB.key.contains(word, autoescape=True) for word in partial)), *items_within]) or [])
    excluded: Optional[frozenset[str]] = None
    best: dict[str, tuple[int, int, int]] = {}
    for row in rows:
        record_id, held = str(row.target_entity_id), str(row.campaign_id or "")
        if held:
            if held not in owners:
                continue
            reach = 0
        elif str(row.setting_id or "") == setting_id and setting_id:
            if excluded is None:
                excluded = era_excluded(model_registry, requester_id, str(campaign.id))
            if record_id in excluded:
                continue
            reach = 1
        elif not row.setting_id:
            reach = 2
        else:
            continue
        tier = key_tier(str(row.key), grams, inflected, words)
        if tier is None:
            continue
        rank = (tier[0], -tier[1], reach)
        if record_id not in best or rank < best[record_id]:
            best[record_id] = rank
    if not best:
        return ItemsFound(items=[])
    items = _manager(model_registry, requester_id, _item_manager())
    found: list[tuple[tuple[int, int, int], str, ItemFound]] = []
    ids = sorted(best)
    for start in range(0, len(ids), KEY_BATCH):
        for item in _live(items, [FieldComparison(items.Model, "id", "in", ids[start : start + KEY_BATCH])]):
            if getattr(item, "is_template", None):
                continue
            system = str(getattr(item, "game_system_id", None) or "")
            if system and system != system_id:
                continue
            name = str(item.name or "")
            found.append((best[str(item.id)], name.casefold(), ItemFound(id=str(item.id), name=name, kind=item.kind, stack_size=_quantity(item.stack_size), summary=_summary(getattr(item, "description", None)))))
    found.sort(key=lambda one: (one[0], one[1], one[2].id))
    return ItemsFound(items=[one[2] for one in found[:limit]])


class ItemMade(PlainModel):
    item_id: str = Field(..., description="The kind of item: give_item's item_id")
    name: str
    created: bool = Field(..., description="False when the campaign already saw a kind of that name")


def new_item(model_registry: Any, requester_id: str, campaign_id: str, name: str, description: str = "") -> ItemMade:
    """A plain kind of item of the campaign's own, for a thing taken in play that no kind covers
    (Zephyrex RPG, 2026-12-19: "pockets the brass customs seal" on a windowsill; find_items had no
    kind, so the person never carried it). The campaign's GM or SYSTEM only. The name comes from the
    player's line; kind misc, no value, weight or rules. A kind of that name the campaign already
    sees (find_items' reach, the name matched whole, case and spacing aside) is returned instead of
    a second one, with created false."""
    from zephyrex.extensions.rpg_core.BLL_RPGCore import CampaignManager, _manager  # type: ignore[import-not-found]
    from zephyrex.lib.Environment import env
    from zephyrex.lib.RecordTarget import can_edit

    plain = " ".join(str(name or "").split())
    if not plain:
        raise HTTPException(status_code=422, detail="name is the thing's name")
    if str(requester_id) == str(env("SYSTEM_ID")):
        CampaignManager.trusted(model_registry).get(id=campaign_id)
    else:
        _manager(model_registry, requester_id, CampaignManager).get(id=campaign_id)
        if not can_edit(model_registry, requester_id, "campaign", campaign_id):
            raise HTTPException(status_code=403, detail="Only the campaign's GM makes a kind of item")
    wanted = plain.casefold()
    for found in find_items(model_registry, requester_id, campaign_id, plain, FIND_LIMIT).items:
        if " ".join(found.name.split()).casefold() == wanted:
            return ItemMade(item_id=found.id, name=found.name, created=False)
    told = " ".join(str(description or "").split()) or None
    made = _manager(model_registry, requester_id, _item_manager()).create(name=plain, description=told, kind="misc", campaign_id=str(campaign_id))
    return ItemMade(item_id=str(made.id), name=str(made.name), created=True)


def _item_manager() -> Any:
    from zephyrex.extensions.world_inventory.BLL_WorldInventory import ItemManager  # type: ignore[import-not-found]

    return ItemManager
