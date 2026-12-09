/**
 * `levels ams`: what the printer says is loaded right now. Connects to the
 * printer's local MQTT, asks for a full report (`pushall`), takes the first one
 * that carries `print.ams`, and disconnects: P1 printers allow only a few
 * clients at once. Serial, IP and access code are never printed.
 */
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import mqtt from "mqtt";

export const PRINTER_ENV = path.join(os.homedir(), ".config/bambu/printer.env");

export function loadPrinterEnv(file = PRINTER_ENV) {
  const env = {};
  for (const line of fs.readFileSync(file, "utf8").split("\n")) {
    const m = line.match(/^([A-Z_]+)=(.*)$/);
    if (m) env[m[1]] = m[2];
  }
  if (!env.PRINTER_HOST || !env.BAMBU_TOKEN || !env.BAMBU_SERIAL) throw new Error(`${file} incomplete`);
  return env;
}

/** Replaces serial, IP and access code with placeholders. */
export const makeMask = (env) => (s) =>
  String(s).split(env.BAMBU_SERIAL).join("SERIAL").split(env.PRINTER_HOST).join("PRINTER_IP").split(env.BAMBU_TOKEN).join("TOKEN");

function row(slot, unit, t) {
  const empty = !t?.tray_type;
  const color = empty ? null : t.tray_color ?? null;
  const remain = empty || typeof t.remain !== "number" || t.remain < 0 ? null : t.remain;
  return {
    slot, unit, tray: Number(t?.id),
    empty, type: empty ? null : t.tray_type, color,
    hex: color ? `#${color.slice(0, 6).toUpperCase()}` : null,
    subBrand: empty ? null : t.tray_sub_brands || null,
    remain,
  };
}

/** One row per AMS slot (A1..B4) and the external spool (ext), from a report; null when it has no `print.ams`. */
export function parseAms(report) {
  const p = report?.print;
  if (!p?.ams?.ams) return null;
  const rows = [];
  for (const unit of p.ams.ams) {
    const u = Number(unit.id);
    for (const t of unit.tray ?? []) rows.push(row(`${String.fromCharCode(65 + u)}${Number(t.id) + 1}`, u, t));
  }
  if (p.vt_tray) rows.push(row("ext", null, p.vt_tray));
  return rows;
}

export function formatAms(rows) {
  return rows.map((r) => {
    if (r.empty) return `${r.slot.padEnd(4)}empty`;
    const remain = r.remain === null ? "unknown" : `${r.remain}%`;
    return [r.slot.padEnd(3), (r.type ?? "").padEnd(6), (r.hex ?? "").padEnd(7), (r.subBrand ?? "-").padEnd(16), remain].join(" ");
  }).join("\n");
}

/** Resolves with the first report that carries `print.ams`. Always disconnects. */
export function readLiveAms(env, { timeoutMs = 15000 } = {}) {
  return new Promise((resolve, reject) => {
    const c = mqtt.connect(`mqtts://${env.PRINTER_HOST}:8883`, {
      username: "bblp", password: env.BAMBU_TOKEN, rejectUnauthorized: false,
      connectTimeout: 10000, reconnectPeriod: 0,
    });
    let done = false;
    const finish = (err, value) => {
      if (done) return;
      done = true;
      clearTimeout(timer);
      c.end(true);
      err ? reject(err) : resolve(value);
    };
    const timer = setTimeout(() => finish(new Error(`no AMS report within ${timeoutMs / 1000} s`)), timeoutMs);
    c.on("connect", () => {
      c.subscribe(`device/${env.BAMBU_SERIAL}/report`, (err) => {
        if (err) return finish(err);
        c.publish(`device/${env.BAMBU_SERIAL}/request`, JSON.stringify({ pushing: { sequence_id: "1", command: "pushall" } }));
      });
    });
    c.on("message", (_topic, buf) => {
      let report;
      try { report = JSON.parse(buf.toString()); } catch { return; }
      if (report?.print?.ams?.ams) finish(null, report);
    });
    c.on("error", (e) => finish(e));
    c.on("close", () => finish(new Error("connection closed before an AMS report arrived")));
  });
}

/** `levels ams [--json]`. `read` returns a raw report; tests pass a fixture. */
export async function runAms(argv, { read, mask = (s) => String(s) }) {
  const json = argv.includes("--json");
  let rows;
  try {
    rows = parseAms(await read());
  } catch (err) {
    return { stdout: `could not read the AMS: ${mask(err.message)}`, code: 1 };
  }
  if (!rows) return { stdout: "the printer report has no AMS data", code: 1 };
  return { stdout: json ? JSON.stringify(rows, null, 2) : formatAms(rows), code: 0 };
}
