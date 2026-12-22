# SPDX-License-Identifier: AGPL-3.0-or-later
"""The fixture vault into a real server through its API, and again: the second run changes nothing."""

import json
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from zephyrex.testing.factories import create_user

from rpg_wiki_app import create

# The fixture vault's Holst.png is uploaded as his picture.
pytestmark = pytest.mark.usefixtures("memory_store")
from vault_import.api import Api
from vault_import.testing import setting_of
from vault_import.importer import Importer
from vault_import.notes import read_vault

FIXTURE = Path(__file__).parent / "fixtures" / "vault"


@pytest.fixture(scope="module")
def server() -> TestClient:
    return TestClient(create())


@pytest.fixture(scope="module")
def api(server: TestClient) -> Api:
    user = create_user(server)
    api = Api(server, {"Authorization": f"Bearer {user.jwt}"})
    api.fantasy = setting_of(api, "fixture-fantasy")  # type: ignore[attr-defined]
    api.grimdark = setting_of(api, "fixture-grimdark")  # type: ignore[attr-defined]
    return api


def _one(api: Api, kind: str, campaign: str, name: str) -> dict[str, Any]:
    [found] = [row for row in api.list(kind, campaign_id=campaign) if row["name"] == name]
    return found


def test_the_vault_imports_with_its_links_and_a_second_run_changes_nothing(server: TestClient, api: Api) -> None:
    first = Importer(api, setting_slug=api.fantasy).run(read_vault(FIXTURE))
    assert first.refused == [], first.refused
    assert len(first.created) == 13, first.created  # the campaign and twelve records
    assert first.skipped == [
        ("Characters/Stray.md", "no campaign: and not setting_wide: true"),
        # The wiki alone serves no game systems (VTT's): its system: waits for a composed app.
        ("Lore/The Split Antler Framing.md", "its system and editions: this back end serves no game systems"),
        # Nor a starting level (VTT's campaigns.starting_level).
        ("Lore/The Split Antler Framing.md", "its starting_level: this back end keeps no starting level"),
    ]
    assert first.unresolved == {"Characters/Holst.md": ["Nobody Here"]}
    # Its map: waits for a composed app too (VTT's rpg_scene makes a place's scenes).
    assert first.maps == [("Locations/Brindlemarsh Stable.md", "skipped (this back end serves no scenes)")]
    # The vault's own kind fields read as kinds; a word that isn't one is reported, never guessed.
    assert first.unread.get("Locations/The Fens.md") == ["location_type: warp-passage (not one of the location kinds)"]

    [campaign] = [row for row in api.list("campaign") if row["name"] == "The Split Antler" and api.mine(row)]
    dnd = next(row for row in api.list("setting") if row["slug"] == api.fantasy)
    assert campaign["setting_id"] == dnd["id"]
    # The campaign's provenance is its framing note's; a note's own is its record's (homebrew when none).
    assert (campaign["provenance"], campaign["source"]) == ("adapted", "The Lost Mine of Phandelver, Wizards of the Coast")
    assert campaign["is_scenario"] is True  # play starts a copy of it
    assert campaign["description"] == "A stable town at the edge of the fens."  # its framing note's
    framing = _one(api, "journal", campaign["id"], "The Split Antler — Framing")
    assert framing["kind"] == "campaign_framing"
    # Its framing note's tags are the campaign's play styles: shared ones matched, the rest its own.
    styles = {str(row["id"]): str(row["name"]) for row in api.list("taxon", kind="play_style")}
    links = api.list("entity_taxon", target_entity_type="campaign", target_entity_id=campaign["id"])
    tagged = sorted(styles[str(row["taxon_id"])] for row in links if str(row["taxon_id"]) in styles)
    assert tagged == ["combat-heavy", "mystery", "slow burn"]
    # Imported from a vault: scenario_repair's origin tag (a category), checked at the run's end.
    categories = {str(row["id"]): str(row["name"]) for row in api.list("taxon", kind="category")}
    assert [categories[str(row["taxon_id"])] for row in links if str(row["taxon_id"]) in categories] == ["Imported"]
    assert api.list("entity_taxon", target_entity_type="journal", target_entity_id=framing["id"]) == []
    world = campaign["id"]
    fens, marsh, stable = (_one(api, "location", world, name) for name in ("The Fens", "Brindlemarsh", "Brindlemarsh Stable"))
    assert (marsh["parent_id"], stable["parent_id"], json.loads(marsh["aliases"])) == (fens["id"], marsh["id"], ["The Marsh Town"])
    mention = next(child for child in json.loads(marsh["entry"])[1]["children"] if child.get("type") == "mention")
    assert (mention["target_entity_id"], mention["children"]) == (stable["id"], [{"text": "stable"}])

    holst, dingus = _one(api, "person", world, "Holst"), _one(api, "person", world, "Dingus")
    # A same-name image beside a note is the record's picture, as world_entities returns it.
    synced = {entity["name"]: entity for entity in server.get(f"/v1/world_entity?campaign_id={world}", headers=api.headers).json()["world_entities"]}
    assert synced["Holst"]["picture"] is not None and synced["Holst"]["picture"].startswith("/v1/asset/")
    # Or its image: by link, as it is.
    assert synced["Dingus"]["picture"] == "https://static.wikia.nocookie.net/forgottenrealms/images/d/d1/Halfling.png"
    # How each reads to a party that doesn't know their name: the note's unnamed_as, else a generic
    # (Dingus's note gives no race, Role or gender).
    assert (holst["unnamed_as"], synced["Holst"]["unnamed_as"], synced["Dingus"]["unnamed_as"]) == ("a broad man smelling of horses",) * 2 + ("a stranger",)
    # The note's gender: on the record itself, for pronouns (Dingus's note gives none).
    assert (holst["gender"], synced["Holst"]["gender"], synced["Dingus"]["gender"]) == ("male", "male", None)
    # The note's known: party, the party knows him by name from the start.
    assert (holst["known_to_party"], dingus.get("known_to_party")) == (True, None)
    # The note's invariants: the lines he never crosses (Dingus's note gives none).
    assert (json.loads(holst["invariants"]), dingus.get("invariants")) == (["Never turns away a lame horse", "Never sells to the Circle Compact on credit"], None)
    # Where the scenario starts him (start_location:), not where the vault has him now (location:).
    assert holst["location_id"] == marsh["id"]
    # The stable's loot, lying free there: three shards that are Holst's (the stable's owner:) and
    # one that is the Circle Compact's (its entry's own owner:), for rpg-ai to read a theft by.
    circle_id = _one(api, "faction", world, "Circle Compact")["id"]
    lying = [one for one in api.list("item_instance", location_id=stable["id"]) if one.get("item_id") == _one(api, "item", world, "Waystone Shard")["id"]]
    assert sorted((one["quantity"], one.get("owner_person_id"), one.get("owner_faction_id")) for one in lying) == [(1, None, circle_id), (3, holst["id"], None)]
    assert all(api.list("entity_inventory", item_instance_id=one["id"]) == [] for one in lying)
    assert (json.loads(holst["keywords"]), json.loads(holst["voice"])["first_message"]) == (["stablemaster"], "Stalls are full.")
    properties = {row["key"]: row for row in api.properties("person", holst["id"])}
    assert (properties["Role"]["value"], properties["GM only"]["is_private"], properties["vault_path"]["value"]) == ("Stablemaster", True, "Characters/Holst.md")
    [disposition] = api.list("disposition", person_id=holst["id"])
    assert (disposition["target_person_id"], disposition["attitude"], disposition["note"]) == (dingus["id"], "wary", "Paid late once.")
    circle = _one(api, "faction", world, "Circle Compact")
    assert api.list("relationship", person_id=holst["id"], target_faction_id=circle["id"])[0]["kind"] == "member"

    quest, shard, ask = (_one(api, "hook", world, name) for name in ("Fix the Waystone", "Find the Shard", "Ask Holst"))
    assert api.list("hook_dependency", parent_hook_id=ask["id"], child_hook_id=shard["id"])
    assert api.list("hook_dependency", parent_hook_id=shard["id"], child_hook_id=quest["id"])
    assert shard["resolved_at"] is not None and quest["resolved_at"] is None

    item = _one(api, "item", world, "Waystone Shard")
    assert (stable["kind"], ask["kind"], item["kind"], fens["kind"]) == ("building", "side_quest", "misc", None)
    [holding] = api.list("entity_inventory", target_entity_type="person", target_entity_id=dingus["id"])
    instance, _etag = api.get("item_instance", holding["item_instance_id"])
    assert (instance["item_id"], instance["owner_person_id"], holding["quantity"]) == (item["id"], dingus["id"], 1)
    # Holst's note carries two of it too: his own instance, held by him.
    [carried] = api.list("entity_inventory", target_entity_type="person", target_entity_id=holst["id"])
    his, _etag = api.get("item_instance", carried["item_instance_id"])
    assert (his["item_id"], his["owner_person_id"], carried["quantity"]) == (item["id"], holst["id"], 2)
    journal = _one(api, "journal", world, "Session 1 — Arrival")
    assert (journal["session_number"], journal["occurred_at"][:10]) == (1, "2026-11-01")
    assert (journal["provenance"], journal["source"]) == ("adapted", "The Lost Mine of Phandelver, Wizards of the Coast, ch. 1")
    assert (holst["provenance"], holst["source"]) == ("homebrew", None)

    second = Importer(api, setting_slug=api.fantasy).run(read_vault(FIXTURE))
    assert (second.created, second.updated, second.refused) == ([], [], [])
    assert len(second.unchanged) == 12


