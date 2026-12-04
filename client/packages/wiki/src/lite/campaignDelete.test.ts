// SPDX-License-Identifier: AGPL-3.0-or-later
// @vitest-environment node
/**
 * A lite campaign's delete takes its own records with it, as the server's remove_campaign_records
 * does (Zephyrex RPG, 2026-11-22: deleted playthroughs left every record copied into them): each
 * live record through its own kind's remove, then its moves, known facts and overlays, then itself.
 */
import type { PrismaClient } from '@prisma/client';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { bindPrisma } from './db';
import { campaignRecords, campaigns } from './worldRecords';

describe('campaigns.remove', () => {
  afterEach(() => vi.restoreAllMocks());

  it("removes each of the campaign's live records through its own kind, then what only the campaign held", async () => {
    const asked: [string, object][] = [];
    const held: Record<string, string[]> = { hook: ['h1'], person: ['p1', 'p2'], location: ['l1'], taxon: ['t1'] };
    const model = (name: string) => ({
      findMany: (args: object) => {
        asked.push([name, args]);
        return Promise.resolve((held[name] ?? []).map((id) => ({ id })));
      },
      deleteMany: (args: object) => ({ op: `${name}.deleteMany`, args }),
      delete: (args: object) => ({ op: `${name}.delete`, args }),
    });
    const ran: unknown[][] = [];
    bindPrisma(
      new Proxy({} as PrismaClient, {
        get: (_target, key) =>
          key === '$transaction'
            ? (steps: unknown[]) => {
                ran.push(steps);
                return Promise.resolve(steps);
              }
            : model(String(key)),
      }),
    );
    const removed: [string, string][] = [];
    for (const [name, spec] of campaignRecords()) {
      vi.spyOn(spec, 'remove').mockImplementation((recordId: string) => {
        removed.push([name, recordId]);
        return Promise.resolve();
      });
    }

    await campaigns.remove('c1');

    // Every kind is read for the campaign's live rows, newest kind first.
    expect(asked.map(([name]) => name)).toEqual(['hook', 'journal', 'item', 'person', 'faction', 'location', 'status', 'taxon', 'propertyKit']);
    expect(asked.every(([, args]) => JSON.stringify(args) === JSON.stringify({ where: { campaignId: 'c1', deletedAt: null }, select: { id: true } }))).toBe(true);
    expect(removed).toEqual([
      ['hook', 'h1'],
      ['person', 'p1'],
      ['person', 'p2'],
      ['location', 'l1'],
      ['taxon', 't1'],
    ]);
    // Then, together: its moves, known facts and overlays, and the campaign itself.
    expect(ran).toEqual([
      [
        { op: 'personMove.deleteMany', args: { where: { campaignId: 'c1' } } },
        { op: 'knownFact.deleteMany', args: { where: { campaignId: 'c1' } } },
        { op: 'campaignOverlay.deleteMany', args: { where: { campaignId: 'c1' } } },
        { op: 'campaign.delete', args: { where: { id: 'c1' } } },
      ],
    ]);
  });
});
