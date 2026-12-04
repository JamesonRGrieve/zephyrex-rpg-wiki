-- AlterTable: a campaign's game system (the VTT's pack slug in lite), as the server's rpg_systems adds game_system_id.
ALTER TABLE "Campaign" ADD COLUMN "gameSystemId" TEXT;
