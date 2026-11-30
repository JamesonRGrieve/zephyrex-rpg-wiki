// SPDX-License-Identifier: AGPL-3.0-or-later
'use client';
/**
 * /w/[world]/[kind]/[id]: one place's, person's, organisation's or item's page: its entry, where it
 * sits, and what it carries (W8). DESIGN's Screens table wrote `/e/[id]`; with a table per kind
 * (OBJECT_PLAN), the kind is in the path so the page knows which to read.
 */
import Link from 'next/link';
import { notFound } from 'next/navigation';
import type { ReactElement, ReactNode } from 'react';
import { LoadProblem } from 'zephyrex/ui/load-problem';
import { PageHeader } from 'zephyrex/ui/page-header';
import { SkeletonRows } from 'zephyrex/ui/skeleton';
import { useHidden, useWrites } from 'zephyrex/hooks/useWrites';
import { type DispositionLine, DispositionList } from '../components/world/DispositionList';
import { EntityPage, type EntityPageProps } from '../components/world/EntityPage';
import { HookState } from '../components/world/HookState';
import { HookLinks, type LinkedHook, type Taker } from '../components/world/HookLinks';
import { type CarriedLine, InventoryList } from '../components/world/InventoryList';
import { PostList } from '../components/world/PostList';
import { OriginOf } from '../components/world/OriginOf';
import { PictureOf } from '../components/world/PictureOf';
import { PropertyList } from '../components/world/PropertyList';
import { VoicePanel } from '../components/world/VoicePanel';
import { InvariantsPanel } from '../components/world/InvariantsPanel';
import { ElevatePanel } from '../components/world/ElevatePanel';
import { type RelationLine, RelationList } from '../components/world/RelationList';
import { type Chip, TaxonChips } from '../components/world/TaxonChips';
import { ENTITY_KINDS, type EntityKind, isEntityKind } from '../components/world/kinds';
import { Unavailable } from '../components/world/Unavailable';
import { type Capabilities, useCapabilities } from '../features/capabilities';
import { useNamed, useRowsById, useRowsWhere } from '../features/data/byId';
import { type Property, useProperties, usePropertyActions } from '../features/data/properties';
import {
  campaignOverlays,
  carried,
  dispositions,
  entityStatuses,
  entityTaxa,
  factionHooks,
  factions,
  hookDependencies,
  hooks,
  itemInstances,
  items,
  journals,
  knownFacts,
  people,
  personHooks,
  places,
  posts,
  relationInfluences,
  relationships,
  statuses,
  taxa,
  worlds,
} from '../features/data/records';
import { useIsGm, useViewer, type Viewer, ViewerProvider } from '../features/viewer';
import { ShownAsProvider, useShownAs } from '../features/shownAs';
import { entryWithoutName, type Naming, withoutName } from '../lib/shownAs';
import { type KnownFactLine, KnownFacts } from '../components/world/KnownFacts';
import { GM_ONLY_PROPERTY } from '../contract';
import { currentAttitude } from '../lib/dispositions';
import { publicEntry } from '../lib/framing';
import { storedNames, storedVoice } from '../lib/names';
import { storedInvariants } from '../lib/routine';
import { checkedRequirement, describeRequirement, hookState, leavesOf, type Requirement } from '../lib/requirements';
import { settingOf } from '../lib/scope';
import { useWikiBase } from '../base';
import { useClient } from 'zephyrex';

/** A campaign's person marked with their copy in its scenario (the server's ELEVATED_PROPERTY). */
const ELEVATED_PROPERTY = 'Elevated to';
import { kindPath, recordPath, taxonomyPath } from '../lib/paths';

interface Shown {
  name: string;
  kind: string | null;
  entry: string | null;
  description: string | null;
  campaign_id?: string | null;
  is_template?: boolean | null;
  aliases?: string | null;
  keywords?: string | null;
}

/** Other names a record goes by, and what else wakes it in the AI's lorebook (S4c). */
function Names({ aliases, keywords: all }: { aliases: string[]; keywords: string[] }): ReactElement | null {
  // The lorebook keys are the GM's (what wakes the record in the AI's context).
  const keywords = useIsGm() ? all : [];
  if (aliases.length === 0 && keywords.length === 0) return null;
  return (
    <dl className='grid gap-1 text-sm'>
      {aliases.length > 0 && (
        <div className='flex flex-wrap gap-x-2'>
          <dt className='text-muted-foreground'>Also called</dt>
          <dd className='[overflow-wrap:anywhere]'>{aliases.join(', ')}</dd>
        </div>
      )}
      {keywords.length > 0 && (
        <div className='flex flex-wrap gap-x-2'>
          <dt className='text-muted-foreground'>Lorebook keys</dt>
          <dd className='[overflow-wrap:anywhere]'>{keywords.join(', ')}</dd>
        </div>
      )}
    </dl>
  );
}

