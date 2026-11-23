import { useEffect, useState } from "react";
import type { Status } from "./status";

/**
 * Grams left per spool, from the filament tracker (printer/filament). The page
 * fetches /levels.json, which build:data writes from the local ledger. With no
 * file (any Vercel build) every helper here falls back to manual status.
 */
export type Confidence = "counted" | "estimated" | "unknown";

export type Level = {
  trackId: string;
  shelfId: string;
  line: string | null;
  colour: string | null;
  material: string | null;
  hex: string | null;
  grams: number | null;
  confidence: Confidence;
  slot: string | null;
};

export type NeedRow = {
  slot: number;
  grams: number;
  match: "exact" | "close" | "any" | "none";
  verdict: "enough" | "short" | "unknown" | "no-match";
  shortBy: number | null;
  from: "loaded" | "tracked" | "unopened" | null;
  trackId: string | null;
  spoolSlot: string | null;
  spoolGrams: number | null;
  spoolName: string | null;
};

export type LevelsPayload = {
  generatedAt: string;
  lowGrams: number;
  levels: Level[];
  unopened: unknown[];
  needs: Record<string, NeedRow[]>;
};

export function levelsBySpool(payload: LevelsPayload | null): Map<string, Level> {
  return new Map((payload?.levels ?? []).map((l) => [l.shelfId, l]));
}

/** Gone (set by hand) wins; Running low is set by hand or by the grams; otherwise Have. */
export function effectiveStatus(manual: Status, level: Level | undefined, lowGrams: number): Status {
  if (manual === "gone") return "gone";
  if (manual === "low") return "low";
  if (level && level.grams !== null && level.grams < lowGrams) return "low";
  return manual;
}

export function fractionLeft(level: Level | undefined, weightKg: number): number | null {
  if (!level || level.grams === null) return null;
  return Math.min(1, Math.max(0, level.grams / (weightKg * 1000)));
}

/** Short form under a spool: "650 g" weighed, "~650 g" estimated, "? g" unknown. */
export function gramsLabel(level: Level): string {
  if (level.grams === null) return "? g";
  const g = `${Math.round(level.grams)} g`;
  return level.confidence === "counted" ? g : `~${g}`;
}

export function gramsSentence(level: Level): string {
  const where = level.slot ? `in ${level.slot}` : null;
  if (level.grams === null) return ["Grams left unknown", where].filter(Boolean).join(", ");
  const g = `${Math.round(level.grams)} g left`;
  if (level.confidence === "counted") return [g, where ?? "weighed"].join(", ");
  return [`About ${g}`, where].filter(Boolean).join(", ");
}

export function needText(row: NeedRow, material: string): string {
  const spool = row.spoolSlot ? `${row.spoolName} in ${row.spoolSlot}` : row.spoolName;
  switch (row.verdict) {
    case "enough":
      return row.from === "unopened" ? `Enough: a sealed ${row.spoolName}` : `Enough: ${spool} has ${row.spoolGrams} g`;
    case "short":
      return `Short by ${row.shortBy} g: ${spool} has ${row.spoolGrams} g`;
    case "no-match":
      return `No ${material} spool on the shelf`;
    default:
      return row.match === "close" ? `Only a close colour on the shelf: ${row.spoolName}` : `Level unknown: ${spool}`;
  }
}

/** The tracker's snapshot, or null when there is none (no ledger, or a deployed build). */
export function useLevels(): LevelsPayload | null {
  const [payload, setPayload] = useState<LevelsPayload | null>(null);
  useEffect(() => {
    let live = true;
    fetch("/levels.json", { cache: "no-store" })
      .then((r) => (r.ok ? r.json() : null))
      .then((data) => live && setPayload(data))
      .catch(() => live && setPayload(null));
    return () => {
      live = false;
    };
  }, []);
  return payload;
}