def test_a_dry_run_writes_nothing(server: TestClient) -> None:
    user = create_user(server)
    api = Api(server, {"Authorization": f"Bearer {user.jwt}"})
    api.fantasy = setting_of(api, "fixture-fantasy")  # type: ignore[attr-defined]
    api.grimdark = setting_of(api, "fixture-grimdark")  # type: ignore[attr-defined]
    report = Importer(api, setting_slug=api.fantasy, dry_run=True).run(read_vault(FIXTURE))
    assert len(report.created) == 13
    # The link pass's names reported as the real run reports them (a relation to no one).
    assert report.unresolved == {"Characters/Holst.md": ["Nobody Here"]}
    assert [row for row in api.list("campaign") if row["name"] == "The Split Antler" and api.mine(row)] == []


def test_new_records_are_made_one_plural_create_a_kind(server: TestClient) -> None:
    """The operator: no one request per entity. Pass 1's new records go one plural create per kind."""

    class Counting(Api):
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            super().__init__(*args, **kwargs)
            self.singles: list[str] = []
            self.batches: list[tuple[str, int]] = []

        def create(self, resource: str, **fields: Any) -> dict[str, Any]:
            self.singles.append(resource)
            return super().create(resource, **fields)

        def create_many(self, resource: str, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
            self.batches.append((resource, len(rows)))
            return super().create_many(resource, rows)

    user = create_user(server)
    api = Counting(server, {"Authorization": f"Bearer {user.jwt}"})
    api.fantasy = setting_of(api, "fixture-fantasy")  # type: ignore[attr-defined]
    api.grimdark = setting_of(api, "fixture-grimdark")  # type: ignore[attr-defined]
    report = Importer(api, setting_slug=api.fantasy).run(read_vault(FIXTURE))
    assert report.refused == [], report.refused
    records = {"person", "location", "faction", "item", "journal", "hook"}
    kinds = [resource for resource, count in api.batches if count]
    # One plural create a kind (taxa and statuses have theirs too: batching_test).
    assert sorted(kinds) == sorted(set(kinds)) and sum(count for resource, count in api.batches if resource in records) == 12
    # No record of the six kinds is made alone (the campaign, its tags and links are their own calls).
    assert not {"person", "location", "faction", "item", "journal", "hook"} & set(api.singles)


def test_dh_campaign_types_read_as_the_contracts(server: TestClient, tmp_path: Path) -> None:
    """dh-campaign's own schema (its Templates/): character, quest, note and vehicle are a person, a
    hook, a journal and a vessel; a pregen with no kind is a PC; note_type gives a note's kind."""
    notes = {
        "OneShots/Ash/Ash Framing.md": "---\nentity_type: journal\nkind: campaign_framing\ncampaign: Ash Run\nname: Ash Run\n---\nThe frame.\n",
        "OneShots/Ash/Pregens/Vael.md": "---\nentity_type: character\ncampaign: Ash Run\nrole: Acolyte. Pregen, the Sage.\n---\nA sage.\n",
        "OneShots/Ash/Characters/Orrin.md": "---\nentity_type: character\nkind: npc\ncampaign: Ash Run\n---\nA clerk.\n",
        "OneShots/Ash/Quests/Find the Cell.md": "---\nentity_type: quest\nquest_type: side\ncampaign: Ash Run\n---\nFind it.\n",
        "OneShots/Ash/Notes/GM Notes.md": "---\nentity_type: note\nnote_type: gm-reference\ncampaign: Ash Run\n---\nSecrets.\n",
        "OneShots/Ash/Locations/The Pale Wake.md": "---\nentity_type: vehicle\nlocation_type: vessel\ncampaign: Ash Run\n---\nA frigate.\n",
    }
    for path, text in notes.items():
        (tmp_path / path).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / path).write_text(text, encoding="utf-8")
    user = create_user(server)
    api = Api(server, {"Authorization": f"Bearer {user.jwt}"})
    api.fantasy = setting_of(api, "fixture-fantasy")  # type: ignore[attr-defined]
    api.grimdark = setting_of(api, "fixture-grimdark")  # type: ignore[attr-defined]
    report = Importer(api, setting_slug=api.fantasy).run(read_vault(tmp_path))
    assert report.skipped == [] and report.refused == [], (report.skipped, report.refused)
    assert not any("kind" in field or "_type" in field for fields in report.unread.values() for field in fields), report.unread
    [campaign] = [row for row in api.list("campaign") if row["name"] == "Ash Run"]
    kinds = {kind: {row["name"]: row.get("kind") for row in api.list(kind, campaign_id=campaign["id"])} for kind in ("person", "hook", "journal", "location")}
    assert kinds["person"] == {"Vael": "pc", "Orrin": "npc"}
    assert kinds["hook"] == {"Find the Cell": "side_quest"}
    assert kinds["journal"]["GM Notes"] == "note"
    assert kinds["location"] == {"The Pale Wake": "vessel"}


def test_a_dry_run_reports_the_links_the_real_run_does(server: TestClient, tmp_path: Path) -> None:
    """Zephyrex RPG, 2026-11-30: dev's 40k dry run said no unresolved links, the real run 124, all
    `faction:` names with no faction. The dry run now names the link pass's links too."""
    notes = {
        "Characters/Vex.md": '---\nentity_type: person\ncampaign: Ash Run\nfaction: "[[No Such Order]]"\ncarries: ["[[Lost Blade]]"]\n---\nA scout.\n',
        "Hooks/Go.md": '---\nentity_type: hook\ncampaign: Ash Run\ndepends_on: ["[[Never Was]]"]\n---\nGo.\n',
        "Items/Lamp.md": '---\nentity_type: item\ncampaign: Ash Run\nlocation: "[[Nowhere Hall]]"\n---\nA lamp.\n',
        "Locations/Yard.md": '---\nentity_type: location\ncampaign: Ash Run\nowner: "[[Vex]]"\nloot:\n  - { item: "[[Lamp]]", owner: "[[Old Guild]]" }\n  - { item: "[[Lamp]]", quantity: 0 }\n---\nA yard.\n',
    }
    for path, text in notes.items():
        (tmp_path / path).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / path).write_text(text, encoding="utf-8")
    reports = []
    for dry_run in (True, False):
        user = create_user(server)
        api = Api(server, {"Authorization": f"Bearer {user.jwt}"})
        api.fantasy = setting_of(api, "fixture-fantasy")  # type: ignore[attr-defined]
        api.grimdark = setting_of(api, "fixture-grimdark")  # type: ignore[attr-defined]
        reports.append(Importer(api, setting_slug=api.fantasy, dry_run=dry_run).run(read_vault(tmp_path)))
    dry, real = reports
    assert real.unresolved == {
        "Characters/Vex.md": ["No Such Order", "Lost Blade"],
        "Hooks/Go.md": ["Never Was"],
        "Items/Lamp.md": ["Nowhere Hall"],
        "Locations/Yard.md": ["Old Guild"],
    }, real.unresolved
    assert dry.unresolved == real.unresolved and dry.unread == real.unread, (dry.unresolved, dry.unread, real.unread)


