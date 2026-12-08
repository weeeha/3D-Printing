import { describe, it, expect } from "vitest";
import { computeLevels, unopenedCounts, statedNetGrams, LOW_GRAMS } from "../src/levels.mjs";

const spool = (id, over = {}) => ({
  id, source: "bambu", brand: "Bambu Lab", material: "PLA", productLine: "PLA Basic",
  colourName: "White", hex: "#FFFFFF", weightKg: 1, ...over,
});
const SPOOLS = [
  spool("bambu-white-1"),
  spool("amazon-purple-1", { source: "amazon", brand: "DURAMIC 3D", productLine: "PLA+", colourName: "Purple", hex: "#7030A0" }),
  spool("bambu-black-1", { colourName: "Black", hex: "#000000" }),
  spool("bambu-black-2", { colourName: "Black", hex: "#000000" }),
  spool("bambu-black-3", { colourName: "Black", hex: "#000000" }),
  spool("amazon-pla-glow-in-the-dark-bundle-green-purple-orange-red-1", { source: "amazon", brand: "TRONXY" }),
];

let clock = 0;
const at = () => new Date(Date.UTC(2026, 10, 22, 10, clock++)).toISOString();
const ev = (type, fields) => ({ type, at: at(), ...fields });
const levelOf = (events, id = "fil-0001") => computeLevels(events, SPOOLS).find((l) => l.trackId === id);

describe("statedNetGrams", () => {
  it("is the spool weight, with the TRONXY 4 x 250 g bundle as one 250 g spool", () => {
    expect(statedNetGrams(SPOOLS[0])).toBe(1000);
    expect(statedNetGrams(SPOOLS[5])).toBe(250);
    expect(statedNetGrams(spool("pva", { weightKg: 0.5 }))).toBe(500);
  });
  it("keeps the low threshold at 200 g", () => expect(LOW_GRAMS).toBe(200));
});

describe("starting levels", () => {
  it("takes an RFID spool's level from remain % times its stated weight", () => {
    const events = [
      ev("track", { trackId: "fil-0001", shelfId: "bambu-white-1", trayUuid: "U1", start: "unknown" }),
      ev("load", { trackId: "fil-0001", slot: "A1" }),
      ev("rfid", { slot: "A1", trayUuid: "U1", remain: 40 }),
    ];
    expect(levelOf(events)).toMatchObject({ grams: 400, confidence: "estimated", slot: "A1" });
  });

  it("leaves a partly used non-RFID spool unknown until a guess", () => {
    const events = [
      ev("track", { trackId: "fil-0001", shelfId: "amazon-purple-1", start: "unknown" }),
      ev("load", { trackId: "fil-0001", slot: "A3" }),
    ];
    expect(levelOf(events)).toMatchObject({ grams: null, confidence: "unknown", slot: "A3" });
  });

  it("starts a freshly opened spool at its stated weight, estimated", () => {
    const events = [ev("track", { trackId: "fil-0001", shelfId: "bambu-white-1" })];
    expect(levelOf(events)).toMatchObject({ grams: 1000, confidence: "estimated" });
  });
});

describe("guess and weigh", () => {
  it("a guess gives an estimate and a weigh-in overrides it as counted", () => {
    const events = [
      ev("track", { trackId: "fil-0001", shelfId: "amazon-purple-1", start: "unknown" }),
      ev("guess", { trackId: "fil-0001", grams: 500 }),
    ];
    expect(levelOf(events)).toMatchObject({ grams: 500, confidence: "estimated" });
    events.push(ev("weigh", { trackId: "fil-0001", gross: 812, tare: 250 }));
    expect(levelOf(events)).toMatchObject({ grams: 562, confidence: "counted" });
    expect(levelOf(events).lastWeighed).toBe(events[2].at);
  });

  it("does not let an RFID reading overwrite a weigh-in", () => {
    const events = [
      ev("track", { trackId: "fil-0001", shelfId: "bambu-white-1", trayUuid: "U1" }),
      ev("load", { trackId: "fil-0001", slot: "A1" }),
      ev("weigh", { trackId: "fil-0001", gross: 900, tare: 250 }),
      ev("rfid", { slot: "A1", trayUuid: "U1", remain: 90 }),
    ];
    expect(levelOf(events)).toMatchObject({ grams: 650, confidence: "counted" });
  });
});

