-- CreateTable
CREATE TABLE "CampaignOverlay" (
    "id" TEXT NOT NULL PRIMARY KEY,
    "createdById" TEXT NOT NULL,
    "campaignId" TEXT NOT NULL,
    "targetEntityType" TEXT NOT NULL,
    "targetEntityId" TEXT NOT NULL,
    "entry" TEXT,
    "description" TEXT,
    "links" TEXT,
    "createdAt" DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "updatedAt" DATETIME NOT NULL,
    "updatedById" TEXT
);

-- CreateIndex
CREATE INDEX "CampaignOverlay_targetEntityId_idx" ON "CampaignOverlay"("targetEntityId");

-- CreateIndex
CREATE UNIQUE INDEX "CampaignOverlay_campaignId_targetEntityId_key" ON "CampaignOverlay"("campaignId", "targetEntityId");