def test_a_named_items_base_item_is_its_plain_one(server: TestClient, tmp_path: Path) -> None:
    """Zephyrex VTT, 2026-12-07: `base_item: "[[Morningstar]]"` on Grull's Morningstar names the plain
    item it is, so combat finds its pack weapon; a base that is no item is reported unresolved."""
    notes = {
        "Items/Morningstar.md": "---\nentity_type: item\ncampaign: Ash Run\n---\nSpiked.\n",
        "Items/Grull's Morningstar.md": '---\nentity_type: item\ncampaign: Ash Run\nbase_item: "[[Morningstar]]"\n---\nGrull\'s.\n',
        "Items/Odd Spoon.md": '---\nentity_type: item\ncampaign: Ash Run\nbase_item: "[[Ladle]]"\n---\nA spoon.\n',
        # The SRD's plain weapons are the setting's canon, no note of the vault's.
        "Items/Vey's Knife.md": '---\nentity_type: item\ncampaign: Ash Run\nbase_item: "[[Dagger]]"\n---\nA knife.\n',
    }
    for path, text in notes.items():
        (tmp_path / path).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / path).write_text(text, encoding="utf-8")
    user = create_user(server)
    api = Api(server, {"Authorization": f"Bearer {user.jwt}"})
    api.fantasy = setting_of(api, "fixture-fantasy")  # type: ignore[attr-defined]
    api.grimdark = setting_of(api, "fixture-grimdark")  # type: ignore[attr-defined]
    [setting] = [row for row in api.list("setting") if row["slug"] == api.fantasy]
    dagger = api.create("item", name="Dagger", kind="weapon", setting_id=setting["id"])
    report = Importer(api, setting_slug=api.fantasy).run(read_vault(tmp_path))
    assert report.refused == [] and not any("base_item" in field for fields in report.unread.values() for field in fields), (report.refused, report.unread)
    [campaign] = [row for row in api.list("campaign") if row["name"] == "Ash Run"]
    items = {row["name"]: row for row in api.list("item", campaign_id=campaign["id"])}
    assert items["Grull's Morningstar"]["base_item_id"] == items["Morningstar"]["id"]
    assert items["Vey's Knife"]["base_item_id"] == dagger["id"]
    assert items["Odd Spoon"].get("base_item_id") is None and items["Morningstar"].get("base_item_id") is None
    assert report.unresolved == {"Items/Odd Spoon.md": ["Ladle"]}, report.unresolved


def test_a_one_shot_creatures_stat_block_is_a_private_list_of_srd_names(server: TestClient, tmp_path: Path) -> None:
    """Vault Author, 2026-11-30: `stat_block:` names a one-shot creature's SRD 5.2.1 stat block(s)
    for the VTT's sheet; one name or a list, kept as a JSON list."""
    notes = {
        "Characters/Armor.md": "---\nentity_type: person\ncampaign: Ash Run\nstat_block: Animated Armor\n---\nIt clanks.\n",
        "Characters/Pack.md": "---\nentity_type: person\ncampaign: Ash Run\nstat_block: [Goblin Warrior, Wolf]\n---\nThey howl.\n",
        "Characters/Odd.md": "---\nentity_type: person\ncampaign: Ash Run\nstat_block: {hp: 3}\n---\nOdd.\n",
    }
    for path, text in notes.items():
        (tmp_path / path).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / path).write_text(text, encoding="utf-8")
    user = create_user(server)
    api = Api(server, {"Authorization": f"Bearer {user.jwt}"})
    api.fantasy = setting_of(api, "fixture-fantasy")  # type: ignore[attr-defined]
    api.grimdark = setting_of(api, "fixture-grimdark")  # type: ignore[attr-defined]
    report = Importer(api, setting_slug=api.fantasy).run(read_vault(tmp_path))
    assert report.unread == {"Characters/Odd.md": ["stat_block (not a name or list of names)"]}, report.unread
    people = {one["name"]: one for one in api.list("person")}
    for name, expected in (("Armor", ["Animated Armor"]), ("Pack", ["Goblin Warrior", "Wolf"])):
        props = {row["key"]: row for row in api.properties("person", people[name]["id"])}
        assert json.loads(props["Stat block"]["value"]) == expected and props["Stat block"]["is_private"] is True
    assert "Stat block" not in {row["key"] for row in api.properties("person", people["Odd"]["id"])}


def test_a_setting_wide_notes_links_to_a_campaigns_places_are_that_campaigns_overlay(server: TestClient, tmp_path: Path) -> None:
    """Operator, 2026-11-30: "Build the overlay". Faerûn is setting-wide; Iriaebor and Elturel are
    the Split Antler's only. Canon keeps its entry; the campaign's overlay holds the entry as it reads
    there and the names it resolves (pins' targets too); a name no campaign has stays unresolved."""
    notes = {
        "Locations/Faerun.md": '---\nentity_type: location\nkind: region\nname: Faerun\nsetting_wide: true\nmaps:\n  - kind: exterior\n    pins:\n      - { x: 0.5, y: 0.7, kind: transit, target: "[[Elturel]]" }\n      - { x: 0.1, y: 0.9, kind: transit, target: "[[Nowhere Keep]]" }\n---\nRoads run from [[Waterdeep]] to [[Iriaebor]].\n',
        "Locations/Waterdeep.md": "---\nentity_type: location\nkind: city\nsetting_wide: true\n---\nA city.\n",
        "Campaign/Iriaebor.md": "---\nentity_type: location\nkind: city\ncampaign: Antler Run\n---\nA town.\n",
        "Campaign/Elturel.md": "---\nentity_type: location\nkind: city\ncampaign: Antler Run\n---\nA city.\n",
    }
    for path, text in notes.items():
        (tmp_path / path).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / path).write_text(text, encoding="utf-8")
    user = create_user(server)
    api = Api(server, {"Authorization": f"Bearer {user.jwt}"})
    api.fantasy = setting_of(api, "fixture-fantasy")  # type: ignore[attr-defined]
    api.grimdark = setting_of(api, "fixture-grimdark")  # type: ignore[attr-defined]
    dry = Importer(api, setting_slug=api.fantasy, dry_run=True).run(read_vault(tmp_path))
    first = Importer(api, setting_slug=api.fantasy).run(read_vault(tmp_path))
    assert first.refused == [], first.refused
    assert first.unresolved == {"Locations/Faerun.md": ["Nowhere Keep"]}, first.unresolved
    assert dry.unresolved == first.unresolved, dry.unresolved
    assert "overlay Antler Run on location Faerun" in first.created and "overlay Antler Run on location Faerun" in dry.created
    [campaign] = [row for row in api.list("campaign") if row["name"] == "Antler Run" and api.mine(row)]
    places = {row["name"]: row for row in api.list("location") if api.mine(row)}
    faerun, town, city, port = places["Faerun"], places["Iriaebor"], places["Elturel"], places["Waterdeep"]
    # Canon's entry names only canon: Iriaebor is plain text there.
    canon_mentions = [child.get("target_entity_id") for block in json.loads(faerun["entry"]) for child in block["children"] if child.get("type") == "mention"]
    assert canon_mentions == [port["id"]]
    [overlay] = api.list("campaign_overlay", campaign_id=campaign["id"], target_entity_id=faerun["id"])
    assert json.loads(overlay["links"]) == [
        {"name": "Iriaebor", "target_entity_type": "location", "target_entity_id": town["id"]},
        {"name": "Elturel", "target_entity_type": "location", "target_entity_id": city["id"]},
    ]
    mentions = [child.get("target_entity_id") for block in json.loads(overlay["entry"]) for child in block["children"] if child.get("type") == "mention"]
    assert mentions == [port["id"], town["id"]]
    # Again: nothing changes, no second overlay.
    second = Importer(api, setting_slug=api.fantasy).run(read_vault(tmp_path))
    assert second.unresolved == first.unresolved and "location Faerun" in second.unchanged, (second.unresolved, second.updated)
    assert len(api.list("campaign_overlay", campaign_id=campaign["id"], target_entity_id=faerun["id"])) == 1


def test_a_plural_create_over_the_batch_limit_goes_in_chunks(api: Api, monkeypatch: pytest.MonkeyPatch) -> None:
    """The framework takes at most 100 records a plural create; a vault's 430 people go in chunks."""
    from vault_import import api as api_module

    monkeypatch.setattr(api_module, "BATCH", 3)
    campaign = api.create("campaign", name="Chunked")
    made = api.create_many("person", [{"name": f"Crew {number}", "kind": "npc", "campaign_id": campaign["id"]} for number in range(7)])
    assert [row["name"] for row in made] == [f"Crew {number}" for number in range(7)]