const propertyId = (row: Property): string => row.id;

/** The record's properties (S4b): read by type, changed where they stand, removed with an undo. A
 * player sees only the public ones, read only (never a private one, nor the "GM only" mark). */
function Properties({ type, id }: { type: EntityKind; id: string }): ReactElement {
  const gm = useIsGm();
  const rows = useProperties(type, id);
  const actions = usePropertyActions(type, id);
  const writes = useWrites(() => rows.mutate());
  const { shown, hide, show } = useHidden(rows.data ?? [], propertyId);
  const saved = async (write: Promise<unknown>, fallback: string): Promise<string | null> =>
    (await writes.run(write, fallback)) ? null : fallback;
  if (!gm) {
    const open = rows.data?.filter((row) => !row.is_private && row.key !== GM_ONLY_PROPERTY);
    return <PropertyList rows={open} error={rows.error} onRetry={() => rows.mutate()} />;
  }
  return (
    <PropertyList
      rows={rows.data === undefined ? undefined : shown}
      error={rows.error}
      onRetry={() => rows.mutate()}
      canEdit
      problem={writes.problem}
      onSave={async (row, value) => saved(actions.save(row, value), 'The property could not be saved')}
      onAdd={async (key, valueType) => saved(actions.add(key, valueType, rows.data?.length ?? 0), 'The property could not be added')}
      onRemove={(row) =>
        writes.remove({
          message: `${row.key} removed`,
          write: () => actions.remove(row),
          fallback: 'The property could not be removed',
          hide: () => hide([row.id]),
          show: () => show([row.id]),
        })
      }
    />
  );
}

/** What `target` carries, each line named by its item: its instances and their items read by id,
 * never the world's catalogue (a player doesn't see an item kept to the GM). */
function Carries({ world, type, id }: { world: string; type: EntityKind; id: string }): ReactElement {
  const base = useWikiBase();
  const gm = useIsGm();
  const rows = carried.useList({ target_entity_type: type, target_entity_id: id });
  const instances = useRowsById(itemInstances, (rows.data ?? []).map((row) => row.item_instance_id));
  const itemOf = new Map([...(instances.data?.values() ?? [])].map((one) => [one.id, one.item_id]));
  const named = useNamed([...itemOf.values()]);
  const lines: CarriedLine[] | undefined = rows.data
    ?.map((row) => {
      const itemId = row.item_instance_id === null ? null : (itemOf.get(row.item_instance_id) ?? null);
      const item = itemId === null ? undefined : named.data?.get(itemId);
      return { row, itemId, item };
    })
    .filter(({ item }) => gm || item?.gm_only !== true)
    .map(({ row, itemId, item }) => ({
      id: row.id,
      name: item?.name ?? null,
      href: itemId === null ? null : recordPath(base, world, 'item', itemId),
      quantity: row.quantity ?? 1,
    }));
  return <InventoryList lines={lines} error={rows.error} onRetry={() => rows.mutate()} />;
}

/** The record's status and taxa (W6), each named, coloured and linked to the world's taxonomy. */
function Classification({ world, type, id }: { world: string; type: EntityKind; id: string }): ReactElement {
  const base = useWikiBase();
  const on = entityTaxa.useList({ target_entity_type: type, target_entity_id: id });
  const held = entityStatuses.useList({ target_entity_type: type, target_entity_id: id });
  // Only the taxa and status on this record, by id (not the world's whole taxonomy).
  const taxonOf = useRowsById(taxa, (on.data ?? []).map((link) => link.taxon_id)).data ?? new Map();
  const statusOf = useRowsById(statuses, (held.data ?? []).map((link) => link.status_id)).data ?? new Map();
  const chips: Chip[] | undefined = on.data?.map((link) => {
    const taxon = taxonOf.get(link.taxon_id);
    return {
      id: link.id,
      name: taxon?.name ?? null,
      colour: taxon?.colour ?? null,
      kind: taxon?.kind ?? null,
      href: taxonomyPath(base, world, link.taxon_id),
    };
  });
  const first = held.data?.[0];
  const current = first === undefined ? undefined : statusOf.get(first.status_id);
  const status: Chip | null | undefined =
    held.data === undefined
      ? undefined
      : first === undefined
        ? null
        : { id: first.id, name: current?.name ?? null, colour: current?.colour ?? null, kind: null, href: null };
  return (
    <TaxonChips status={status} taxa={chips} error={on.error ?? held.error} onRetry={() => Promise.all([on.mutate(), held.mutate()])} />
  );
}