describe("prints", () => {
  const base = () => [
    ev("track", { trackId: "fil-0001", shelfId: "bambu-white-1" }),
    ev("weigh", { trackId: "fil-0001", gross: 1250, tare: 250 }),
  ];

  it("charges a finished print to the spool loaded in that slot", () => {
    const events = base();
    events.push(ev("print", { started: at(), outcome: "finished", progress: 100, grams: { A1: 30.5 } }));
    events.push(ev("load", { trackId: "fil-0001", slot: "A1" }));
    events.push(ev("print", { started: at(), outcome: "finished", progress: 100, grams: { A1: 30.5 } }));
    expect(levelOf(events)).toMatchObject({ grams: 969.5, confidence: "counted", sincePrints: 1 });
  });

  it("charges a cancelled print by its progress and marks the level estimated", () => {
    const events = base();
    events.push(ev("load", { trackId: "fil-0001", slot: "B4" }));
    events.push(ev("print", { started: at(), outcome: "cancelled", progress: 40, grams: { B4: 100 } }));
    expect(levelOf(events)).toMatchObject({ grams: 960, confidence: "estimated" });
  });

  it("charges nobody for an external-spool print with nothing loaded on ext", () => {
    const events = base();
    events.push(ev("print", { started: at(), outcome: "finished", progress: 100, grams: { ext: 50 } }));
    expect(levelOf(events).grams).toBe(1000);
  });
});

describe("empty", () => {
  it("sets the level to 0 and back-fills the start from the prints counted on it", () => {
    const events = [
      ev("track", { trackId: "fil-0001", shelfId: "amazon-purple-1", start: "unknown" }),
      ev("load", { trackId: "fil-0001", slot: "A3" }),
      ev("print", { started: at(), outcome: "finished", progress: 100, grams: { A3: 70 } }),
      ev("print", { started: at(), outcome: "finished", progress: 100, grams: { A3: 50 } }),
      ev("empty", { slot: "A3" }),
    ];
    expect(levelOf(events)).toMatchObject({ grams: 0, confidence: "counted", slot: null, startGrams: 120 });
  });
});

describe("slots", () => {
  it("follows an RFID spool to a new slot without a load event", () => {
    const events = [
      ev("track", { trackId: "fil-0003", shelfId: "bambu-white-1", trayUuid: "U" }),
      ev("load", { trackId: "fil-0003", slot: "A1" }),
      ev("rfid", { slot: "B2", trayUuid: "U", remain: 80 }),
    ];
    const levels = computeLevels(events, SPOOLS);
    expect(levels.find((l) => l.trackId === "fil-0003").slot).toBe("B2");
    expect(levels.filter((l) => l.slot === "A1")).toHaveLength(0);
  });

  it("loading a spool into an occupied slot takes the old one out", () => {
    const events = [
      ev("track", { trackId: "fil-0001", shelfId: "bambu-white-1" }),
      ev("track", { trackId: "fil-0002", shelfId: "bambu-black-1" }),
      ev("load", { trackId: "fil-0001", slot: "A1" }),
      ev("load", { trackId: "fil-0002", slot: "A1" }),
    ];
    expect(levelOf(events, "fil-0001").slot).toBeNull();
    expect(levelOf(events, "fil-0002").slot).toBe("A1");
  });
});

describe("unopenedCounts", () => {
  it("counts shelf spools of a line and colour that are not tracked yet", () => {
    const events = [ev("track", { trackId: "fil-0001", shelfId: "bambu-black-2" })];
    const black = unopenedCounts(events, SPOOLS).find((u) => u.colour === "Black");
    expect(black).toMatchObject({ line: "PLA Basic", material: "PLA", count: 2 });
  });
});
