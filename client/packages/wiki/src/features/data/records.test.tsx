// SPDX-License-Identifier: AGPL-3.0-or-later
// A list's filter reaches the client as params, not in the path (the client adds its own
// ?offset=&limit=; a path with a query got a second `?` and every filtered list came back empty).
import { renderHook, waitFor } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';

const list = vi.fn().mockResolvedValue([]);
const post = vi.fn();
vi.mock('zephyrex', () => ({ useClient: () => ({ list, post }) }));

describe('resource useList', () => {
  it('passes the filter as params and keeps the path clean', async () => {
    const { places } = await import('./records');
    renderHook(() => places.useList({ campaign_id: 'w1' }));
    await waitFor(() => expect(list).toHaveBeenCalled());
    const [path, key, , params] = list.mock.calls[0] as [string, string, unknown, Record<string, string>];
    expect([path, key, params]).toEqual(['/v1/location', 'locations', { campaign_id: 'w1' }]);
  });
});

describe('resource useActions', () => {
  it('answers a create at once and reads the lists again in the background', async () => {
    // Zephyrex RPG, 2026-12-03: a create awaited every mounted list's reload (2,400 people, page
    // by page), which held a campaign start past 15 minutes.
    const { people } = await import('./records');
    const saved = { id: 'p1', created_at: '2026-12-03T00:00:00Z', updated_at: null, name: 'Tam', description: null, entry: null, kind: null, campaign_id: null, location_id: null };
    post.mockResolvedValue({ person: saved });
    const { result } = renderHook(() => ({ list: people.useList(), actions: people.useActions() }));
    await waitFor(() => expect(result.current.list.data).toEqual([]));
    let release: (rows: unknown[]) => void = () => undefined;
    list.mockImplementation(() => new Promise((resolve) => (release = resolve)));
    const made = await result.current.actions.create({ name: 'Tam' });
    expect(made).toMatchObject({ id: 'p1', name: 'Tam' });
    let fresh = false;
    const settled = result.current.actions.settled().then(() => (fresh = true));
    await waitFor(() => expect(list).toHaveBeenCalledTimes(2));
    expect(fresh).toBe(false);
    release([saved]);
    await settled;
    await waitFor(() => expect(result.current.list.data).toHaveLength(1));
  });
});