/** A person's or organisation's relations (W5), both directions, each end named and linked. */
function Relations({ world, type, id }: { world: string; type: 'person' | 'faction'; id: string }): ReactElement {
  const base = useWikiBase();
  const gm = useIsGm();
  const from = relationships.useList(type === 'person' ? { person_id: id } : { faction_id: id });
  const to = relationships.useList(type === 'person' ? { target_person_id: id } : { target_faction_id: id });
  const ties = [...(from.data ?? []), ...(to.data ?? [])];
  // Each other end named by id; a player never sees a tie to someone kept to the GM.
  const named = useNamed(ties.flatMap((row) => [row.person_id, row.faction_id, row.target_person_id, row.target_faction_id]));
  const hiddenEnd = (personId: string | null, factionId: string | null): boolean =>
    !gm && named.data?.get(personId ?? factionId ?? '')?.gm_only === true;
  const end = (personId: string | null, factionId: string | null) =>
    personId !== null
      ? { name: named.data?.get(personId)?.name ?? null, href: recordPath(base, world, 'person', personId) }
      : factionId !== null
        ? { name: named.data?.get(factionId)?.name ?? null, href: recordPath(base, world, 'faction', factionId) }
        : { name: null, href: null };
  // A mirrored pair would show twice from either end; the outgoing half stands for both.
  const outgoing = from.data ?? [];
  const shown = new Set(outgoing.map((row) => row.id));
  const incoming = (to.data ?? []).filter((row) => row.mirror_relationship_id === null || !shown.has(row.mirror_relationship_id));
  // A relation's attitude now: its latest resolved influence (W56), else what it was written with.
  // Only these relations' influences, and only the hooks they name.
  const influences = useRowsWhere(relationInfluences, 'relationship_id', ties.map((row) => row.id));
  const resolvedAt = useResolvedAt((influences.data ?? []).map((one) => one.hook_id));
  const influenced = (id: string, written: number | null): number | null => {
    const resolved = (influences.data ?? [])
      .filter((one) => one.relationship_id === id && resolvedAt[one.hook_id] !== undefined)
      .sort((a, b) => (resolvedAt[a.hook_id] ?? '').localeCompare(resolvedAt[b.hook_id] ?? ''));
    return resolved.at(-1)?.to_intensity ?? written;
  };
  const lines: RelationLine[] | undefined =
    from.data === undefined || to.data === undefined
      ? undefined
      : [
          ...outgoing.filter((row) => !hiddenEnd(row.target_person_id, row.target_faction_id)).map((row) => ({ row, other: end(row.target_person_id, row.target_faction_id) })),
          ...incoming.filter((row) => !hiddenEnd(row.person_id, row.faction_id)).map((row) => ({ row, other: end(row.person_id, row.faction_id) })),
        ].map(({ row, other }) => ({
          id: row.id,
          ...other,
          kind: row.kind,
          intensity: influenced(row.id, row.intensity),
          colour: row.colour,
          mirrored: row.mirror_relationship_id !== null,
        }));
  return <RelationList lines={lines} error={from.error ?? to.error} onRetry={() => Promise.all([from.mutate(), to.mutate()])} />;
}

/** How this person regards others now (W56): per target, the latest resolved trigger, else the baseline. */
function Dispositions({ world, id }: { world: string; id: string }): ReactElement {
  const base = useWikiBase();
  const rows = dispositions.useList({ person_id: id });
  // Only the hooks that change them, and the people and organisations they're toward, by id.
  const triggers = useRowsById(hooks, (rows.data ?? []).map((row) => row.trigger_hook_id));
  const resolvedAt = resolvedOf(triggers.data);
  const plot = { resolvedAt, nameOf: (hookId: string) => triggers.data?.get(hookId)?.name ?? 'a hook' };
  const named = useNamed((rows.data ?? []).flatMap((row) => [row.target_person_id, row.target_faction_id]));
  const personName = new Map([...(named.data?.values() ?? [])].map((row) => [row.id, row.name]));
  const factionName = personName;
  const groups = new Map<string, NonNullable<typeof rows.data>>();
  for (const row of rows.data ?? []) {
    const key = `${row.target_kind}:${row.target_person_id ?? row.target_faction_id ?? ''}`;
    groups.set(key, [...(groups.get(key) ?? []), row]);
  }
  const lines: DispositionLine[] | undefined =
    rows.data === undefined
      ? undefined
      : [...groups.entries()].map(([key, entries]) => {
          const first = entries[0]!;
          const attitude = currentAttitude(
            entries.map((entry) => ({ attitude: entry.attitude, default: entry.is_default === true, trigger: entry.trigger_hook_id })),
            plot.resolvedAt,
          );
          const because = entries.filter((entry) => entry.trigger_hook_id !== null && entry.attitude === attitude && plot.resolvedAt[entry.trigger_hook_id] !== undefined).at(-1);
          const chosen = because ?? entries.find((entry) => entry.is_default === true);
          return {
            key,
            target:
              first.target_kind === 'party'
                ? 'The party'
                : first.target_person_id !== null
                  ? (personName.get(first.target_person_id) ?? 'Someone')
                  : (factionName.get(first.target_faction_id ?? '') ?? 'An organisation'),
            href:
              first.target_kind === 'person'
                ? recordPath(base, world, 'person', first.target_person_id ?? '')
                : first.target_kind === 'faction'
                  ? recordPath(base, world, 'faction', first.target_faction_id ?? '')
                  : null,
            attitude,
            because: because?.trigger_hook_id ? plot.nameOf(because.trigger_hook_id) : null,
            note: chosen?.note ?? null,
          };
        });
  return <DispositionList lines={lines} error={rows.error} onRetry={() => rows.mutate()} />;
}