def test_a_setting_pregen_note_is_a_listed_pregen_with_its_sheet(server: TestClient, tmp_path: Path) -> None:
    """Vault Author's setting-wide pregens (dh-campaign Setting/Pregens): vocabulary tags read as
    names, the role capitalised, type tags left out; the base64 build a private character sheet."""
    import base64

    build = {"homeworld": "voidborn", "role": "warrior", "characteristics": {"WS": 40, "BS": 35}, "wounds": 12}
    note = tmp_path / "Setting" / "Pregens" / "Dark Heresy 2e" / "Gerta Skaal.md"
    note.parent.mkdir(parents=True)
    note.write_text(
        "---\nentity_type: character\nkind: pc\nname: Gerta Skaal\nsetting_wide: true\nsystem: dark-heresy-2e\n"
        "role: Warrior (Feral World · Imperial Guard)\nprovenance: adapted\nsource: Dark Heresy 2e Core Rulebook pp.28–90\n"
        "tags: [character, pc, pregen, warrior, dark-heresy-2e]\n"
        f"initial_build: {base64.b64encode(json.dumps(build).encode()).decode()}\n"
        "canonical_sheet: {source: initial_build, advancements: [], items: []}\n---\n**A feral world warrior.**\n\nShe hunts.\n",
        encoding="utf-8",
    )
    user = create_user(server)
    api = Api(server, {"Authorization": f"Bearer {user.jwt}"})
    api.fantasy = setting_of(api, "fixture-fantasy")  # type: ignore[attr-defined]
    api.grimdark = setting_of(api, "fixture-grimdark")  # type: ignore[attr-defined]
    report = Importer(api, setting_slug=api.grimdark).run(read_vault(tmp_path))
    assert report.refused == [] and report.skipped == [], (report.refused, report.skipped)
    assert not any(key.startswith(("initial_build", "canonical_sheet")) for keys in report.unread.values() for key in keys), report.unread
    [setting] = [one for one in api.list("setting") if one.get("slug") == api.grimdark]
    pregens = server.get(f"/v1/setting/{setting['id']}/pregen", headers={"Authorization": f"Bearer {user.jwt}"}).json()["pregens"]
    [gerta] = [one for one in pregens if one["name"] == "Gerta Skaal"]
    assert gerta["tags"] == ["Pregen", "Dark Heresy 2nd Edition", "Warrior"]
    sheets = {row["key"]: row for row in api.properties("person", gerta["id"])}
    assert json.loads(sheets["Character sheet"]["value"]) == build and sheets["Character sheet"]["is_private"] is True
    assert json.loads(sheets["Canonical sheet"]["value"])["source"] == "initial_build"
    # A career whose name the slug can't give back: the note's role names it.
    rt = tmp_path / "Setting" / "Pregens" / "Rogue Trader" / "Ione Sabre.md"
    rt.parent.mkdir(parents=True)
    rt.write_text(
        "---\nentity_type: character\nkind: pc\nname: Ione Sabre\nsetting_wide: true\nrole: Astropath Transcendent (Hive World)\n"
        f"tags: [character, pc, pregen, astropath-transcendent, rogue-trader]\ninitial_build: {base64.b64encode(json.dumps({'career': 'astropath'}).encode()).decode()}\n---\nShe listens.\n",
        encoding="utf-8",
    )
    Importer(api, setting_slug=api.grimdark).run(read_vault(tmp_path))
    pregens = server.get(f"/v1/setting/{setting['id']}/pregen", headers={"Authorization": f"Bearer {user.jwt}"}).json()["pregens"]
    assert [one["tags"] for one in pregens if one["name"] == "Ione Sabre"] == [["Pregen", "Astropath Transcendent", "Rogue Trader"]]
    dw = tmp_path / "Setting" / "Pregens" / "Deathwatch" / "Brother Castellan Varro.md"
    dw.parent.mkdir(parents=True)
    dw.write_text(
        "---\nentity_type: character\nkind: pc\nname: Brother Castellan Varro\nsetting_wide: true\nrole: Deathwatch Tactical Marine (Ultramarines)\n"
        "tags: [character, pc, pregen, tactical-marine, deathwatch]\n---\nHe holds the line.\n",
        encoding="utf-8",
    )
    Importer(api, setting_slug=api.grimdark).run(read_vault(tmp_path))
    pregens = server.get(f"/v1/setting/{setting['id']}/pregen", headers={"Authorization": f"Bearer {user.jwt}"}).json()["pregens"]
    assert [one["tags"] for one in pregens if one["name"] == "Brother Castellan Varro"] == [["Pregen", "Deathwatch", "Tactical Marine"]]


def test_a_scenario_left_unplayable_is_reported_loudly(api: Api, tmp_path: Path) -> None:
    """Sullenmire's shape: an opening that only points elsewhere, nothing to write one from, and no
    places. The import says so (and the command exits 1), instead of leaving a broken scenario."""
    (tmp_path / "Lore").mkdir()
    (tmp_path / "Characters").mkdir()
    (tmp_path / "Lore" / "Pointer Framing.md").write_text(
        "---\nentity_type: journal\nkind: campaign_framing\nname: Pointer Framing\ncampaign: Pointer Hold\n---\n"
        "## Opening Situation\n\nSee [[Pointer Briefing]]; the event graph is [[Pointer Quest]].\n",
        encoding="utf-8",
    )
    (tmp_path / "Characters" / "Kindless.md").write_text("---\nentity_type: character\nname: Kindless\ncampaign: Pointer Hold\n---\nA guard.\n", encoding="utf-8")
    report = Importer(api).run(read_vault(tmp_path))
    problems = report.unplayable["Pointer Hold"]
    # The person got a kind at import (an NPC); the opening and the places couldn't be mended.
    assert not any("no kind" in problem for problem in problems)
    assert any("only points elsewhere" in problem for problem in problems) and "no places" in problems
    assert "UNPLAYABLE Pointer Hold" in report.text(False)
    [held] = [row for row in api.list("person") if row["name"] == "Kindless"]
    assert held["kind"] == "npc"


def test_era_marks_canon_and_a_framing_marks_its_campaign(api: Api, tmp_path: Path) -> None:
    """Zephyrex RPG Settings' vaults: `era:` on a canon note (one or a list) and on a scenario's
    framing note become era taxa, so era scoping keeps other eras' canon out."""
    (tmp_path / "Lore").mkdir()
    (tmp_path / "Locations").mkdir()
    (tmp_path / "Locations" / "Gaslit Street.md").write_text(
        "---\nentity_type: location\nname: Gaslit Street\nkind: district\nsetting_wide: true\nera: Victorian\n---\nFog.\n", encoding="utf-8"
    )
    (tmp_path / "Locations" / "Long Bunker.md").write_text(
        "---\nentity_type: location\nname: Long Bunker\nkind: facility\nsetting_wide: true\nera: [World War II, Cold War]\n---\nConcrete.\n", encoding="utf-8"
    )
    (tmp_path / "Lore" / "Fog Hunt: Campaign Framing.md").write_text(
        "---\nentity_type: journal\nkind: campaign_framing\nname: \"Fog Hunt: Campaign Framing\"\ncampaign: Fog Hunt\nera: Victorian\n---\n"
        "## Opening Situation\n\nFog rolls off the river as a constable's whistle shrills on the Gaslit Street.\n",
        encoding="utf-8",
    )
    report = Importer(api, setting_slug=api.fantasy).run(read_vault(tmp_path))  # type: ignore[attr-defined]
    assert report.refused == [], report.refused
    eras = {str(row["id"]): str(row["name"]) for row in api.list("taxon", kind="era")}
    def eras_on(kind: str, record_id: str) -> set[str]:
        return {eras[str(row["taxon_id"])] for row in api.list("entity_taxon", target_entity_type=kind, target_entity_id=record_id) if str(row["taxon_id"]) in eras}
    [street] = [row for row in api.list("location") if row["name"] == "Gaslit Street"]
    [bunker] = [row for row in api.list("location") if row["name"] == "Long Bunker"]
    [hunt] = [row for row in api.list("campaign") if row["name"] == "Fog Hunt"]
    assert eras_on("location", street["id"]) == {"Victorian"} and eras_on("location", bunker["id"]) == {"World War II", "Cold War"}
    assert eras_on("campaign", hunt["id"]) == {"Victorian"}


