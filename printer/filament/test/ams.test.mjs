import { describe, it, expect } from "vitest";
import { readFileSync } from "node:fs";
import { parseAms, formatAms, runAms, makeMask } from "../src/ams.mjs";

const report = JSON.parse(readFileSync(new URL("./fixtures/reports/p1p-idle-pushall.json", import.meta.url), "utf8"));

describe("parseAms", () => {
  const slots = parseAms(report);

  it("gives one row per AMS slot, A1..B4, then ext", () => {
    expect(slots.map((s) => s.slot)).toEqual(["A1", "A2", "A3", "A4", "B1", "B2", "B3", "B4", "ext"]);
  });

  it("reads type, colour, sub-brand and remain from each tray", () => {
    expect(slots[0]).toMatchObject({ slot: "A1", unit: 0, tray: 0, type: "PLA", color: "000000FF", hex: "#000000", subBrand: "PLA Matte", remain: 52 });
    expect(slots[3]).toMatchObject({ slot: "A4", type: "PLA", hex: "#C00D1E", subBrand: "PLA Basic", remain: 30 });
    expect(slots[4]).toMatchObject({ slot: "B1", unit: 1, tray: 0, hex: "#0086D6", remain: 100 });
    expect(slots[7]).toMatchObject({ slot: "B4", hex: "#FFFFFF", subBrand: "PLA Matte" });
  });

  it("reads the external spool from vt_tray", () => {
    expect(slots[8]).toMatchObject({ slot: "ext", unit: null, tray: 254, type: "PLA", color: "00000000" });
  });

  it("treats a negative remain as unknown", () => {
    const r = structuredClone(report);
    r.print.ams.ams[0].tray[1].remain = -3;
    expect(parseAms(r)[1].remain).toBeNull();
    expect(formatAms(parseAms(r))).toMatch(/^A2 .*unknown$/m);
  });

  it("marks a slot with no tray_type as empty", () => {
    const r = structuredClone(report);
    r.print.ams.ams[1].tray[2] = { id: "2" };
    expect(parseAms(r)[6]).toMatchObject({ slot: "B3", empty: true, type: null, hex: null, remain: null });
    expect(formatAms(parseAms(r))).toMatch(/^B3 +empty$/m);
  });

  it("returns null for a report without print.ams", () => {
    expect(parseAms({ print: { gcode_state: "IDLE" } })).toBeNull();
    expect(parseAms({})).toBeNull();
  });
});

describe("formatAms", () => {
  it("prints one aligned line per slot", () => {
    const lines = formatAms(parseAms(report)).split("\n");
    expect(lines).toHaveLength(9);
    expect(lines[0]).toMatch(/^A1 +PLA +#000000 +PLA Matte +52%$/);
    expect(lines[8]).toMatch(/^ext +PLA +#000000/);
  });
});

describe("runAms", () => {
  const read = async () => report;

  it("prints text by default", async () => {
    const { stdout, code } = await runAms([], { read });
    expect(code).toBe(0);
    expect(stdout.split("\n")[1]).toMatch(/^A2 +PLA +#FFFFFF +PLA Matte +14%$/);
  });

  it("prints JSON with --json", async () => {
    const { stdout, code } = await runAms(["--json"], { read });
    expect(code).toBe(0);
    const rows = JSON.parse(stdout);
    expect(rows).toHaveLength(9);
    expect(rows[2]).toMatchObject({ slot: "A3", hex: "#DE4343", remain: 27 });
  });

  it("fails with exit 1 and a masked message when the printer cannot be read", async () => {
    const mask = makeMask({ PRINTER_HOST: "10.0.0.9", BAMBU_SERIAL: "01P00A000000000", BAMBU_TOKEN: "12345678" });
    const { stdout, code } = await runAms([], { read: async () => { throw new Error("connect ECONNREFUSED 10.0.0.9:8883 for 01P00A000000000"); }, mask });
    expect(code).toBe(1);
    expect(stdout).toBe("could not read the AMS: connect ECONNREFUSED PRINTER_IP:8883 for SERIAL");
  });
});