/** When each of these hooks was resolved (ISO), read by id: what dispositions and influences turn on. */
function resolvedOf(rows: Map<string, { id: string; resolved_at: string | null }> | undefined): Record<string, string> {
  const resolvedAt: Record<string, string> = {};
  for (const hook of rows?.values() ?? []) if (hook.resolved_at !== null) resolvedAt[hook.id] = hook.resolved_at;
  return resolvedAt;
}

function useResolvedAt(ids: readonly (string | null)[]): Record<string, string> {
  return resolvedOf(useRowsById(hooks, ids).data);
}

/** Where a hook stands (W57), and marking it as happened or not: from its own requirement (or its
 * parents) and only the hooks that names, never the world's whole plot. */
function Standing({ id }: { id: string }): ReactElement | null {
  const one = hooks.useOne(id);
  const parents = hookDependencies.useList({ child_hook_id: id });
  const hook = one.data;
  const requirement: Requirement | null =
    hook === undefined || parents.data === undefined
      ? null
      : hook.requires !== null
        ? checkedRequirement(JSON.parse(hook.requires) as unknown)
        : parents.data.length === 0
          ? null
          : { all: parents.data.map((edge) => edge.parent_hook_id) };
  const named = useRowsById(hooks, requirement === null ? [] : leavesOf(requirement));
  const { update } = hooks.useActions();
  const writes = useWrites(() => Promise.all([one.mutate(), named.mutate()]));
  if (hook === undefined || parents.data === undefined || (requirement !== null && named.data === undefined && named.error === undefined)) return null;
  const resolved = Object.keys(resolvedOf(named.data));
  const nameOf = (hookId: string): string => named.data?.get(hookId)?.name ?? 'a hook';
  return (
    <HookState
      state={hookState(requirement, resolved, hook.resolved_at !== null)}
      needs={requirement === null ? null : describeRequirement(requirement, nameOf)}
      excuse={hook.excuse}
      resolvedOn={hook.resolved_at === null ? null : new Date(hook.resolved_at).toLocaleDateString()}
      busy={writes.busy}
      problem={writes.problem}
      onResolve={() => void writes.run(update(hook, { resolved_at: new Date().toISOString() }), 'The hook could not be marked as happened', 'Marked as happened')}
      onUnresolve={() => void writes.run(update(hook, { resolved_at: null, resolved_journal_id: null }), 'The hook could not be changed', 'Marked as not happened')}
    />
  );
}

/** The record's picture by link, through its own resource. */
function Picture({ kind, id }: { kind: EntityKind; id: string }): ReactElement {
  const readOnly = !useIsGm();
  const shownAs = useShownAs();
  switch (kind) {
    case 'location':
      return <PictureOf resource={places} id={id} readOnly={readOnly} />;
    case 'person':
      return <PictureOf resource={people} id={id} readOnly={readOnly} name={shownAs ?? undefined} />;
    case 'faction':
      return <PictureOf resource={factions} id={id} readOnly={readOnly} />;
    case 'item':
      return <PictureOf resource={items} id={id} readOnly={readOnly} />;
    case 'journal':
      return <PictureOf resource={journals} id={id} readOnly={readOnly} />;
    case 'hook':
      return <PictureOf resource={hooks} id={id} readOnly={readOnly} />;
  }
}

