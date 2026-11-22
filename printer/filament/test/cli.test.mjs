import { describe, it, expect, beforeEach } from "vitest";
import { mkdtempSync, readFileSync, writeFileSync, existsSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { zipSync, strToU8 } from "fflate";
import { run } from "../src/cli.mjs";
import { readEvents } from "../src/ledger.mjs";

const spool = (id, over = {}) => ({
  id, source: "bambu", brand: "Bambu Lab", material: "PLA", productLine: "PLA Basic",
  colourName: "White", hex: "#FFFFFF", weightKg: 1, ...over,
});
const SPOOLS = [
  spool("bambu-white-1"),
  spool("bambu-black-1", { colourName: "Black", hex: "#000000" }),
  spool("bambu-black-2", { colourName: "Black", hex: "#000000" }),
  spool("bambu-yellow-1", { colourName: "Yellow", hex: "#F4EE2A" }),
  spool("amazon-purple-1", { source: "amazon", brand: "DURAMIC 3D", productLine: "PLA+", colourName: "Purple", hex: "#7030A0" }),
];

let dir;
let minute;
const ctx = () => ({ dir, spools: SPOOLS, now: new Date(Date.UTC(2026, 10, 22, 12, minute++)).toISOString(), env: {} });
const cli = (line) => run(line.split(" "), ctx());

function sliced3mf() {
  const xml = readFileSync(new URL("./fixtures/slice_info_sample.xml", import.meta.url), "utf8");
  const path = join(dir, "sign.3mf");
  writeFileSync(path, zipSync({ "Metadata/slice_info.config": strToU8(xml) }));
  return path;
}

beforeEach(() => {
  dir = mkdtempSync(join(tmpdir(), "cli-"));
  minute = 0;
});

describe("load and show", () => {
  it("lists a loaded spool in its slot", () => {
    expect(cli("load bambu-white-1 B4").code).toBe(0);
    const out = cli("show").stdout;
    expect(out).toMatch(/fil-0001\s+B4\s+PLA Basic White\s+1000 g\s+estimated/);
  });

  it("loads an already opened spool of the same line and colour before a sealed one", () => {
    cli("load bambu-black-1 A1");
    cli("unload A1");
    cli("load bambu-black-2 A2");
    const { events } = readEvents(dir);
    expect(events.filter((e) => e.type === "track")).toHaveLength(1);
    expect(events.at(-1)).toMatchObject({ type: "load", trackId: "fil-0001", slot: "A2" });
  });

  it("rejects a slot that does not exist", () => {
    const r = cli("load bambu-white-1 C9");
    expect(r.code).toBe(2);
    expect(r.stdout).toMatch(/slot/);
  });
});

describe("weigh and guess", () => {
  it("weighs with the stated tare and keeps the level estimated", () => {
    cli("weigh bambu-white-1 900");
    expect(cli("show").stdout).toMatch(/fil-0001\s+-\s+PLA Basic White\s+650 g\s+estimated/);
  });

  it("weighs with a measured tare as counted", () => {
    cli("weigh bambu-white-1 900 --tare 240");
    expect(cli("show").stdout).toMatch(/660 g\s+counted/);
  });

  it("starts a guessed spool as partly used and takes the fraction", () => {
    cli("guess amazon-purple-1 half");
    expect(readEvents(dir).events[0]).toMatchObject({ type: "track", start: "unknown" });
    expect(cli("show").stdout).toMatch(/PLA\+ Purple\s+500 g\s+estimated/);
  });
});

describe("need", () => {
  it("prints one row per filament with a verdict", () => {
    cli("load bambu-white-1 B4");
    cli("guess bambu-black-1 40");
    const out = cli(`need ${sliced3mf()}`).stdout;
    expect(out).toMatch(/PLA #FFFFFF\s+242\.1 g\s+enough\s+fil-0001 \(B4\)/);
    expect(out).toMatch(/PLA #000000\s+12\.3 g\s+enough/);
    expect(out).toMatch(/PLA #F4EE2A\s+8 g\s+enough\s+unopened/);
  });
});

describe("log-print and reorder", () => {
  it("logs a missed print against the slots given", () => {
    cli("load bambu-white-1 B4");
    cli(`log-print ${sliced3mf()} --slots 1=B4,2=A1,3=A2`);
    const print = readEvents(dir).events.at(-1);
    expect(print).toMatchObject({ type: "print", outcome: "finished", countedBy: "manual" });
    expect(print.grams).toEqual({ B4: 242.1, A1: 12.3, A2: 8 });
    expect(cli("show").stdout).toMatch(/757\.9 g/);
  });

  it("lists spools under 200 g, lowest first, and lines with no sealed stock", () => {
    cli("guess bambu-white-1 150");
    cli("guess bambu-yellow-1 90");
    cli("guess bambu-black-1 500");
    const out = cli("reorder").stdout;
    expect(out.indexOf("Yellow")).toBeLessThan(out.indexOf("White"));
    expect(out).not.toMatch(/Black\s+500/);
    expect(out).toMatch(/no sealed spool left: PLA Basic White/);
  });
});

describe("snapshot and usage", () => {
  it("rewrites levels.json after every change", () => {
    cli("load bambu-white-1 B4");
    const snap = JSON.parse(readFileSync(join(dir, "levels.json"), "utf8"));
    expect(snap).toMatchObject({ lowGrams: 200 });
    expect(snap.levels[0]).toMatchObject({ trackId: "fil-0001", slot: "B4" });
    expect(snap.unopened.length).toBeGreaterThan(0);
  });

  it("does not write a snapshot for read-only commands", () => {
    cli("show");
    expect(existsSync(join(dir, "levels.json"))).toBe(false);
  });

  it("answers an unknown command with usage and code 2", () => {
    const r = cli("explode");
    expect(r.code).toBe(2);
    expect(r.stdout).toMatch(/usage: levels/);
  });
});