def test_a_re_run_never_marks_a_playthrough_named_like_its_scenario(api: Api, tmp_path: Path) -> None:
    """Zephyrex RPG, 2026-11-24: a re-run matched campaigns by name and marked the operator's
    playthrough (named after its scenario) a scenario. A vault's campaigns are never playthroughs."""
    (tmp_path / "Characters").mkdir()
    (tmp_path / "Characters" / "Wick.md").write_text("---\nentity_type: person\nkind: npc\nname: Wick\ncampaign: Named Twice\n---\nA shepherd.\n", encoding="utf-8")
    first = Importer(api, setting_slug=api.fantasy).run(read_vault(tmp_path))  # type: ignore[attr-defined]
    assert first.refused == [], first.refused
    [scenario] = [row for row in api.list("campaign") if row["name"] == "Named Twice"]
    playthrough = api.create("campaign", name="Named Twice", scenario_id=scenario["id"])
    again = Importer(api, setting_slug=api.fantasy).run(read_vault(tmp_path))  # type: ignore[attr-defined]
    assert again.refused == [], again.refused
    held = {row["id"]: row for row in api.list("campaign") if row["name"] == "Named Twice"}
    assert held[scenario["id"]]["is_scenario"] is True
    assert not held[playthrough["id"]]["is_scenario"]


def test_a_re_run_writes_the_scenarios_own_record_beside_a_playthrough_that_has_the_change(api: Api, tmp_path: Path) -> None:
    """Zephyrex RPG, 2026-11-24: earlier runs wrote a pregen's new Description line onto the
    playthrough's copy (matched by name); a later run said the scenario's own PC was unchanged.
    Unchanged means the scenario's own record matches the note: it is written, and --force writes
    every matched record."""
    note = tmp_path / "Characters" / "Bryn.md"
    note.parent.mkdir()
    head = "---\nentity_type: person\nkind: pc\nname: Bryn\ncampaign: Copied Party\n---\n## Description\n\n"
    note.write_text(head + "A drover.\n", encoding="utf-8")
    assert Importer(api, setting_slug=api.fantasy).run(read_vault(tmp_path)).refused == []  # type: ignore[attr-defined]
    [scenario] = [row for row in api.list("campaign") if row["name"] == "Copied Party"]
    mine = _one(api, "person", scenario["id"], "Bryn")
    # The playthrough's copy already has the new line (as the misdirected runs left it).
    playthrough = api.create("campaign", name="Copied Party", scenario_id=scenario["id"])
    api.create("person", name="Bryn", kind="pc", campaign_id=playthrough["id"])
    note.write_text(head + "Level 1 Human Fighter. A drover.\n", encoding="utf-8")
    again = Importer(api, setting_slug=api.fantasy).run(read_vault(tmp_path))  # type: ignore[attr-defined]
    assert "person Bryn" in again.updated, again.text(False)
    held, _etag = api.get("person", mine["id"])
    assert "Level 1 Human Fighter" in str(held["entry"])
    # Nothing left to change: unchanged, unless forced.
    assert "person Bryn" in Importer(api, setting_slug=api.fantasy).run(read_vault(tmp_path)).unchanged  # type: ignore[attr-defined]
    forced = Importer(api, setting_slug=api.fantasy, force=True).run(read_vault(tmp_path))  # type: ignore[attr-defined]
    assert forced.refused == [], forced.refused
    assert "person Bryn" in forced.updated


def test_a_note_that_drops_known_party_clears_it_on_the_record(api: Api, tmp_path: Path) -> None:
    """Zephyrex RPG scen200, 2026-12-14: Ysolde's note lost its known: party, yet a re-import left
    her record known to the party, so the narrator named her before she gave her name. The vault
    is the source: the field's absence clears it, and a second run then changes nothing."""
    note = tmp_path / "Characters" / "Ysolde.md"
    note.parent.mkdir()
    head = "---\nentity_type: person\nkind: npc\nname: Ysolde\ncampaign: Grey Hood\n"
    note.write_text(head + "known: party\n---\nA woman in a grey hood.\n", encoding="utf-8")
    assert Importer(api, setting_slug=api.fantasy).run(read_vault(tmp_path)).refused == []  # type: ignore[attr-defined]
    [scenario] = [row for row in api.list("campaign") if row["name"] == "Grey Hood"]
    assert _one(api, "person", scenario["id"], "Ysolde")["known_to_party"] is True
    note.write_text(head + "---\nA woman in a grey hood.\n", encoding="utf-8")
    again = Importer(api, setting_slug=api.fantasy).run(read_vault(tmp_path))  # type: ignore[attr-defined]
    assert "person Ysolde" in again.updated, again.text(False)
    assert not _one(api, "person", scenario["id"], "Ysolde").get("known_to_party")
    assert "person Ysolde" in Importer(api, setting_slug=api.fantasy).run(read_vault(tmp_path)).unchanged  # type: ignore[attr-defined]


def test_a_notes_weapons_carried_only_is_the_records(api: Api, tmp_path: Path) -> None:
    """Zephyrex RPG, 2026-12-22, for The Tavern Start's fists-only brawl: weapons_carried_only: true
    on a person's note sets it on the record. A value that is neither true nor false is reported and
    changes nothing; without the key it is cleared, and a second run then changes nothing."""
    note = tmp_path / "Characters" / "Brannoc.md"
    note.parent.mkdir()
    head = "---\nentity_type: person\nkind: npc\nname: Brannoc\ncampaign: Fists Only\n"

    def imported(key: str) -> Any:
        note.write_text(head + key + "---\nA dockhand.\n", encoding="utf-8")
        report = Importer(api, setting_slug=api.fantasy).run(read_vault(tmp_path))  # type: ignore[attr-defined]
        assert report.refused == [], report.refused
        return report

    def held() -> Any:
        [scenario] = [row for row in api.list("campaign") if row["name"] == "Fists Only"]
        return _one(api, "person", scenario["id"], "Brannoc").get("weapons_carried_only")

    assert not any("weapons_carried_only" in one for ones in imported("weapons_carried_only: true\n").unread.values() for one in ones)
    assert held() is True
    odd = imported("weapons_carried_only: fists\n")
    assert any("weapons_carried_only: fists" in one for ones in odd.unread.values() for one in ones), odd.unread
    assert held() is True
    assert "person Brannoc" in imported("").updated
    assert not held()
    assert "person Brannoc" in imported("").unchanged


def test_a_framing_notes_starting_level_is_set_where_the_back_end_keeps_it() -> None:
    """Zephyrex RPG, 2026-11-25: a fresh import should be playable as imported. A framing note's
    starting_level: sets the campaign's (VTT's field) where the campaign carries it; a campaign
    without the field reports it skipped; a value that isn't a whole number from 1 is unread."""

    class Back:
        def __init__(self) -> None:
            self.updates: list[tuple[str, str, dict[str, Any]]] = []

        def extensions(self) -> set[str]:
            return set()

        def update(self, resource: str, record_id: str, **fields: Any) -> dict[str, Any]:
            self.updates.append((resource, record_id, fields))
            return {"id": record_id, **fields}

    back = Back()
    importer = Importer(back)  # type: ignore[arg-type]
    importer._campaign_rows = {
        "Kept": {"id": "c1", "starting_level": None, "starting_level_max": None},
        "Same": {"id": "c3", "starting_level": 4, "starting_level_max": 4},
        "Bare": {"id": "c2"},
    }
    importer._framing = {
        "Kept": {"starting_level": 1, "starting_level_max": 4, "path": "kept.md"},
        "Same": {"starting_level": 4, "starting_level_max": 4, "path": "same.md"},
        "Bare": {"starting_level_max": 4, "path": "bare.md"},
    }
    importer._settle_framing()
    assert back.updates == [("campaign", "c1", {"starting_level": 1, "starting_level_max": 4})]
    assert importer.report.skipped == [("bare.md", "its starting_level_max: this back end keeps no starting level cap")]