/** Where the record came from (homebrew, official or adapted), through its own resource. */
function Origin({ kind, id }: { kind: EntityKind; id: string }): ReactElement {
  const readOnly = !useIsGm();
  switch (kind) {
    case 'location':
      return <OriginOf resource={places} id={id} readOnly={readOnly} />;
    case 'person':
      return <OriginOf resource={people} id={id} readOnly={readOnly} />;
    case 'faction':
      return <OriginOf resource={factions} id={id} readOnly={readOnly} />;
    case 'item':
      return <OriginOf resource={items} id={id} readOnly={readOnly} />;
    case 'journal':
      return <OriginOf resource={journals} id={id} readOnly={readOnly} />;
    case 'hook':
      return <OriginOf resource={hooks} id={id} readOnly={readOnly} />;
  }
}

/** The posts on the record (W3), pinned first. */
function Posts({ type, id }: { type: EntityKind; id: string }): ReactElement {
  const rows = posts.useList({ target_entity_type: type, target_entity_id: id });
  return <PostList posts={rows.data} error={rows.error} onRetry={() => rows.mutate()} />;
}

/** What the player characters know about this record (rpg_core 020): for the GM, who knows what, a
 * fact added for one of the campaign's characters and any removed; for a player, what their own
 * character knows (with no text, only that they know of it, which opened the record to them). */
function Known({ world, kind, id, naming = null }: { world: string; kind: EntityKind; id: string; naming?: Naming | null }): ReactElement | null {
  // A fact's text keeps the name of a person shown as unnamed out too.
  const said = (text: string | null): string | null => (text === null || naming === null ? text : withoutName(text, naming));
  const viewer = useViewer();
  const personId = viewer === 'gm' ? null : viewer.personId;
  const facts = knownFacts.useList(personId === null ? { target_entity_id: id } : { person_id: personId, target_entity_id: id });
  const { create, remove } = knownFacts.useActions();
  const writes = useWrites(() => facts.mutate());
  const self = people.useOne(personId);
  const named = useNamed(personId === null ? (facts.data ?? []).map((row) => row.person_id) : []);
  const inCampaign = settingOf(world) === null;
  const characters = people.useList({ campaign_id: world, kind: 'pc' }, personId === null && inCampaign);
  if (personId !== null) {
    const learned = facts.data?.filter((row) => row.text !== null).map((row): KnownFactLine => ({ id: row.id, who: null, text: said(row.text) }));
    if (learned !== undefined && learned.length === 0) return null;
    return <KnownFacts title={`What ${self.data?.name ?? 'your character'} knows`} lines={learned} error={facts.error} onRetry={() => facts.mutate()} />;
  }
  if (!inCampaign) return null;
  const lines = facts.data?.map((row): KnownFactLine => ({ id: row.id, who: named.data?.get(row.person_id)?.name ?? 'Someone', text: said(row.text) }));
  return (
    <KnownFacts
      title='Who knows'
      lines={lines}
      error={facts.error}
      onRetry={() => facts.mutate()}
      characters={(characters.data ?? []).map((one) => ({ id: one.id, name: one.name }))}
      problem={writes.problem}
      onAdd={async (person, text) =>
        (await writes.run(create({ person_id: person, target_entity_type: kind, target_entity_id: id, text: text.trim() === '' ? null : text }), 'The fact could not be added', 'Fact added'))
          ? null
          : 'The fact could not be added'
      }
      onRemove={(line) => {
        const row = facts.data?.find((one) => one.id === line.id);
        if (row !== undefined) void writes.run(remove(row), 'The fact could not be removed', 'Fact removed');
      }}
    />
  );
}

