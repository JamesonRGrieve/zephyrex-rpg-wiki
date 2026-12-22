# SPDX-License-Identifier: AGPL-3.0-or-later
"""rpg_core extension definition: depends on genealogy (Person) and world_spatial (Location), and
nothing depends back on it from Tier 1 (operator, 2026-11-20)."""

from datetime import datetime
from typing import Any, ClassVar, Optional

from zephyrex.extensions.AbstractExtensionProvider import AbstractStaticExtension, ability, backend_selector
from zephyrex.lib.Dependencies import Dependencies, EXT_Dependency


class RPGCoreExtension(AbstractStaticExtension):
    name: ClassVar[str] = "rpg_core"
    version: ClassVar[str] = "0.1.0"
    description: ClassVar[str] = (
        "Campaigns; widens Person into the character table and scopes world records to a campaign"
    )
    dependencies: ClassVar[Dependencies] = Dependencies(
        [
            EXT_Dependency(
                name="genealogy",
                friendly_name="Genealogy",
                optional=False,
                reason="rpg_core widens genealogy's Person into the character table",
            ),
            EXT_Dependency(
                name="world_spatial",
                friendly_name="World: places",
                optional=False,
                reason="rpg_core scopes locations to a campaign, and a person stands in a location",
            ),
            EXT_Dependency(
                name="world_social",
                friendly_name="World: organisations",
                optional=False,
                reason="rpg_core scopes factions to a campaign",
            ),
            EXT_Dependency(
                name="world_inventory",
                friendly_name="World: items",
                optional=False,
                reason="rpg_core scopes items to a campaign",
            ),
            EXT_Dependency(
                name="world_narrative",
                friendly_name="World: journals",
                optional=False,
                reason="rpg_core scopes journals to a campaign and writes session reports",
            ),
            EXT_Dependency(
                name="world_taxonomy",
                friendly_name="World: taxonomy",
                optional=False,
                reason="rpg_core scopes tags, categories and statuses to a campaign",
            ),
            EXT_Dependency(
                name="world_properties",
                friendly_name="World: property kits",
                optional=False,
                reason="rpg_core scopes property kits to a campaign or setting, and copies a template's properties",
            ),
            EXT_Dependency(
                name="attachments",
                friendly_name="Attachments",
                optional=True,
                reason="A record's picture (world_entities.picture) is its primary_image attachment",
            ),
            EXT_Dependency(
                name="acl_rbac",
                friendly_name="ACL / RBAC",
                optional=True,
                reason="Per-row visibility for GM-secret records",
            ),
        ]
    )

    # rpg-ai A24 calls these through loaded_ability(model_registry, "rpg_core", name). The caller
    # passes the registry and whose permissions they act with (the campaign's GM).

    @classmethod
    @ability("session_report")
    def session_report(
        cls,
        model_registry: Any,
        requester_id: str,
        campaign_id: str,
        title: str,
        body: str | list[Any],
        occurred_at: Optional[datetime] = None,
        session_number: Optional[int] = None,
        mentions: Optional[list[dict[str, str]]] = None,
    ) -> dict[str, str]:
        """Write a session report into the campaign as a journal; ``{"id": ...}``."""
        from zephyrex.extensions.rpg_core.BLL_RPGCore import (  # type: ignore[import-not-found]
            SessionReportIn,
            write_session_report,
        )

        report = SessionReportIn(
            campaign_id=campaign_id,
            title=title,
            body=body,
            occurred_at=occurred_at,
            session_number=session_number,
            mentions=mentions or [],
        )
        return {"id": write_session_report(model_registry, requester_id, report)}

    @classmethod
    @ability("session_report_get")
    def session_report_get(cls, model_registry: Any, requester_id: str, report_id: str) -> dict[str, Any]:
        """A session report as its review sheet reads it."""
        from zephyrex.extensions.rpg_core.BLL_RPGCore import read_session_report  # type: ignore[import-not-found]

        return read_session_report(model_registry, requester_id, report_id).model_dump(mode="json")

    @classmethod
    @ability("world_entities")
    def world_entities(
        cls,
        model_registry: Any,
        requester_id: str,
        campaign_id: str,
        since: Optional[datetime] = None,
        kinds: Optional[list[str]] = None,
        after: Optional[str] = None,
        limit: int = 100,
        include_setting: bool = False,
    ) -> dict[str, Any]:
        """A campaign's changed entities since a time, tombstones included (rpg-ai A15); with
        include_setting, its setting's canon too (S6)."""
        from zephyrex.extensions.rpg_core.BLL_RPGCore import world_entities  # type: ignore[import-not-found]

        return world_entities(model_registry, requester_id, campaign_id, since, kinds, after, limit, include_setting).model_dump(mode="json")

    @classmethod
    @ability("setting_canon")
    def setting_canon(
        cls,
        model_registry: Any,
        requester_id: str,
        setting_id: str,
        since: Optional[datetime] = None,
        kinds: Optional[list[str]] = None,
        after: Optional[str] = None,
        limit: int = 100,
    ) -> dict[str, Any]:
        """A setting's canon (its records with no campaign) changed since a time, tombstones included
        (S6): what rpg-ai's canon notices check against."""
        from zephyrex.extensions.rpg_core.BLL_RPGCore import setting_canon  # type: ignore[import-not-found]

        return setting_canon(model_registry, requester_id, setting_id, since, kinds, after, limit).model_dump(mode="json")

    @classmethod
    @ability("campaign_overlays")
    def campaign_overlays(cls, model_registry: Any, requester_id: str, campaign_id: str, ids: Optional[list[str]] = None) -> dict[str, Any]:
        """The campaign's overlays on its setting's canon (operator, 2026-11-30), all or those on
        ``ids``: {overlays: [{target_entity_type, target_entity_id, entry (Plate, none: canon's),
        summary, links: [{name, target_entity_type, target_entity_id}]}]}. Read them for the
        campaign in play: a canon record's entry and the names it resolves there (a setting-wide
        chart's pins to that campaign's places)."""
        from zephyrex.extensions.rpg_core.BLL_RPGCore import campaign_overlays  # type: ignore[import-not-found]

        return campaign_overlays(model_registry, requester_id, campaign_id, ids).model_dump(mode="json")

    @classmethod
    @ability("plot_state")
    def plot_state(cls, model_registry: Any, requester_id: str, campaign_id: str) -> list[dict[str, Any]]:
        """Each of a campaign's hooks with its state (W57): resolved, available, needs_check or blocked."""
        from zephyrex.extensions.rpg_core.BLL_RPGCore import plot_state  # type: ignore[import-not-found]

        return [hook.model_dump(mode="json") for hook in plot_state(model_registry, requester_id, campaign_id)]

    @classmethod
    @ability("world_entities_by_id")
    def world_entities_by_id(cls, model_registry: Any, requester_id: str, ids: list[str]) -> dict[str, Any]:
        """The named records, shaped as world_entities shapes them, under the requester's access; an id
        they can't see is absent (rpg-ai's sandbox cast)."""
        from zephyrex.extensions.rpg_core.BLL_RPGCore import world_entities_by_id  # type: ignore[import-not-found]

        return world_entities_by_id(model_registry, requester_id, ids).model_dump(mode="json")

    @classmethod
    @ability("instantiate_campaign")
    def instantiate_campaign(
        cls, model_registry: Any, requester_id: str, source_campaign_id: str, name: Optional[str] = None, pregens: Optional[list[str]] = None
    ) -> dict[str, Any]:
        """Copy on start: a playthrough of the scenario, with the setting's pregens picked (person
        ids) copied in too, {campaign, id_map} (source id → copy id)."""
        from zephyrex.extensions.rpg_core.BLL_RPGCore import instantiate_campaign  # type: ignore[import-not-found]

        return instantiate_campaign(model_registry, requester_id, source_campaign_id, name, pregens=pregens).model_dump(mode="json")

    @classmethod
    @ability("setting_pregens")
    def setting_pregens(cls, model_registry: Any, requester_id: str, setting_id: str) -> dict[str, Any]:
        """The setting's pregenerated player characters: {pregens: [{id, name, summary, picture_url,
        tags, source}]} (canon pcs tagged Pregen), for a party picker."""
        from zephyrex.extensions.rpg_core.BLL_RPGCore import setting_pregens  # type: ignore[import-not-found]

        return setting_pregens(model_registry, requester_id, setting_id).model_dump(mode="json")

    @classmethod
    @ability("campaign_clock")
    def campaign_clock(cls, model_registry: Any, requester_id: str, campaign_id: str) -> dict[str, Any]:
        """The campaign's in-world clock: {minutes, day, time} (day 1, 08:00 until advanced)."""
        from zephyrex.extensions.rpg_core.BLL_RPGCore import campaign_clock  # type: ignore[import-not-found]

        return campaign_clock(model_registry, requester_id, campaign_id).model_dump(mode="json")

    @classmethod
    @ability("advance_clock")
    def advance_clock(cls, model_registry: Any, requester_id: str, campaign_id: str, minutes: int, reason: Optional[str] = None) -> dict[str, Any]:
        """Its clock moved on (the campaign's GM's to do): {minutes, day, time, reason}."""
        from zephyrex.extensions.rpg_core.BLL_RPGCore import advance_clock  # type: ignore[import-not-found]

        return advance_clock(model_registry, requester_id, campaign_id, minutes, reason).model_dump(mode="json")

    @classmethod
    @ability("move_person")
    def move_person(cls, model_registry: Any, requester_id: str, person_id: str, location_id: str, reason: Optional[str] = None) -> dict[str, Any]:
        """A person moved by the GM, to a place in their campaign or its setting, recorded in their
        history: {person_id, from, to, at: {minutes, day, time} | null, reason}."""
        from zephyrex.extensions.rpg_core.BLL_RPGCore import move_person  # type: ignore[import-not-found]

        return move_person(model_registry, requester_id, person_id, location_id, reason).model_dump(mode="json", by_alias=True)

    @classmethod
    @ability("ensure_person")
    def ensure_person(cls, model_registry: Any, requester_id: str, campaign_id: str, name: str, summary: Optional[str] = None) -> dict[str, Any]:
        """The campaign's person called ``name`` (case aside), or a new NPC made GM only and in play,
        ``summary`` its entry: {id, name, created} (the campaign's GM's; rpg-ai, as a new speaker
        is saved)."""
        from zephyrex.extensions.rpg_core.BLL_RPGCore import ensure_person  # type: ignore[import-not-found]

        return ensure_person(model_registry, requester_id, campaign_id, name, summary).model_dump(mode="json")

    @classmethod
    @ability("ensure_location")
    def ensure_location(cls, model_registry: Any, requester_id: str, campaign_id: str, name: str, summary: Optional[str] = None, parent_id: Optional[str] = None) -> dict[str, Any]:
        """The campaign's place called ``name`` (case aside, by name or alias), or a new one under
        ``parent_id`` made GM only and in play, ``summary`` its entry: {id, name, created} (the
        campaign's GM's; rpg-ai, as the narrator moves the party somewhere unlisted)."""
        from zephyrex.extensions.rpg_core.BLL_RPGCore import ensure_location  # type: ignore[import-not-found]

        return ensure_location(model_registry, requester_id, campaign_id, name, summary, parent_id).model_dump(mode="json")

    @classmethod
    @backend_selector
    def select_backend(cls, ability_name: str, arguments: dict[str, Any]) -> Optional[str]:
        """Which backend serves a call to one of rpg_core's abilities (the operator, 2026-11-24,
        "Framework selector"): "foundry" when an id argument is a Foundry one ("fvtt:..."), or the
        call's campaign (its campaign_id, or that of the person or record it names) is kept in a
        Foundry world; else none (rpg_core's own)."""
        from zephyrex.extensions.rpg_core.BLL_RPGCore import selected_backend  # type: ignore[import-not-found]

        return selected_backend(arguments)

    @classmethod
    @ability("campaign_backend")
    def campaign_backend(
        cls,
        model_registry: Any,
        requester_id: str,
        campaign_id: Optional[str] = None,
        person_id: Optional[str] = None,
        world_id: Optional[str] = None,
    ) -> dict[str, Any]:
        """Where a campaign (or a person's campaign) is kept, for every native @backend_selector
        and external_vtt (Zephyrex Server's Foundry design): {"backend": "native" | "foundry",
        "world_id": the Foundry world's provider instance (PRV_Foundry) or none}. Read as the
        system (a selector runs before the ability's own access check); an unknown campaign or
        person is native. Given only ``world_id`` (external_vtt's id-only reads): the requester's
        Foundry campaign on that world, read as the requester, so a non-member finds none. The
        answer names the campaign it is for and whether the requester may read it:
        {"backend", "world_id", "campaign_id", "member"} (external_vtt's gate; the backend itself
        is routing, read as the system)."""
        from zephyrex.extensions.rpg_core.BLL_RPGCore import campaign_backend  # type: ignore[import-not-found]

        return campaign_backend(model_registry, campaign_id=campaign_id, person_id=person_id, world_id=world_id, requester_id=requester_id).model_dump(mode="json")

    @classmethod
    @ability("learn_fact")
    def learn_fact(
        cls,
        model_registry: Any,
        requester_id: str,
        person_id: str,
        target_entity_type: str,
        target_entity_id: str,
        text: Optional[str] = None,
        learned_in: Optional[str] = None,
    ) -> dict[str, Any]:
        """``person_id`` (a player's character) learns ``text`` about a record, or with no text knows
        of it (which opens a record kept to the GM to them), learned in the session report
        ``learned_in``: {known_fact: {id, person_id, target_entity_type, target_entity_id, text,
        learned_in_journal_id, campaign_id, ...}, created}; the same fact twice is one row. The
        person's campaign's GM's to do (the AI GM, when a scene reveals something)."""
        from zephyrex.extensions.rpg_core.BLL_RPGCore import learn_fact  # type: ignore[import-not-found]

        return learn_fact(model_registry, requester_id, person_id, target_entity_type, target_entity_id, text, learned_in).model_dump(mode="json")

    @classmethod
    @ability("current_attitudes")
    def current_attitudes(cls, model_registry: Any, requester_id: str, campaign_id: str, person_ids: list[str]) -> dict[str, dict[str, str]]:
        """How each of the campaign's ``person_ids`` regards each other one now, and the party, for
        combat sides (operator, 2026-11-24): {who_id: {"party": attitude, toward_id: attitude}},
        the scale's band of the current disposition (resolved triggers, else the default); a pair
        with none, or "missing", is absent. Read only; at most 100 people."""
        from zephyrex.extensions.rpg_core.BLL_RPGCore import current_attitudes  # type: ignore[import-not-found]

        return current_attitudes(model_registry, requester_id, campaign_id, person_ids)

    @classmethod
    @ability("set_attitude")
    def set_attitude(cls, model_registry: Any, requester_id: str, person_id: str, toward: str, attitude: str, note: Optional[str] = None) -> dict[str, Any]:
        """How ``person_id`` regards ``toward`` ("party", a person or an organisation) from now on,
        written back by play: the disposition in effect changes (else a default is made), so
        current_attitudes reads it at once: {person_id, toward, attitude, disposition_id, created}.
        The attitude is on contract attitudes or a nuance of one. The person's GM's to do."""
        from zephyrex.extensions.rpg_core.BLL_RPGCore import set_attitude  # type: ignore[import-not-found]

        return set_attitude(model_registry, requester_id, person_id, toward, attitude, note).model_dump(mode="json")

    @classmethod
    @ability("items_at")
    def items_at(cls, model_registry: Any, requester_id: str, location_id: str, include_inside: bool = False) -> dict[str, Any]:
        """What lies at a place, nobody carrying it (and what the place itself holds); with
        include_inside, the places inside it too: {items: [{item_instance_id, item_id, name, kind,
        quantity, owner_person_id, owner_faction_id, owner_name, held_by}]}: whose each is, so a
        take by anyone else reads as a theft."""
        from zephyrex.extensions.rpg_core.Items import items_at  # type: ignore[import-not-found]

        return items_at(model_registry, requester_id, location_id, include_inside).model_dump(mode="json")

    @classmethod
    @ability("items_carried")
    def items_carried(cls, model_registry: Any, requester_id: str, person_ids: list[str]) -> dict[str, Any]:
        """What each person carries (at most 100): {items: {person_id: [item, ...]}}, items shaped as
        items_at's; gear they own that nothing holds and lies nowhere counts as carried."""
        from zephyrex.extensions.rpg_core.Items import items_carried  # type: ignore[import-not-found]

        return items_carried(model_registry, requester_id, person_ids).model_dump(mode="json")

    @classmethod
    @ability("take_item")
    def take_item(cls, model_registry: Any, requester_id: str, person_id: str, item_instance_id: str, quantity: Optional[int] = None) -> dict[str, Any]:
        """The person picks up an item lying free (all, or ``quantity`` split off its stack; a
        stackable item merges into the same stack they carry): {item_instance_id, taken, left,
        owner_person_id, owner_faction_id, owner_name}. 409 when another person or an organisation
        carries it; the owner never changes (someone else's: a theft, for rpg-ai to react to)."""
        from zephyrex.extensions.rpg_core.Items import take_item  # type: ignore[import-not-found]

        return take_item(model_registry, requester_id, person_id, item_instance_id, quantity).model_dump(mode="json")

    @classmethod
    @ability("spend_item")
    def spend_item(cls, model_registry: Any, requester_id: str, person_id: str, item_instance_id: str, quantity: int = 1) -> dict[str, Any]:
        """The person uses up ``quantity`` of an item they carry; at 0 it is gone:
        {item_instance_id, spent, left}. 409 when they don't carry it."""
        from zephyrex.extensions.rpg_core.Items import spend_item  # type: ignore[import-not-found]

        return spend_item(model_registry, requester_id, person_id, item_instance_id, quantity).model_dump(mode="json")

    @classmethod
    @ability("give_item")
    def give_item(cls, model_registry: Any, requester_id: str, person_id: str, item_id: str, quantity: int = 1) -> dict[str, Any]:
        """``quantity`` of a kind of item (an Item's id) made for the person, owned and carried by
        them, as starting equipment is: {item_instance_id, quantity}; a stackable item merges into
        the stack of it they own and carry."""
        from zephyrex.extensions.rpg_core.Items import give_item  # type: ignore[import-not-found]

        return give_item(model_registry, requester_id, person_id, item_id, quantity).model_dump(mode="json")

    @classmethod
    @ability("record_sightings")
    def record_sightings(cls, model_registry: Any, requester_id: str, campaign_id: str, sightings: list[dict[str, Any]]) -> dict[str, Any]:
        """Where the campaign's party last saw each person, as scenes change: sightings
        [{person_id, location_id, seen_at?}] (now when none), each kept only when newer than the
        one held: {recorded: n}. The campaign's GM or SYSTEM only; people and places of the
        campaign or its setting's canon."""
        from zephyrex.extensions.rpg_core.Sightings import record_sightings  # type: ignore[import-not-found]

        return record_sightings(model_registry, requester_id, campaign_id, sightings).model_dump(mode="json")

    @classmethod
    @ability("party_sightings")
    def party_sightings(cls, model_registry: Any, requester_id: str, campaign_id: str) -> dict[str, Any]:
        """Where the campaign's party last saw each person, for anyone who sees the campaign (the
        party's knowledge is shared at the table): {sightings: [{person_id, location_id,
        seen_at}]}, newest first. A person never seen has no row."""
        from zephyrex.extensions.rpg_core.Sightings import party_sightings  # type: ignore[import-not-found]

        return party_sightings(model_registry, requester_id, campaign_id).model_dump(mode="json")

    @classmethod
    @ability("find_items")
    def find_items(cls, model_registry: Any, requester_id: str, campaign_id: str, text: str, limit: int = 8) -> dict[str, Any]:
        """The kinds of item a line of play could mean ("grabs a tankard off the table"), from what
        the campaign sees (its own, its scenario's, its setting's canon and items of no setting; of
        no game system or the campaign's), never invented: {items: [{id, name, kind, stack_size}]},
        whole name first, then singular or plural, then a shared word; at most ``limit`` (1 to 50).
        An id is give_item's item_id."""
        from zephyrex.extensions.rpg_core.Items import find_items  # type: ignore[import-not-found]

        return find_items(model_registry, requester_id, campaign_id, text, limit).model_dump(mode="json")

    @classmethod
    @ability("new_item")
    def new_item(cls, model_registry: Any, requester_id: str, campaign_id: str, name: str, description: str = "") -> dict[str, Any]:
        """A plain kind of item of the campaign's own, for a thing taken in play that find_items
        has no kind for, named from the player's line (kind misc; no value, weight or rules):
        {item_id, name, created}. The campaign's GM or SYSTEM only. A kind of that name the
        campaign already sees is returned instead, created false. The item_id is give_item's."""
        from zephyrex.extensions.rpg_core.Items import new_item  # type: ignore[import-not-found]

        return new_item(model_registry, requester_id, campaign_id, name, description).model_dump(mode="json")

    @classmethod
    @ability("export_state", agent_invocable=False)
    def export_state(cls, model_registry: Any, requester_id: str, campaign_id: str) -> dict[str, Any]:
        """The campaign's play state as a value, for an in-chat fork to restore (Zephyrex RPG,
        2026-12-19): its clock; each of its people's place, death date and known_to_party; item
        instances and who holds them; dispositions; hooks' resolution; party sightings. Its own
        records only, never canon; versioned, in a stable order. The campaign's GM or SYSTEM only."""
        from zephyrex.extensions.rpg_core.ForkState import export_state  # type: ignore[import-not-found]

        return export_state(model_registry, requester_id, campaign_id)

    @classmethod
    @ability("restore_state", agent_invocable=False)
    def restore_state(cls, model_registry: Any, requester_id: str, campaign_id: str, state: dict[str, Any]) -> dict[str, Any]:
        """Put the campaign's play state back as export_state gave it: {restored: {kind: n}, remade:
        {old item instance id: new}, not_restored: [{kind, ids, why}]}. Ordinary updates, never a
        record deleted; holdings are put back exactly, and an item instance not in the state is
        left held and owned by no one and lying nowhere. A state not export_state's for this campaign is
        refused (422) before anything is written. The campaign's GM or SYSTEM only."""
        from zephyrex.extensions.rpg_core.ForkState import restore_state  # type: ignore[import-not-found]

        return restore_state(model_registry, requester_id, campaign_id, state).model_dump(mode="json")

    @classmethod
    @ability("drop_item")
    def drop_item(
        cls, model_registry: Any, requester_id: str, person_id: str, item_instance_id: str, quantity: Optional[int] = None, location_id: Optional[str] = None
    ) -> dict[str, Any]:
        """The person puts down an item they carry (all, or ``quantity``) at ``location_id`` or where
        they are: {item_instance_id, dropped, location_id}; a stackable item merges into the same
        stack lying there. 422 when they are nowhere and no place is named."""
        from zephyrex.extensions.rpg_core.Items import drop_item  # type: ignore[import-not-found]

        return drop_item(model_registry, requester_id, person_id, item_instance_id, quantity, location_id).model_dump(mode="json")

    @classmethod
    @ability("campaign_framing")
    def campaign_framing(cls, model_registry: Any, requester_id: str, campaign_id: str) -> dict[str, Any]:
        """A campaign's framing for the narrator: {"campaign_framing": {campaign_id, name,
        description, framing, gm_notes ("" for anyone but its GM), setting {id, name, tone} | null,
        play_styles, from_scenario}}; a playthrough with none of its own takes its scenario's."""
        from zephyrex.extensions.rpg_core.BLL_RPGCore import campaign_framing  # type: ignore[import-not-found]

        return {"campaign_framing": campaign_framing(model_registry, requester_id, campaign_id).model_dump(mode="json")}

    @classmethod
    @ability("remove_orphaned_records", agent_invocable=False)
    def remove_orphaned_records(cls, model_registry: Any, requester_id: str, dry_run: bool = False) -> dict[str, Any]:
        """The requester's records whose campaign was deleted before deleting took them along,
        removed with their links, properties and pictures: {campaigns, removed: {type: count}}.
        dry_run counts what would go (the campaigns it treats as gone, and each type) and deletes
        nothing."""
        from zephyrex.extensions.rpg_core.BLL_RPGCore import remove_orphaned_records  # type: ignore[import-not-found]

        return remove_orphaned_records(model_registry, requester_id, dry_run=dry_run).model_dump(mode="json")

    @classmethod
    @ability("update_person")
    def update_person(cls, model_registry: Any, requester_id: str, person_id: str, fields: dict[str, Any]) -> dict[str, Any]:
        """Fill in a person (an agent's NPC): fields from summary, entry (Markdown), personality,
        motive, voice, picture (an https link or an uploaded asset's id): {id, name, updated}."""
        from zephyrex.extensions.rpg_core.BLL_RPGCore import update_person  # type: ignore[import-not-found]

        return update_person(model_registry, requester_id, person_id, fields).model_dump(mode="json")

    @classmethod
    @ability("elevate_person")
    def elevate_person(cls, model_registry: Any, requester_id: str, person_id: str) -> dict[str, Any]:
        """A playthrough's person copied into its scenario (or linked to the one it has by name):
        {person_id, scenario_person_id, scenario_id, created}."""
        from zephyrex.extensions.rpg_core.BLL_RPGCore import elevate_person  # type: ignore[import-not-found]

        return elevate_person(model_registry, requester_id, person_id).model_dump(mode="json")

    @classmethod
    @ability("world_entities_matching")
    def world_entities_matching(
        cls, model_registry: Any, requester_id: str, campaign_id: str, text: str, limit: int = 50, include_setting: bool = True, tags: Optional[list[str]] = None
    ) -> dict[str, Any]:
        """Only the records the text names (name, alias or keyword, whole words, any case) plus the
        always-active, from the campaign and its setting's canon, through the key index:
        {world_entities: [...], matched: {id: [keys]}}. The narrator's relevance read."""
        from zephyrex.extensions.rpg_core.BLL_RPGCore import world_entities_matching  # type: ignore[import-not-found]

        return world_entities_matching(model_registry, requester_id, campaign_id, text, limit, include_setting, tags).model_dump(mode="json")

    @classmethod
    @ability("import_card_person")
    def import_card_person(cls, model_registry: Any, requester_id: str, card: dict[str, Any]) -> dict[str, Any]:
        """A SillyTavern character card as an NPC of the requester's own "Characters" campaign, to chat
        with outside any scenario: {person_id, campaign_id}. The card's fields by the spec's names or
        first_message / example_messages; avatar an https link or an uploaded asset's id. Not found
        by name: each call makes a person."""
        from zephyrex.extensions.rpg_core.CardPerson import import_card_person  # type: ignore[import-not-found]

        return import_card_person(model_registry, requester_id, card).model_dump()

    @classmethod
    @ability("lore_search")
    def lore_search(
        cls,
        model_registry: Any,
        requester_id: str,
        campaign_id: str,
        text: str,
        k: int = 20,
        token_budget: int = 2000,
        kinds: Optional[list[str]] = None,
        tags: Optional[list[str]] = None,
        include_setting: bool = True,
        focus: Optional[str] = None,
    ) -> dict[str, Any]:
        """The campaign's lore passages for a text, best first, to ``k`` and ``token_budget``: the
        records the text names first, then full-text, trigram and vector ranks fused (RRF). With a
        long text, ``focus`` is what those three read instead (its last line or two; at most 200
        characters for the trigram, which finds a misspelt name), and the setting's plain items
        come last. gm_only: the record is kept to the GM, never for a character's prompt.
        {passages: [{id, record_id, record_type, name, path, text, tokens, source, page, score,
        gm_only, ranks}], methods: {exact, text, trigram, vector: used | basic | skipped: why | unavailable: why}}."""
        from zephyrex.extensions.rpg_core.LoreSearch import lore_search  # type: ignore[import-not-found]

        return lore_search(model_registry, requester_id, campaign_id, text, k, token_budget, kinds, tags, include_setting, focus).model_dump(mode="json")

    @classmethod
    @ability("import_book", agent_invocable=False)
    def import_book(
        cls,
        model_registry: Any,
        requester_id: str,
        setting_id: str,
        game_system_id: Optional[str],
        slug: str,
        title: str,
        pages: list[Any],
        dry_run: bool = False,
    ) -> dict[str, Any]:
        """A transcribed book's pages ([(page, blocks)]) as passages of its setting's canon for
        lore_search, replacing an earlier import of it: {passages}. In process only (book_import);
        the operator's instance alone holds book text."""
        from zephyrex.extensions.rpg_core.LoreSearch import import_book  # type: ignore[import-not-found]

        return {"passages": import_book(model_registry, requester_id, setting_id, game_system_id, slug, title, [(int(page), blocks) for page, blocks in pages], dry_run)}

    @classmethod
    @ability("rebuild_lore_chunks", agent_invocable=False)
    def rebuild_lore_chunks(cls, model_registry: Any, requester_id: str) -> dict[str, Any]:
        """Cut the requester's records made before the lore index (rpg_core 017) into passages:
        {kind: records indexed}. Run once after 017; the hooks keep it current after."""
        from zephyrex.extensions.rpg_core.LoreSearch import rebuild_lore_chunks  # type: ignore[import-not-found]

        return rebuild_lore_chunks(model_registry, requester_id)

    @classmethod
    @ability("register_instantiate_hook", agent_invocable=False)
    def register_instantiate_hook(cls, model_registry: Any, requester_id: str, hook: Any) -> dict[str, Any]:
        """A composing app's hook, called after each scenario start with (model_registry,
        requester_id, source_campaign_id, new_campaign_id, id_map) to copy its own rows (rpg-ai's
        frame; the VTT's scenes and tokens): {"registered": bool}, false when that hook was already
        registered. A failing hook is logged and never undoes the start."""
        from zephyrex.extensions.rpg_core.BLL_RPGCore import register_instantiate_hook  # type: ignore[import-not-found]

        return {"registered": register_instantiate_hook(hook)}

    @classmethod
    @ability("known_names")
    def known_names(cls, model_registry: Any, requester_id: str, campaign_id: str) -> dict[str, Any]:
        """Whose names the party knows (operator, 2026-11-25: NPCs read by a generic description,
        WorldEntity.unnamed_as, until the party learns their name): {party: [person ids], by_pc:
        {pc_id: [person ids]}}. Knowing of a person (learn_fact with no text) is knowing their name;
        the PCs know each other. One read per round."""
        from zephyrex.extensions.rpg_core.BLL_RPGCore import known_names  # type: ignore[import-not-found]

        return known_names(model_registry, requester_id, campaign_id).model_dump()

    @classmethod
    @ability("register_remove_hook", agent_invocable=False)
    def register_remove_hook(cls, model_registry: Any, requester_id: str, hook: Any) -> dict[str, Any]:
        """Add a hook called when a campaign's records are removed (its delete, and
        remove_orphaned_records) with (model_registry, requester_id, campaign_ids, record_ids,
        dry_run), before the records go; it removes its own rows on them and answers {label: count}
        (VTT's traits, scenes and tokens). A failure is logged and never stops the removal; the
        same hook twice is a no-op: {"registered": bool}."""
        from zephyrex.extensions.rpg_core.BLL_RPGCore import register_remove_hook  # type: ignore[import-not-found]

        return {"registered": register_remove_hook(hook)}

    @classmethod
    @ability("register_adopt_hook", agent_invocable=False)
    def register_adopt_hook(cls, model_registry: Any, requester_id: str, hook: Any) -> dict[str, Any]:
        """A composing app's hook, called after each setting is made system level (system_adopt, the
        SRD's content: operator, 2026-11-25) with (model_registry, setting_id, scenario_ids, id_map,
        dry_run), to adopt its own rows and turn references to a merged duplicate's ids (VTT's
        scenes and sheets); it may return lines for the report: {"registered": bool}."""
        from zephyrex.extensions.rpg_core.SystemAdopt import register_adopt_hook  # type: ignore[import-not-found]

        return {"registered": register_adopt_hook(hook)}

    @classmethod
    @ability("register_embedder", agent_invocable=False)
    def register_embedder(cls, model_registry: Any, requester_id: str, embed: Any, model: str) -> dict[str, Any]:
        """The composing app's embedder (texts in, 768-wide vectors out; rpg-ai's "embed"-role
        endpoint, nomic-embed-text-v1.5 with no prefixes: the wiki adds "search_document: " and
        "search_query: "). Recorded on each passage as embedded_model."""
        from zephyrex.extensions.rpg_core.LoreSearch import register_embedder  # type: ignore[import-not-found]

        register_embedder(embed, model)
        return {"model": model}

    @classmethod
    def register_services(cls, model_registry: Any, requester_id: str) -> list[Any]:
        """The lore embedding loop (LoreSearch.LoreEmbeddingService): idle without an embedder or
        off Postgres."""
        from zephyrex.extensions.rpg_core.LoreSearch import LoreEmbeddingService  # type: ignore[import-not-found]

        return [LoreEmbeddingService(requester_id=requester_id, model_registry=model_registry)]

    @classmethod
    @ability("rebuild_world_keys", agent_invocable=False)
    def rebuild_world_keys(cls, model_registry: Any, requester_id: str) -> dict[str, Any]:
        """Index the requester's records made before the key index existed: {kind: records indexed}.
        Run once after rpg_core 016; the hooks keep it current after."""
        from zephyrex.extensions.rpg_core.BLL_RPGCore import rebuild_world_keys  # type: ignore[import-not-found]

        return rebuild_world_keys(model_registry, requester_id)

    @classmethod
    @ability("campaign_documents")
    def campaign_documents(cls, model_registry: Any, requester_id: str, campaign_id: str) -> dict[str, Any]:
        """Each of the campaign's records' full text, journals first: {"campaign_documents": [{id, kind,
        name, text, gm_only}]} (Parity's data bank)."""
        from zephyrex.extensions.rpg_core.BLL_RPGCore import campaign_documents  # type: ignore[import-not-found]

        return campaign_documents(model_registry, requester_id, campaign_id).model_dump(mode="json")