def test_a_framing_notes_levels_are_read_and_checked(tmp_path: Path) -> None:
    """The operator, 2026-11-25: one-shots' starting level "selectable 1-4, not constant 4". A
    framing note's starting_level_max is read beside starting_level; a level above its cap, or
    a value that isn't a whole number from 1, is unread and nothing of it is set; a refused change
    is that note's, not the run's."""
    from vault_import.api import ApiError

    vault = tmp_path / "vault"
    (vault / "Lore").mkdir(parents=True)
    note = "---\nentity_type: journal\nkind: campaign_framing\nname: {name} Framing\ncampaign: {name}\n{extra}\n---\nText.\n"
    (vault / "Lore" / "Capped.md").write_text(note.format(name="Capped", extra="starting_level_max: 4"), encoding="utf-8")
    (vault / "Lore" / "Upside.md").write_text(note.format(name="Upside", extra="starting_level: 5\nstarting_level_max: 4"), encoding="utf-8")
    (vault / "Lore" / "Words.md").write_text(note.format(name="Words", extra="starting_level_max: four"), encoding="utf-8")

    class Back:
        def __init__(self) -> None:
            self.updates: list[dict[str, Any]] = []

        def extensions(self) -> set[str]:
            return set()

        def update(self, resource: str, record_id: str, **fields: Any) -> dict[str, Any]:
            if fields.get("starting_level_max") == 99:
                raise ApiError(422, "PUT", f"/v1/campaign/{record_id}", "starting_level_max is 1 to 30")
            self.updates.append(fields)
            return {"id": record_id, **fields}

    importer = Importer(Back())  # type: ignore[arg-type]
    for one in read_vault(vault):
        importer._gather_provenance([one])
    assert {name: {k: v for k, v in framing.items() if k != "path"} for name, framing in importer._framing.items()} == {"Capped": {"starting_level_max": 4}, "Upside": {}, "Words": {}}
    assert importer.report.unread == {
        "Lore/Upside.md": ["starting_level: 5 above starting_level_max: 4 (neither set)"],
        "Lore/Words.md": ["starting_level_max: four (a whole number from 1)"],
    }
    importer._campaign_rows = {"Capped": {"id": "c1", "starting_level_max": None}}
    importer._framing = {"Capped": {"starting_level_max": 99, "path": "Lore/Capped.md"}}
    importer._settle_framing()
    assert importer.report.refused == [("Lore/Capped.md", "PUT /v1/campaign/c1: 422 starting_level_max is 1 to 30")]


def test_a_places_maps_become_its_scenes_a_floor_each(tmp_path: Path) -> None:
    """Zephyrex VTT, 2026-11-25 (the operator: "MAPS ARE STILL FUCKING BROKEN"): a place note's
    map: (one file or a list, ground floor first; paths against the note's folder) is made into its
    scenes through VTT's map_location, a floor each; a Universal VTT file beside a note with its name
    counts too; a picture beside it with its name stays its picture. Each floor reports a line."""
    from vault_import.api import ApiError
    from vault_import.importer import Placed
    from vault_import.notes import Note

    folder = tmp_path / "Locations"
    folder.mkdir()
    (folder / "the-square.0.dd2vtt").write_text(json.dumps({"format": 0.3, "line_of_sight": []}), encoding="utf-8")
    (folder / "the-square.0.png").write_bytes(b"art")
    (folder / "the-square.1.dd2vtt").write_text("{}", encoding="utf-8")
    (folder / "Crop.jpg").write_bytes(b"crop")
    (folder / "Lone.uvtt").write_text("{}", encoding="utf-8")
    (folder / "Pictured.png").write_bytes(b"illustration")
    # Zephyrex RPG, 2026-11-26: a dd2vtt with an empty image takes its entry's picture: as the art;
    # one with an embedded image keeps its own; a missing picture is reported.
    (folder / "inn.0.dd2vtt").write_text(json.dumps({"format": 0.3, "image": "", "line_of_sight": [[{"x": 0, "y": 0}, {"x": 1, "y": 0}]]}), encoding="utf-8")
    (folder / "The Inn.map.png").write_bytes(b"inn art")
    # An embedded image is uploaded too, the file sent with "image": "" (VTT: a large one's base64
    # goes over the request-body limit); one that isn't a picture is sent as is.
    own_png = b"\x89PNG\r\n\x1a\nown"
    import base64 as b64

    (folder / "own.0.dd2vtt").write_text(json.dumps({"format": 0.3, "image": b64.b64encode(own_png).decode()}), encoding="utf-8")
    (folder / "odd.0.dd2vtt").write_text(json.dumps({"format": 0.3, "image": "aGVsbG8="}), encoding="utf-8")

    def place(name: str, meta: dict[str, Any], record_id: str, campaign: Any = "c1") -> Placed:
        note = Note(f"Locations/{name}.md", {"entity_type": "location", **meta}, "", source=folder / f"{name}.md")
        return Placed(note, "location", {"campaign_id": campaign, "setting_id": None}, {"id": record_id, "campaign_id": campaign})

    class Back:
        def __init__(self) -> None:
            self.asks: list[dict[str, Any]] = []

        def extensions(self) -> set[str]:
            return {"rpg_scene"}

        def upload(self, name: str, content_type: str, content: bytes) -> dict[str, Any]:
            return {"id": f"asset:{name}:{content_type}:{content.decode('latin-1')}"}

        def post(self, path: str, body: dict[str, Any]) -> dict[str, Any]:
            ask = body["map_location"]
            if ask["location_id"] == "bad":
                raise ApiError(403, "POST", path, "not the campaign's GM")
            self.asks.append(ask)
            return {"created": ask["floor"] == 0, "name": ask.get("name", "x"), "walls": 2}

    back = Back()
    importer = Importer(back)  # type: ignore[arg-type]
    importer._maps(
        [
            place("The Square", {"map": ["the-square.0.dd2vtt", {"file": "the-square.1.dd2vtt", "name": "The Square (cellar)"}]}, "p1"),
            place("Crop", {"map": "Crop.jpg", "map_grid": 100}, "p2"),
            place("Lone", {}, "p3"),
            place("Pictured", {}, "p4"),
            place("Canon", {"map": "Crop.jpg"}, "p5", campaign=None),
            place("Missing", {"map": "nope.dd2vtt"}, "p6"),
            place("Refused", {"map": "Crop.jpg"}, "bad"),
            place("Inn", {"map": [{"file": "inn.0.dd2vtt", "picture": "The Inn.map.png"}]}, "p7"),
            place("Own", {"map": [{"file": "own.0.dd2vtt", "picture": "The Inn.map.png"}]}, "p8"),
            place("Lost", {"map": [{"file": "inn.0.dd2vtt", "picture": "gone.png"}]}, "p9"),
            place("Odd", {"map": "odd.0.dd2vtt"}, "p10"),
        ]
    )
    assert back.asks == [
        {"location_id": "p1", "floor": 0, "uvtt": {"format": 0.3, "line_of_sight": []}, "asset_id": "asset:the-square.0.png:image/png:art"},
        {"location_id": "p1", "floor": 1, "name": "The Square (cellar)", "uvtt": {}},
        {"location_id": "p2", "floor": 0, "grid_size": 100, "asset_id": "asset:Crop.jpg:image/jpeg:crop"},
        {"location_id": "p3", "floor": 0, "uvtt": {}},
        {"location_id": "p7", "floor": 0, "uvtt": {"format": 0.3, "image": "", "line_of_sight": [[{"x": 0, "y": 0}, {"x": 1, "y": 0}]]}, "asset_id": "asset:The Inn.map.png:image/png:inn art"},
        {"location_id": "p8", "floor": 0, "uvtt": {"format": 0.3, "image": ""}, "asset_id": f"asset:own.0.png:image/png:{own_png.decode('latin-1')}"},
        {"location_id": "p9", "floor": 0, "uvtt": {"format": 0.3, "image": "", "line_of_sight": [[{"x": 0, "y": 0}, {"x": 1, "y": 0}]]}},
        {"location_id": "p10", "floor": 0, "uvtt": {"format": 0.3, "image": "aGVsbG8="}},
    ]
    assert importer.report.maps == [
        ("Locations/The Square.md", "floor 0 the-square.0.dd2vtt created (scene x, 2 walls)"),
        ("Locations/The Square.md", "floor 1 the-square.1.dd2vtt updated (scene The Square (cellar), 2 walls)"),
        ("Locations/Crop.md", "floor 0 Crop.jpg created (scene x, 2 walls)"),
        ("Locations/Lone.md", "floor 0 Lone.uvtt created (scene x, 2 walls)"),
        ("Locations/Canon.md", "skipped (a setting's place, with no campaign to keep its scene)"),
        ("Locations/Missing.md", "floor 0 nope.dd2vtt skipped (no such file)"),
        ("Locations/Refused.md", "floor 0 Crop.jpg refused (not the campaign's GM)"),
        ("Locations/Inn.md", "floor 0 inn.0.dd2vtt created (scene x, 2 walls)"),
        ("Locations/Own.md", "floor 0 own.0.dd2vtt created (scene x, 2 walls)"),
        ("Locations/Lost.md", "floor 0 inn.0.dd2vtt created (scene x, 2 walls; picture gone.png not found, no art)"),
        ("Locations/Odd.md", "floor 0 odd.0.dd2vtt created (scene x, 2 walls; embedded image not a png, jpeg, webp or gif, sent as is)"),
    ]