function Record({
  world,
  kind,
  id,
  record,
  error,
  onRetry,
  where,
  canCarry,
  canPost,
  extra,
}: {
  world: string;
  kind: EntityKind;
  id: string;
  record: Shown | undefined;
  error: Error | undefined;
  onRetry: () => Promise<unknown>;
  where: EntityPageProps['where'];
  canCarry: boolean;
  canPost: boolean;
  /** Kind-specific sections, after the entry (a hook's plot links). */
  extra?: ReactNode;
}): ReactElement {
  const base = useWikiBase();
  const words = ENTITY_KINDS[kind];
  const can = useCapabilities();
  const gm = useIsGm();
  // A player: only what a player may read (features/viewer). The plain-text copy stands in only for
  // a record with no entry (an entry's copy would carry its GM sections). Whether the record is kept to the GM
  // comes with its name (world_entity?ids=); a hook is always the GM's.
  const secrecy = useNamed(gm || kind === 'hook' ? [] : [id]);
  const viewer = useViewer();
  // A character who knows of it (a known fact, rpg_core 020) may read a record kept to the GM.
  const known = knownFacts.useList(viewer === 'gm' ? {} : { person_id: viewer.personId, target_entity_id: id }, viewer !== 'gm' && secrecy.data?.get(id)?.gm_only === true);
  const unlocked = (known.data ?? []).length > 0;
  // A setting's canon record read in a campaign: that campaign's overlay entry, when it has one
  // (operator, 2026-11-30: "Build the overlay"; Faerûn as the Split Antler reads it).
  const inCampaign = settingOf(world) === null && record !== undefined && record.campaign_id === null;
  const overlay = campaignOverlays.useList({ campaign_id: world, target_entity_id: id }, inCampaign);
  const own = inCampaign ? (overlay.data?.[0]?.entry ?? null) : null;
  // A person the reader can't name (features/shownAs): titled by their description, every word of
  // their names kept out of what the page shows (lib/shownAs).
  const shownAs = useShownAs();
  const naming: Naming | null = kind === 'person' && shownAs !== null && record !== undefined ? { names: [record.name, ...storedNames(record.aliases ?? null)], shownAs } : null;
  const title = kind === 'person' && shownAs !== null ? shownAs : record?.name;
  if (!gm && (kind === 'hook' || (secrecy.data?.get(id)?.gm_only === true && !unlocked))) {
    return (
      <>
        <PageHeader title={kind === 'hook' ? 'Kept to the GM' : (title ?? 'Kept to the GM')} />
        <p className='text-sm text-muted-foreground'>This is the GM&rsquo;s, not something your character knows.</p>
      </>
    );
  }
  const read = record === undefined ? undefined : { ...record, entry: own ?? record.entry };
  const shown = gm || read === undefined ? read?.entry : publicEntry(read.entry);
  const entry = naming === null || shown === undefined ? shown : entryWithoutName(shown, naming);
  const description = record === undefined ? undefined : naming === null ? record.description : withoutName(record.description ?? '', naming);
  return (
    <>
      <PageHeader title={title ?? 'Loading'} />
      <Link href={kindPath(base, world, kind)} className='text-sm underline-offset-4 hover:underline'>
        {`All ${words.plural}`}
      </Link>
      {error !== undefined && <LoadProblem what='this page' error={error} onRetry={onRetry} />}
      {record === undefined && error === undefined && <SkeletonRows rows={4} label='Loading' />}
      {record !== undefined && (
        <>
          {record.is_template === true && (
            <p className='rounded-md border px-3 py-2 text-sm'>A template: copied into campaigns, never one of a campaign&rsquo;s facts.</p>
          )}
          {naming === null && <Names aliases={storedNames(record.aliases ?? null)} keywords={storedNames(record.keywords ?? null)} />}
          <Picture kind={kind} id={id} />
          <Origin kind={kind} id={id} />
          <EntityPage kind={record.kind} entry={entry ?? null} description={gm || record.entry === null ? (description ?? null) : null} where={where} />
          {gm && extra}
          {kind !== 'hook' && <Known world={world} kind={kind} id={id} naming={naming} />}
          {can.properties && <Properties type={kind} id={id} />}
          {can.taxonomy && <Classification world={world} type={kind} id={id} />}
          {can.relations && (kind === 'person' || kind === 'faction') && <Relations world={world} type={kind} id={id} />}
          {canPost && <Posts type={kind} id={id} />}
          {canCarry && <Carries world={world} type={kind} id={id} />}
        </>
      )}
    </>
  );
}

const placeHref = (base: string, world: string, id: string) => recordPath(base, world, 'location', id);

function PlacePage({ world, id, can }: { world: string; id: string; can: Capabilities }): ReactElement {
  const base = useWikiBase();
  const one = places.useOne(id);
  const parent = places.useOne(one.data?.parent_id ?? null);
  const where = parent.data === undefined ? undefined : { label: 'In', name: parent.data.name, href: placeHref(base, world, parent.data.id) };
  return <Record world={world} kind='location' id={id} record={one.data} error={one.error} onRetry={() => one.mutate()} where={where} canCarry={can.items} canPost={can.posts} />;
}

/** How the AI plays a person (S4c), edited in place. */
function Voice({ id }: { id: string }): ReactElement | null {
  const one = people.useOne(id);
  const { update } = people.useActions();
  const writes = useWrites(() => one.mutate());
  const person = one.data;
  if (person === undefined) return null;
  return (
    <VoicePanel
      voice={storedVoice(person.voice ?? null)}
      canEdit
      onSave={async (voice) =>
        (await writes.run(update(person, { voice: JSON.stringify(voice) }), 'The voice could not be saved', 'Voice saved')) ? null : 'The voice could not be saved'
      }
    />
  );
}

