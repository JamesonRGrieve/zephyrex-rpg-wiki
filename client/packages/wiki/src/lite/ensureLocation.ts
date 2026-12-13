// SPDX-License-Identifier: AGPL-3.0-or-later
/**
 * POST /v1/campaign/{id}/location {"location": {name, summary?, parent_id?}} → {"location": {id, name,
 * created}}, as the server's rpg_core answers it (ensure_location; operator, 2026-12-13, via Zephyrex
 * RPG: "We need the same location creation logic as character creation"): the campaign's place of
 * that name or alias, case aside, or a new one under the parent with the summary as its entry, GM
 * only and marked as made in play. Lite has one owner, the GM.
 */
import { apiErrorResponse, localOwner, notFound, parseBody, readJsonObject } from '@zephyrex/lite';
import type { NextRequest } from 'next/server';
import { NextResponse } from 'next/server';
import { z } from 'zod';
import { GM_ONLY_PROPERTY, LIMITS } from '../contract';
import { storedNames } from '../lib/names';
import { prisma } from './db';
import { MADE_IN_PLAY_PROPERTY } from './ensurePerson';

type Context = { params: Promise<Record<string, string>> };

const asked = z.object({
  name: z.string().trim().min(1).max(LIMITS.name_characters),
  summary: z.string().nullish(),
  parent_id: z.string().nullish(),
});

export async function campaignLocationPost(request: NextRequest, context: Context): Promise<NextResponse> {
  try {
    const owner = localOwner(request);
    const campaignId = (await context.params).id ?? '';
    const input = parseBody(asked, await readJsonObject(request), 'location');
    const campaign = await prisma.campaign.findFirst({ where: { id: campaignId, createdById: owner.id }, select: { id: true } });
    if (campaign === null) throw notFound('CampaignModel');
    const folded = input.name.toLocaleLowerCase();
    const places = await prisma.location.findMany({
      where: { campaignId, createdById: owner.id, deletedAt: null },
      select: { id: true, name: true, aliases: true },
      orderBy: { id: 'asc' },
    });
    const held =
      places.find((one) => one.name.trim().toLocaleLowerCase() === folded) ??
      places.find((one) => storedNames(one.aliases).some((alias) => alias.trim().toLocaleLowerCase() === folded));
    if (held !== undefined) return NextResponse.json({ location: { id: held.id, name: held.name, created: false } });
    const parentId = input.parent_id || null;
    if (parentId !== null) {
      const parent = await prisma.location.findFirst({ where: { id: parentId, createdById: owner.id, deletedAt: null }, select: { id: true } });
      if (parent === null) throw notFound('LocationModel');
    }
    const line = input.summary?.trim() ?? '';
    const now = new Date();
    const made = await prisma.$transaction(async (tx) => {
      const location = await tx.location.create({
        data: {
          createdById: owner.id,
          name: input.name,
          campaignId,
          parentId,
          provenance: 'homebrew',
          entry: line ? JSON.stringify([{ type: 'p', children: [{ text: line }] }]) : null,
          description: line,
          updatedAt: now,
        },
        select: { id: true, name: true },
      });
      const property = (key: string, value: string, valueType: string) => ({
        createdById: owner.id,
        targetEntityType: 'location',
        targetEntityId: location.id,
        key,
        value,
        valueType,
        ordinal: 0,
        isPrivate: true,
        updatedAt: now,
      });
      await tx.recordMetadata.createMany({ data: [property(GM_ONLY_PROPERTY, 'true', 'boolean'), property(MADE_IN_PLAY_PROPERTY, 'By the narrator', 'text')] });
      return location;
    });
    return NextResponse.json({ location: { id: made.id, name: made.name, created: true } });
  } catch (error) {
    return apiErrorResponse(error);
  }
}
