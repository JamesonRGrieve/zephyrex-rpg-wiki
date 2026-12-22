// @vitest-environment node
// SPDX-License-Identifier: AGPL-3.0-or-later
/**
 * A lite start asked for again with the caller's own key, as the server's (Zephyrex RPG, 2026-12-22):
 * the start already made is answered and nothing is copied twice.
 */
import type { PrismaClient } from '@prisma/client';
import { beforeEach, describe, expect, it } from 'vitest';
import { bindPrisma } from './db';
import { startOnce } from './scenarios';

const KEY = '5f0c7a52-3c1e-4d0b-9a55-0d6f6f1f2a10';
let copies = 0;
let broken = false;

beforeEach(() => {
  copies = 0;
  broken = false;
  // Each copy is one transaction; an empty scenario has nothing else to read or write.
  const campaign = (id: string) => ({
    id,
    createdById: 'o',
    name: 'Scenario',
    description: '',
    settingId: null,
    provenance: 'homebrew',
    source: null,
    isScenario: true,
    scenarioId: null,
    clockMinutes: null,
    backend: null,
    foundryWorldId: null,
    gameSystemId: null,
    createdAt: new Date(0),
    updatedAt: new Date(0),
    updatedById: null,
  });
  const one = (args: { where: { id: string } }) => Promise.resolve(campaign(args.where.id));
  const campaigns = {
    findFirst: one,
    findUniqueOrThrow: one,
    findMany: (args: { where: { id: string } }) => Promise.resolve([campaign(args.where.id)]),
    createMany: () => Promise.resolve({ count: 1 }),
  };
  const empty = { findMany: () => Promise.resolve([]), createMany: () => Promise.resolve({ count: 0 }) };
  const tx = new Proxy({}, { get: (_target, key) => (key === 'campaign' ? campaigns : empty) });
  bindPrisma({
    $transaction: async (work: (one: unknown) => Promise<unknown>) => {
      copies += 1;
      if (broken) throw new Error('the copy failed');
      return work(tx);
    },
  } as unknown as PrismaClient);
});

describe('a start with a key', () => {
  it('is made once, asked together or later, whatever the case of the key', async () => {
    const [first, together] = await Promise.all([startOnce('o1', 's1', { key: KEY }), startOnce('o1', 's1', { key: KEY })]);
    const later = await startOnce('o1', 's1', { key: KEY.toUpperCase() });
    expect([together.id, later.id]).toEqual([first.id, first.id]);
    expect(first).toMatchObject({ state: 'done', scenario_id: 's1', start_key: KEY });
    expect(copies).toBe(1);
  });

  it('is one scenario’s and one person’s', async () => {
    const first = await startOnce('o2', 's1', { key: KEY });
    await expect(startOnce('o2', 's2', { key: KEY })).rejects.toMatchObject({ status: 409 });
    expect((await startOnce('o3', 's1', { key: KEY })).id).not.toBe(first.id);
  });

  it('is free again when the copy failed, and no key never repeats', async () => {
    broken = true;
    await expect(startOnce('o4', 's1', { key: KEY })).rejects.toThrow('the copy failed');
    broken = false;
    expect((await startOnce('o4', 's1', { key: KEY })).state).toBe('done');
    const plain = [await startOnce('o4', 's1', {}), await startOnce('o4', 's1', {})];
    expect(plain[0]?.id).not.toBe(plain[1]?.id);
    expect(copies).toBe(4);
  });
});