/** The lines a person never crosses (operator, 2026-11-28), edited in place. */
function Invariants({ id }: { id: string }): ReactElement | null {
  const one = people.useOne(id);
  const { update } = people.useActions();
  const writes = useWrites(() => one.mutate());
  const person = one.data;
  if (person === undefined) return null;
  return (
    <InvariantsPanel
      invariants={storedInvariants(person.invariants ?? null)}
      canEdit
      onSave={async (lines) =>
        (await writes.run(update(person, { invariants: JSON.stringify(lines) }), 'The lines could not be saved', 'Lines saved')) ? null : 'The lines could not be saved'
      }
    />
  );
}

/** A playthrough's person and its scenario: elevate them, or see their copy there. */
function Elevate({ world, id }: { world: string; id: string }): ReactElement | null {
  const base = useWikiBase();
  const client = useClient();
  const campaign = worlds.useOne(settingOf(world) === null ? world : null);
  const scenario = worlds.useOne(campaign.data?.scenario_id ?? null);
  const properties = useProperties('person', id);
  const person = people.useOne(id);
  const mark = properties.data?.find((row) => row.key === ELEVATED_PROPERTY)?.value ?? null;
  const twin = people.useOne(mark);
  // Someone the scenario already has by name (copied in at start, or elevated before) has nothing to
  // elevate: as the server's elevate_person matches them (operator, 2026-11-24).
  const same = people.useList(
    { campaign_id: scenario.data?.id ?? '', name: person.data?.name ?? '' },
    scenario.data !== undefined && person.data !== undefined && mark === null,
  );
  if (scenario.data === undefined || properties.data === undefined || person.data === undefined) return null;
  if (mark !== null || (same.data ?? []).some((row) => row.name.trim().toLowerCase() === person.data?.name.trim().toLowerCase())) return null;
  if (same.data === undefined) return null;
  const elevated = twin.data === undefined ? null : { name: twin.data.name, href: recordPath(base, scenario.data.id, 'person', twin.data.id) };
  return (
    <ElevatePanel
      scenario={{ name: scenario.data.name }}
      elevated={elevated}
      onElevate={async () => {
        try {
          await client.post(`/v1/campaign/${encodeURIComponent(world)}/elevate`, { elevate: { person_id: id } });
          await properties.mutate();
          return null;
        } catch (error) {
          return error instanceof Error ? error.message : 'They could not be elevated';
        }
      }}
    />
  );
}

function PersonPage({ world, id, can }: { world: string; id: string; can: Capabilities }): ReactElement {
  const base = useWikiBase();
  const one = people.useOne(id);
  const place = places.useOne(one.data?.location_id ?? null);
  const where = place.data === undefined ? undefined : { label: 'At', name: place.data.name, href: placeHref(base, world, place.data.id) };
  return (
    <Record
      world={world}
      kind='person'
      id={id}
      record={one.data}
      error={one.error}
      onRetry={() => one.mutate()}
      where={where}
      canCarry={can.items}
      canPost={can.posts}
      extra={
        <>
          <Voice id={id} />
          <Invariants id={id} />
          {can.properties && <Elevate world={world} id={id} />}
          {can.hooks && <Dispositions world={world} id={id} />}
        </>
      }
    />
  );
}

function FactionPage({ world, id, can }: { world: string; id: string; can: Capabilities }): ReactElement {
  const base = useWikiBase();
  const one = factions.useOne(id);
  const parent = factions.useOne(one.data?.parent_id ?? null);
  const where =
    parent.data === undefined ? undefined : { label: 'Part of', name: parent.data.name, href: recordPath(base, world, 'faction', parent.data.id) };
  return <Record world={world} kind='faction' id={id} record={one.data} error={one.error} onRetry={() => one.mutate()} where={where} canCarry={can.items} canPost={can.posts} />;
}

function ItemPage({ world, id, can }: { world: string; id: string; can: Capabilities }): ReactElement {
  const one = items.useOne(id);
  return <Record world={world} kind='item' id={id} record={one.data} error={one.error} onRetry={() => one.mutate()} where={undefined} canCarry={can.items} canPost={can.posts} />;
}

function JournalPage({ world, id, can }: { world: string; id: string; can: Capabilities }): ReactElement {
  const base = useWikiBase();
  const one = journals.useOne(id);
  const place = places.useOne(one.data?.location_id ?? null);
  const where = place.data === undefined ? undefined : { label: 'At', name: place.data.name, href: placeHref(base, world, place.data.id) };
  return (
    <Record world={world} kind='journal' id={id} record={one.data} error={one.error} onRetry={() => one.mutate()} where={where} canCarry={false} canPost={can.posts} />
  );
}

