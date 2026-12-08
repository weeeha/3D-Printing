import { describe, it, expect } from "vitest";
import { readFileSync } from "node:fs";
import { parseSliceInfo } from "../../../catalog/scripts/slice-lib.mjs";

const fixture = (name) => readFileSync(new URL(`./fixtures/${name}`, import.meta.url), "utf8");

// Recorded from Nick's printer on 2026-11-22 (spike S1/S2/S3), serials and IP masked.
describe("real printer files", () => {
  it("reads grams per filament from a job the printer kept on its SD card", () => {
    expect(parseSliceInfo(fixture("slice_info_real_m5_nuts.xml"))).toEqual({
      seconds: 664,
      filaments: [{ slot: 1, type: "PLA", hex: "#000000", grams: 0.29 }],
    });
  });

  it("finds remain % and a spool uuid on every AMS tray in an idle report", () => {
    const report = JSON.parse(fixture("reports/p1p-idle-pushall.json")).print;
    const trays = report.ams.ams.flatMap((unit) => unit.tray);
    expect(trays).toHaveLength(8);
    for (const t of trays) {
      expect(t.remain).toBeGreaterThanOrEqual(0);
      expect(t.tray_uuid).toMatch(/^[0-9A-F]{32}$/);
    }
    expect(report.gcode_state).toBe("FINISH");
    expect(report.subtask_name).toBe("m5_nuts.gcode");
  });
});
