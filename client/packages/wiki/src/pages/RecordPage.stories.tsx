// SPDX-License-Identifier: AGPL-3.0-or-later
import type { Meta, StoryObj } from '@storybook/nextjs';
import { expect, within } from 'storybook/test';
import { withSignedIn, withZephyrexApi } from 'zephyrex/testing';
import { CAMPAIGN_ID, PLAYTHROUGH_ID, SETTING_SCOPE, wikiHandlers } from '../testing/wiki.mocks';
import { RecordPage } from './RecordPage';

const meta: Meta<typeof RecordPage> = {
  title: 'Wiki/Pages/Record',
  component: RecordPage,
  args: { world: CAMPAIGN_ID, kind: 'person', id: 'person-1' },
  parameters: { layout: 'fullscreen', msw: { handlers: wikiHandlers() } },
  // A signed-in session: the framework reads the extension list (capabilities) only for one.
  decorators: [withZephyrexApi, withSignedIn],
};
export default meta;
type Story = StoryObj<typeof meta>;

/** A person's page: who they are, where they stand, and their panels. */
export const Person: Story = {
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(await canvas.findByRole('heading', { level: 1, name: 'Mara Quill' })).toBeInTheDocument();
    await expect(await canvas.findByText('Keeps the Lantern House.')).toBeInTheDocument();
  },
};

/** A setting's canon place read in a campaign that has an overlay on it (operator, 2026-11-30:
 * "Build the overlay"): the campaign's own entry, naming its own place; canon's elsewhere. */
export const CanonInACampaign: Story = {
  args: { kind: 'location', id: 'location-4' },
  parameters: {
    msw: {
      handlers: wikiHandlers({
        rows: {
          campaign_overlay: [
            {
              id: 'campaign_overlay-1',
              campaign_id: CAMPAIGN_ID,
              target_entity_type: 'location',
              target_entity_id: 'location-4',
              entry: JSON.stringify([{ type: 'p', children: [{ text: 'Dark for twenty years; its keeper now lives at ' }, { type: 'mention', target_entity_type: 'location', target_entity_id: 'location-3', children: [{ text: 'The Lantern House' }] }, { text: '.' }] }]),
              description: 'Dark for twenty years; its keeper now lives at The Lantern House.',
              links: JSON.stringify([{ name: 'The Lantern House', target_entity_type: 'location', target_entity_id: 'location-3' }]),
            },
          ],
        },
      }),
    },
  },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(await canvas.findByRole('heading', { level: 1, name: 'The Old Lighthouse' })).toBeInTheDocument();
    await expect(await canvas.findByText(/its keeper now lives at/)).toBeInTheDocument();
    await expect(canvas.queryByText('Canon: dark for twenty years.')).not.toBeInTheDocument();
  },
};

/** The same canon place read in its setting: canon's own entry, no overlay. */
export const CanonInItsSetting: Story = {
  args: { world: SETTING_SCOPE, kind: 'location', id: 'location-4' },
  play: async ({ canvasElement }) => {
    await expect(await within(canvasElement).findByText('Canon: dark for twenty years.')).toBeInTheDocument();
  },
};

/** A hook's page.
export const Hook: Story = {
  args: { kind: 'hook', id: 'hook-1' },
  play: async ({ canvasElement }) => {
    await expect(await within(canvasElement).findByRole('heading', { level: 1, name: 'Who lit the lighthouse?' })).toBeInTheDocument();
  },
};

/** A place's page. */
export const Place: Story = {
  args: { kind: 'location', id: 'location-3' },
  play: async ({ canvasElement }) => {
    await expect(await within(canvasElement).findByRole('heading', { level: 1, name: 'The Lantern House' })).toBeInTheDocument();
  },
};

/** A player's character reads it (rpg-ai's drawer for a player's seat): the public entry and the
 * public properties only, read only, with no lorebook keys, GM sections or GM panels. */
export const PlayerView: Story = {
  args: { viewer: { personId: 'person-2' } },
  parameters: {
    msw: {
      handlers: wikiHandlers({ properties: { 'person-1': [{ key: 'Role', value: 'Innkeeper' }, { key: 'True name', value: 'Mara Vane', is_private: true }] } }),
    },
  },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(await canvas.findByRole('heading', { level: 1, name: 'Mara Quill' })).toBeInTheDocument();
    await expect(await canvas.findByText('Innkeeper')).toBeInTheDocument();
    await expect(canvas.getByText('Keeps the Lantern House.')).toBeInTheDocument();
    await expect(canvas.queryByText('She lit the lighthouse herself.')).not.toBeInTheDocument();
    await expect(canvas.queryByText('Mara Vane')).not.toBeInTheDocument();
    await expect(canvas.queryByText('Lorebook keys')).not.toBeInTheDocument();
    await expect(canvas.queryByRole('button', { name: 'Edit origin' })).not.toBeInTheDocument();
    await expect(canvas.queryByRole('button', { name: 'Elevate to scenario' })).not.toBeInTheDocument();
    // What their character has learned, read only.
    await expect(await canvas.findByRole('heading', { name: 'What Tobin Reyes knows' })).toBeInTheDocument();
    await expect(canvas.getByText('Mara keeps the lamp oil in the cellar.')).toBeInTheDocument();
    await expect(canvas.queryByRole('button', { name: 'Add known fact' })).not.toBeInTheDocument();
  },
};