/** A hook's prerequisites, what it leads to, and who is on it, each named and linked. */
function Plot({ world, id }: { world: string; id: string }): ReactElement {
  const base = useWikiBase();
  const waits = hookDependencies.useList({ child_hook_id: id });
  const leads = hookDependencies.useList({ parent_hook_id: id });
  const mine = personHooks.useList({ hook_id: id });
  const theirs = factionHooks.useList({ hook_id: id });
  // Only the hooks, people and organisations this hook names, by id.
  const linkedHooks = useRowsById(hooks, [...(waits.data ?? []).map((edge) => edge.parent_hook_id), ...(leads.data ?? []).map((edge) => edge.child_hook_id)]);
  const named = useNamed([...(mine.data ?? []).map((row) => row.person_id), ...(theirs.data ?? []).map((row) => row.faction_id)]);
  const hookName = new Map([...(linkedHooks.data?.values() ?? [])].map((row) => [row.id, row.name]));
  const personName = new Map([...(named.data?.values() ?? [])].map((row) => [row.id, row.name]));
  const factionName = personName;
  const linked = (hookId: string): LinkedHook => ({ id: hookId, name: hookName.get(hookId) ?? null, href: recordPath(base, world, 'hook', hookId) });
  const takers: Taker[] | undefined =
    mine.data === undefined || theirs.data === undefined
      ? undefined
      : [
          ...mine.data.map((row) => ({
            id: row.id,
            name: personName.get(row.person_id) ?? null,
            href: recordPath(base, world, 'person', row.person_id),
            status: row.status,
            progress: row.progress,
          })),
          ...theirs.data.map((row) => ({
            id: row.id,
            name: factionName.get(row.faction_id) ?? null,
            href: recordPath(base, world, 'faction', row.faction_id),
            status: row.status,
            progress: row.progress,
          })),
        ];
  const error = waits.error ?? leads.error ?? mine.error ?? theirs.error;
  return (
    <HookLinks
      waitsOn={waits.data?.map((edge) => linked(edge.parent_hook_id))}
      leadsTo={leads.data?.map((edge) => linked(edge.child_hook_id))}
      takers={takers}
      error={error}
      onRetry={() => Promise.all([waits.mutate(), leads.mutate(), mine.mutate(), theirs.mutate()])}
    />
  );
}

function HookPage({ world, id, can }: { world: string; id: string; can: Capabilities }): ReactElement {
  const base = useWikiBase();
  const one = hooks.useOne(id);
  const giver = people.useOne(one.data?.giver_person_id ?? null);
  const where = giver.data === undefined ? undefined : { label: 'Given by', name: giver.data.name, href: recordPath(base, world, 'person', giver.data.id) };
  return (
    <Record
      world={world}
      kind='hook'
      id={id}
      record={one.data}
      error={one.error}
      onRetry={() => one.mutate()}
      where={where}
      canCarry={false}
      canPost={can.posts}
      extra={
        <>
          <Standing id={id} />
          <Plot world={world} id={id} />
        </>
      }
    />
  );
}

const PAGES = { location: PlacePage, person: PersonPage, faction: FactionPage, item: ItemPage, journal: JournalPage, hook: HookPage } as const;

/**
 * A record's page. `viewer` (default 'gm') is who reads it: rpg-ai's play drawer passes
 * `{ personId }` for a player's seat, and the page then shows only what a player may (features/viewer).
 * `shownAs`, for a person the reader doesn't know by name (operator, 2026-11-25: "Their character
 * page should still work"), is what the page calls them (their unnamed_as): it titles the page and
 * stands in for their name and aliases wherever the page shows them (features/shownAs).
 */
export function RecordPage({
  viewer = 'gm',
  shownAs,
  ...params
}: {
  world: string;
  kind: string;
  id: string;
  viewer?: Viewer;
  shownAs?: string;
}): ReactElement {
  return (
    <ViewerProvider viewer={viewer}>
      <ShownAsProvider shownAs={shownAs?.trim() ? shownAs.trim() : null}>
        <RecordPageBody {...params} />
      </ShownAsProvider>
    </ViewerProvider>
  );
}

function RecordPageBody(params: { world: string; kind: string; id: string }): ReactElement {
  const can = useCapabilities();
  if (!isEntityKind(params.kind)) notFound();
  const words = ENTITY_KINDS[params.kind];
  const Page = PAGES[params.kind];
  return (
    <main className='mx-auto grid w-full max-w-3xl content-start gap-6 px-4 py-8'>
      {!can.loaded ? (
        <SkeletonRows rows={3} label='Loading' />
      ) : can[words.needs] ? (
        <Page key={params.kind} world={params.world} id={params.id} can={can} />
      ) : (
        <Unavailable what={words.plural} />
      )}
    </main>
  );
}