def test_a_floors_maps_pins_go_to_its_scene(tmp_path: Path) -> None:
    """Zephyrex VTT, 2026-12-06 (VTT 274b8d3 keeps them as scene_notes): each floor's `maps:` chart,
    the one whose image is its `map:` entry's picture, sends its pins with the scene: x and y as
    given, kind and label, the target resolved (a link by name; "SELF#L<n>" this place on the floor
    whose chart has level n). An unresolved target leaves the pin without an entity and is reported;
    a floor without a chart sends no pins (its imported pins stay)."""
    from vault_import.importer import Placed
    from vault_import.notes import Note

    folder = tmp_path / "Locations"
    folder.mkdir()
    for floor in (0, 1, 2):
        (folder / f"mine.{floor}.dd2vtt").write_text("{}", encoding="utf-8")
    for level in ("0", "-1"):
        (folder / f"Mine.map.interior.{level}.png").write_bytes(b"art")
    meta = {
        "entity_type": "location",
        "map": [
            {"file": "mine.0.dd2vtt", "picture": "Mine.map.interior.0.png"},
            {"file": "mine.1.dd2vtt", "picture": "Mine.map.interior.-1.png"},
            {"file": "mine.2.dd2vtt"},
        ],
        "maps": [
            {
                "level": -1,
                "image": "Mine.map.interior.-1.png",
                "pins": [
                    {"x": 0.164, "y": 0.655, "kind": "journal", "target": "[[Skrit]]", "label": "The kobold warren"},
                    {"x": 0.53, "y": 0.129, "kind": "transit", "target": "SELF#L0", "via": "incline", "label": "Up"},
                    {"x": 0.6, "y": 0.8, "kind": "transit", "target": "SELF#L-2", "label": "Down", "hidden": True},
                ],
            },
            {
                "level": 0,
                "image": "Mine.map.interior.0.png",
                "pins": [
                    {"x": 0.5, "y": 0.97, "kind": "transit", "target": "[[Tinmouth]]", "label": "Out"},
                    {"x": 0.877, "y": 0.251, "kind": "transit", "target": "SELF#L-1", "via": "winze", "label": "Down the winze"},
                    {"x": 0.48, "y": 0.895, "kind": "item", "target": "[[Nowhere Ore]]", "label": "A cart"},
                    {"x": "left", "y": 0.1, "kind": "item", "target": "[[Tinmouth]]"},
                ],
            },
        ],
    }
    note = Note("Locations/Mine.md", meta, "", source=folder / "Mine.md")
    placed = Placed(note, "location", {"campaign_id": "c1", "setting_id": None}, {"id": "p1", "campaign_id": "c1"})

    class Back:
        def __init__(self) -> None:
            self.asks: list[dict[str, Any]] = []

        def extensions(self) -> set[str]:
            return {"rpg_scene"}

        def upload(self, name: str, content_type: str, content: bytes) -> dict[str, Any]:
            return {"id": f"asset:{name}"}

        def post(self, path: str, body: dict[str, Any]) -> dict[str, Any]:
            self.asks.append(body["map_location"])
            return {"created": True, "name": "x", "walls": 0}

    back = Back()
    importer = Importer(back)  # type: ignore[arg-type]
    names = {"Skrit": ("person", "s1"), "Tinmouth": ("location", "t1")}
    importer._resolver = lambda scope: names.get  # type: ignore[method-assign,assignment]
    importer._maps([placed])

    def pin(x: float, y: float, kind: str, label: str, entity: Any = (None, None), floor: Any = None, hidden: bool = False) -> dict[str, Any]:
        return {"x": x, "y": y, "kind": kind, "label": label, "entity_type": entity[0], "entity_id": entity[1], "floor": floor, "is_hidden": hidden}

    assert [ask.get("pins") for ask in back.asks] == [
        [pin(0.5, 0.97, "transit", "Out", ("location", "t1")), pin(0.877, 0.251, "transit", "Down the winze", ("location", "p1"), 1), pin(0.48, 0.895, "item", "A cart")],
        [
            pin(0.164, 0.655, "journal", "The kobold warren", ("person", "s1")),
            pin(0.53, 0.129, "transit", "Up", ("location", "p1"), 0),
            # `hidden: true` is GM-only (Zephyrex VTT, 2026-12-07).
            pin(0.6, 0.8, "transit", "Down", hidden=True),
        ],
        None,
    ]
    assert "pins" not in back.asks[2]
    assert importer.report.unresolved == {"Locations/Mine.md": ["Nowhere Ore", "SELF#L-2 (no floor at level -2)"]}
    assert importer.report.unread == {"Locations/Mine.md": ["maps pin {'x': 'left', 'y': 0.1, 'kind': 'item', 'target': '[[Tinmouth]]'} (x and y numbers from 0 to 1)"]}
    assert [line for _path, line in importer.report.maps] == [
        "floor 0 mine.0.dd2vtt created (scene x, 0 walls, 3 pins)",
        "floor 1 mine.1.dd2vtt created (scene x, 0 walls, 3 pins)",
        "floor 2 mine.2.dd2vtt created (scene x, 0 walls)",
    ]


def test_a_plain_picture_floors_chart_is_its_files(tmp_path: Path) -> None:
    """Zephyrex RPG, imp107: a plain-picture floor has no `picture:` (the file is the picture), so
    its `maps:` chart is the one whose image is its `file`; its pins go, SELF#L<n> included."""
    from vault_import.importer import Placed
    from vault_import.notes import Note

    meta = {
        "entity_type": "location",
        "map": [
            {"file": "Hall.map.interior.0.webp", "name": "Ground"},
            {"file": "Hall.map.interior.1.webp", "name": "Upper"},
            {"file": "hall.2.dd2vtt"},
        ],
        "maps": [
            {"level": 1, "image": "Hall.map.interior.1.webp", "pins": [{"x": 0.2, "y": 0.3, "kind": "transit", "target": "SELF#L0", "label": "Down"}]},
            {"level": 0, "image": "Hall.map.interior.0.webp", "pins": [{"x": 0.5, "y": 0.9, "kind": "transit", "target": "SELF#L1", "label": "Up"}]},
        ],
    }
    note = Note("Locations/Hall.md", meta, "", source=tmp_path / "Hall.md")
    entries = [dict(entry) for entry in meta["map"]]  # type: ignore[union-attr]
    charts = Importer._floor_charts(note, entries)
    assert {floor: chart["level"] for floor, chart in charts.items()} == {0: 0, 1: 1}
    placed = Placed(note, "location", {"campaign_id": "c1", "setting_id": None}, {"id": "h1", "campaign_id": "c1"})
    pins = Importer(object())._pins(placed, charts)  # type: ignore[arg-type]
    assert {floor: [(pin["label"], pin["entity_id"], pin["floor"]) for pin in floor_pins] for floor, floor_pins in pins.items()} == {
        0: [("Up", "h1", 1)],
        1: [("Down", "h1", 0)],
    }


