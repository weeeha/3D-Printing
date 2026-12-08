/**
 * The append-only ledger: one JSON event per line in <dir>/events.jsonl.
 * It is the tracker's only state; everything else is folded from it.
 */
import { appendFileSync, existsSync, mkdirSync, readFileSync } from "node:fs";
import { join } from "node:path";

export const EVENT_TYPES = new Set([
  "track", "weigh", "guess", "empty", "load", "unload", "print", "rfid", "watch", "note",
]);

/** Where the ledger lives. One folder for every worktree, so there is one history. */
export function ledgerDir(env = process.env) {
  if (env.FILAMENT_LEDGER) return env.FILAMENT_LEDGER;
  return join(env.HOME ?? "", "ClaudeCode Projects", "3D Printing", "printer", "levels");
}

const file = (dir) => join(dir, "events.jsonl");

/** Every readable event, in file order. A bad line (a power cut mid-write) is skipped, not fatal. */
export function readEvents(dir) {
  if (!existsSync(file(dir))) return { events: [], warnings: [] };
  const events = [];
  const warnings = [];
  readFileSync(file(dir), "utf8").split("\n").forEach((line, i) => {
    if (!line.trim()) return;
    try {
      events.push(JSON.parse(line));
    } catch {
      warnings.push(`events.jsonl line ${i + 1} is not valid JSON and was skipped`);
    }
  });
  return { events, warnings };
}

/** The access code must never reach the ledger, by key or by value. */
function assertNoSecret(event, env) {
  const token = env.BAMBU_TOKEN;
  const text = JSON.stringify(event);
  if ("BAMBU_TOKEN" in event || (token && text.includes(token))) {
    throw new Error("refusing to write the printer access code into the ledger");
  }
}

export function appendEvent(dir, event, env = process.env) {
  if (!EVENT_TYPES.has(event.type)) throw new Error(`unknown event type: ${event.type}`);
  assertNoSecret(event, env);
  const saved = { ...event, at: event.at ?? new Date().toISOString() };
  mkdirSync(dir, { recursive: true });
  appendFileSync(file(dir), JSON.stringify(saved) + "\n");
  return saved;
}

export function nextTrackId(events) {
  const max = events
    .filter((e) => e.type === "track" && /^fil-\d+$/.test(e.trackId ?? ""))
    .reduce((m, e) => Math.max(m, Number(e.trackId.slice(4))), 0);
  return `fil-${String(max + 1).padStart(4, "0")}`;
}