/** A person the reader doesn't know by name (rpg-ai opens it with their unnamed_as; operator,
 * 2026-11-25: "Their character page should still work"): titled by the description, their name
 * and aliases kept out of the entry, the picture and what their character learned. */
export const ShownAsUnnamed: Story = {
  args: { viewer: { personId: 'person-2' }, shownAs: 'a woman in a grey hood' },
  parameters: {
    msw: {
      handlers: wikiHandlers({ properties: { 'person-1': [{ key: 'Role', value: 'Innkeeper' }] } }),
    },
  },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(await canvas.findByRole('heading', { level: 1, name: 'a woman in a grey hood' })).toBeInTheDocument();
    await expect(await canvas.findByText('Keeps the Lantern House.')).toBeInTheDocument();
    await expect(await canvas.findByText('Innkeeper')).toBeInTheDocument();
    // What their character learned, with her name kept out.
    await expect(await canvas.findByText('… keeps the lamp oil in the cellar.')).toBeInTheDocument();
    await expect(canvas.queryByRole('heading', { level: 1, name: 'Mara Quill' })).not.toBeInTheDocument();
    await expect(canvas.queryByText(/Mara|Quill/)).not.toBeInTheDocument();
  },
};

/** The same page for the GM: the GM section, private properties and the lorebook keys show. */
export const GmView: Story = {
  parameters: {
    msw: { handlers: wikiHandlers({ properties: { 'person-1': [{ key: 'True name', value: 'Mara Vane', is_private: true }] } }) },
  },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(await canvas.findByText('She lit the lighthouse herself.')).toBeInTheDocument();
    await expect(await canvas.findByText('Mara Vane')).toBeInTheDocument();
    await expect(canvas.getByText('Lorebook keys')).toBeInTheDocument();
    // Who knows what about her, and a fact added for one of the campaign's characters.
    await expect(await canvas.findByRole('heading', { name: 'Who knows' })).toBeInTheDocument();
    await expect(await canvas.findByText('Tobin Reyes:')).toBeInTheDocument();
    await expect(await canvas.findByRole('button', { name: 'Add known fact' })).toBeInTheDocument();
  },
};

/** A record kept to the GM that the player's character knows of (a known fact with no text): open to them. */
export const KnownOfByTheirCharacter: Story = {
  args: { id: 'person-3', viewer: { personId: 'person-2' } },
  parameters: {
    msw: {
      handlers: wikiHandlers({
        gmOnly: ['person-3'],
        rows: { known_fact: [{ id: 'known_fact-9', person_id: 'person-2', target_entity_type: 'person', target_entity_id: 'person-3', text: null, campaign_id: CAMPAIGN_ID }] },
      }),
    },
  },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(await canvas.findByRole('heading', { level: 1, name: 'Harbourmaster Vell' })).toBeInTheDocument();
    await expect(await canvas.findByText('Holds the keys to every boat.')).toBeInTheDocument();
  },
};

/** A record kept to the GM, opened by a player: nothing of it shows. */
export const KeptToTheGm: Story = {
  args: { id: 'person-3', viewer: { personId: 'person-2' } },
  parameters: { msw: { handlers: wikiHandlers({ gmOnly: ['person-3'] }) } },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(await canvas.findByText('This is the GM’s, not something your character knows.')).toBeInTheDocument();
    await expect(canvas.queryByText('Holds the keys to every boat.')).not.toBeInTheDocument();
  },
};

/** A hook is the GM's: a player sees none of it. */
export const HookForAPlayer: Story = {
  args: { kind: 'hook', id: 'hook-1', viewer: { personId: 'person-2' } },
  play: async ({ canvasElement }) => {
    await expect(await within(canvasElement).findByRole('heading', { level: 1, name: 'Kept to the GM' })).toBeInTheDocument();
  },
};

/** A playthrough's person the scenario already has by name: nothing to elevate. */
export const AlreadyInTheScenario: Story = {
  args: { world: PLAYTHROUGH_ID, id: 'person-5' },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(await canvas.findByText('Copied in at start.')).toBeInTheDocument();
    await expect(canvas.queryByRole('button', { name: 'Elevate to scenario' })).not.toBeInTheDocument();
  },
};

/** A person made in play, whom the scenario lacks: the GM can elevate them. */
export const MadeInPlay: Story = {
  args: { world: PLAYTHROUGH_ID, id: 'person-6' },
  play: async ({ canvasElement }) => {
    await expect(await within(canvasElement).findByRole('button', { name: 'Elevate to scenario' })).toBeInTheDocument();
  },
};