def test_a_self_transit_stays_in_its_own_variant(tmp_path: Path) -> None:
    """Zephyrex VTT and Zephyrex RPG, 2026-12-06 (imp106, The Split Antler): a note drawn in two
    states, each `maps:` chart tagged `variant:` (destroyed, the current one, listed first; intact),
    both with levels 0 and -1. A "SELF#L-1" pin finds level -1 among its own variant's floors (the
    vault's rule), never the other's; a chart with no variant looks in the whole note; a variant
    without that level leaves the pin unresolved."""
    from vault_import.importer import Placed
    from vault_import.notes import Note

    folder = tmp_path / "Locations"
    folder.mkdir()
    # floor: (file, variant, level)
    floors = [("inn.0", "destroyed", 0), ("inn.1", "destroyed", -1), ("inn-intact.0", "intact", 0), ("inn-intact.1", "intact", -1), ("annex.0", None, 0), ("loft.0", "loft", 0)]
    for name, _variant, _level in floors:
        (folder / f"{name}.dd2vtt").write_text("{}", encoding="utf-8")
        (folder / f"{name}.png").write_bytes(b"art")

    def chart(name: str, variant: Any, level: int) -> dict[str, Any]:
        made = {"level": level, "image": f"{name}.png", "pins": [{"x": 0.5, "y": 0.5, "kind": "transit", "target": "SELF#L-1" if level == 0 else "SELF#L0", "label": "Stairs"}]}
        return {**made, "variant": variant} if variant else made

    meta = {
        "entity_type": "location",
        "map": [{"file": f"{name}.dd2vtt", "picture": f"{name}.png"} for name, _v, _l in floors],
        # The charts in another order than the entries: they pair by image.
        "maps": [chart(*one) for one in reversed(floors)],
    }
    note = Note("Locations/Inn.md", meta, "", source=folder / "Inn.md")
    placed = Placed(note, "location", {"campaign_id": "c1", "setting_id": None}, {"id": "p1", "campaign_id": "c1"})

    class Back:
        def __init__(self) -> None:
            self.asks: list[dict[str, Any]] = []

        def extensions(self) -> set[str]:
            return {"rpg_scene"}

        def upload(self, name: str, content_type: str, content: bytes) -> dict[str, Any]:
            return {"id": f"asset:{name}"}

        def post(self, path: str, body: dict[str, Any]) -> dict[str, Any]:
            self.asks.append(body["map_location"])
            return {"created": True, "name": "x", "walls": 0}

    back = Back()
    importer = Importer(back)  # type: ignore[arg-type]
    importer._maps([placed])
    # destroyed 0 -> its cellar (1), and back (0); intact 0 -> its cellar (3), and back (2); the
    # annex has no variant: the note's first level -1 (1); the loft's variant has no -1.
    assert [ask["pins"][0]["floor"] for ask in back.asks] == [1, 0, 3, 2, 1, None]
    assert importer.report.unresolved == {"Locations/Inn.md": ["SELF#L-1 (no floor at level -1 in variant loft)"]}


def test_a_floor_with_a_base_sends_its_stamps_as_live_objects(tmp_path: Path) -> None:
    """Operator, 2026-12-03 (via Zephyrex VTT dbe4dfa): a map's stamps are live VTT objects with
    depth, not flattened into its picture. A `map:` entry with a level and a base sends the base
    (stamp-free) as the art and the level's stamps from the composer's features, in scene pixels. A stamp Cartography hides (tileHidden: a secret way down, a trap) is sent
    is_hidden, so VTT starts it hidden from the players (Zephyrex VTT 61f861c)."""
    from vault_import.importer import Placed
    from vault_import.notes import Note

    folder = tmp_path / "Locations"
    folder.mkdir()
    uvtt = {"format": 0.3, "image": "aGVsbG8=", "resolution": {"map_size": {"x": 34, "y": 20}, "pixels_per_grid": 100}}
    (folder / "lantern.0.dd2vtt").write_text(json.dumps(uvtt), encoding="utf-8")
    (folder / "lantern.1.dd2vtt").write_text(json.dumps({**uvtt, "image": ""}), encoding="utf-8")
    (folder / "lantern.0.base.png").write_bytes(b"floor")
    (folder / "lantern.1.base.png").write_bytes(b"upstairs")
    door = {"pack": "zephyr-cartography-assets", "path": "ai/stamps/interior/door_shut.webp"}
    features = {
        "key": "lantern",
        "width": 34,
        "features": [
            {"type": "stamp", "level": "ground", "id": "f-bar", "name": "Bar", "image": {"pack": "p", "path": "bar.webp"}, "x": 2, "y": 3.5, "w": 4, "h": 1, "rotation": 90, "mirror": True, "sort": 0},
            {"type": "stamp", "level": None, "id": "f-door", "name": "Door", "image": door, "x": 1, "y": 1, "w": 1, "h": 0.2, "sort": 1, "tileHidden": True, "states": {"shut": door, "open": {"pack": "zephyr-cartography-assets", "path": "ai/stamps/interior/door_open.webp"}}},
            {"type": "room", "level": "ground", "id": "f-room", "x": 0, "y": 0, "w": 10, "h": 10},
            {"type": "stamp", "level": "floor-2", "id": "f-bed", "name": "Bed", "image": {"pack": "p", "path": "bed.webp"}, "x": 5, "y": 5, "w": 2, "h": 1, "sort": 0},
            {"type": "stamp", "level": "ground", "id": "f-odd", "name": "Odd", "image": "flat.webp", "x": 1, "y": 1, "w": 1, "h": 1},
        ],
    }
    (folder / "features-lantern.json").write_text(json.dumps(features), encoding="utf-8")
    (folder / "upstairs.json").write_text(json.dumps(features), encoding="utf-8")

    def place(name: str, meta: dict[str, Any], record_id: str) -> Placed:
        note = Note(f"Locations/{name}.md", {"entity_type": "location", **meta}, "", source=folder / f"{name}.md")
        return Placed(note, "location", {"campaign_id": "c1", "setting_id": None}, {"id": record_id, "campaign_id": "c1"})

    class Back:
        def __init__(self) -> None:
            self.asks: list[dict[str, Any]] = []

        def extensions(self) -> set[str]:
            return {"rpg_scene"}

        def upload(self, name: str, content_type: str, content: bytes) -> dict[str, Any]:
            return {"id": f"asset:{name}"}

        def post(self, path: str, body: dict[str, Any]) -> dict[str, Any]:
            ask = body["map_location"]
            self.asks.append(ask)
            return {"created": True, "name": "x", "walls": 0, **({"stamps": len(ask["stamps"])} if "stamps" in ask else {})}

    back = Back()
    importer = Importer(back)  # type: ignore[arg-type]
    importer._maps(
        [
            place(
                "Lantern",
                {
                    "map": [
                        {"file": "lantern.0.dd2vtt", "level": "ground", "base": "lantern.0.base.png"},
                        {"file": "lantern.1.dd2vtt", "level": "floor-2", "base": "lantern.1.base.png", "features": "upstairs.json"},
                    ]
                },
                "p1",
            ),
            place("Levelled", {"map": [{"file": "lantern.1.dd2vtt", "level": "ground"}]}, "p2"),
            place("Baseless", {"map": [{"file": "lantern.1.dd2vtt", "level": "ground", "base": "gone.png"}]}, "p3"),
            place("Featureless", {"map": [{"file": "lantern.1.dd2vtt", "level": "ground", "base": "lantern.1.base.png", "features": "none.json"}]}, "p4"),
        ]
    )
    ground, upstairs = back.asks[0], back.asks[1]
    assert (ground["asset_id"], ground["uvtt"]["image"]) == ("asset:lantern.0.base.png", "")
    assert ground["stamps"] == [
        {"id": "f-bar", "name": "Bar", "pack": "p", "path": "bar.webp", "x": 200.0, "y": 350.0, "width": 400.0, "height": 100.0, "rotation": 90, "mirror": True, "is_hidden": False, "sort": 0, "states": {}},
        {
            "id": "f-door",
            "name": "Door",
            "pack": "zephyr-cartography-assets",
            "path": "ai/stamps/interior/door_shut.webp",
            "x": 100.0,
            "y": 100.0,
            "width": 100.0,
            "height": 20.0,
            "rotation": 0,
            "mirror": False,
            "is_hidden": True,
            "sort": 1,
            "states": {"shut": door, "open": {"pack": "zephyr-cartography-assets", "path": "ai/stamps/interior/door_open.webp"}},
        },
    ]
    assert [one["id"] for one in upstairs["stamps"]] == ["f-bed"]
    assert all("stamps" not in ask for ask in back.asks[2:])
    assert importer.report.maps == [
        ("Locations/Lantern.md", "floor 0 lantern.0.dd2vtt created (scene x, 0 walls, 2 stamps; 1 stamps unreadable, left out)"),
        ("Locations/Lantern.md", "floor 1 lantern.1.dd2vtt created (scene x, 0 walls, 1 stamps)"),
        ("Locations/Levelled.md", "floor 0 lantern.1.dd2vtt created (scene x, 0 walls; a level without a base: no stamps)"),
        ("Locations/Baseless.md", "floor 0 lantern.1.dd2vtt created (scene x, 0 walls; base gone.png not found, no stamps)"),
        ("Locations/Featureless.md", "floor 0 lantern.1.dd2vtt created (scene x, 0 walls; features none.json not found, no stamps)"),
    ]
