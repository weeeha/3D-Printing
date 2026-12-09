#!/usr/bin/env node
/**
 * Send a sliced Bambu project (.gcode.3mf) to the P1S over LAN and start it.
 *
 *   node bin/send.mjs <file.gcode.3mf> --tray A2 --plate-clear [--plate 1] [--status]
 *
 * --status       only print the printer state and exit.
 * --tray A2      AMS slot to print from (A1..B4); read `node bin/levels.mjs ams` first.
 * --plate-clear  a person has looked at the plate and it is empty. Required: the printer
 *                cannot see a finished part still sitting on the bed.
 *
 * Refuses while a job is RUNNING/PREPARE/PAUSE. Upload: implicit FTPS (port 990, user bblp),
 * via curl with the credentials passed on stdin. Start: MQTT `project_file`.
 * Serial, IP and access code are never printed.
 *
 * 2026-12-09, firmware 01.10.00.00: the upload works, but the printer ignores project_file
 * from this client (no reply, stays FINISH) with both ftp:/// and file:///sdcard/ urls.
 * Bambu's 2025 authorization firmware drops third-party control commands unless the printer is
 * in LAN-only mode with Developer mode on. Until then: upload here, start from Bambu Studio.
 */
import { spawnSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import mqtt from "mqtt";
import { loadPrinterEnv, makeMask } from "../src/ams.mjs";

const args = process.argv.slice(2);
const flag = (n) => args.includes(n);
const opt = (n, d) => (args.includes(n) ? args[args.indexOf(n) + 1] : d);
const env = loadPrinterEnv();
const mask = makeMask(env);
const BUSY = new Set(["RUNNING", "PREPARE", "PAUSE", "SLICING"]);

function connect() {
  return mqtt.connect(`mqtts://${env.PRINTER_HOST}:8883`, {
    username: "bblp", password: env.BAMBU_TOKEN, rejectUnauthorized: false, connectTimeout: 10000,
  });
}

/** Resolve with the first report that passes `want`, or null after timeoutMs. */
function waitReport(c, want, timeoutMs) {
  return new Promise((resolve) => {
    const t = setTimeout(() => { c.removeListener("message", on); resolve(null); }, timeoutMs);
    const on = (_topic, buf) => {
      let p; try { p = JSON.parse(buf).print; } catch { return; }
      if (p && want(p)) { clearTimeout(t); c.removeListener("message", on); resolve(p); }
    };
    c.on("message", on);
  });
}

const summary = (p) => ({ state: p.gcode_state, pct: p.mc_percent, left_min: p.mc_remaining_time,
  job: p.subtask_name, bed: Math.round(p.bed_temper), nozzle: Math.round(p.nozzle_temper) });

async function main() {
  const c = connect();
  await new Promise((res, rej) => { c.once("connect", res); c.once("error", rej); });
  const report = `device/${env.BAMBU_SERIAL}/report`, request = `device/${env.BAMBU_SERIAL}/request`;
  c.subscribe(report);
  c.publish(request, JSON.stringify({ pushing: { sequence_id: "0", command: "pushall" } }));
  const now = await waitReport(c, (p) => p.gcode_state !== undefined, 20000);
  if (!now) throw new Error("no status from the printer in 20 s");
  console.log("printer:", JSON.stringify(summary(now)));
  if (flag("--status")) return c.end();

  const file = args.find((a) => a.endsWith(".3mf"));
  if (!file || !fs.existsSync(file)) throw new Error("give a .gcode.3mf file");
  const tray = opt("--tray");
  const m = /^([AB])([1-4])$/.exec(tray || "");
  if (!m) throw new Error("--tray A1..B4 is required");
  if (!flag("--plate-clear")) throw new Error("--plate-clear is required: check the bed is empty first");
  if (BUSY.has(now.gcode_state)) throw new Error(`printer is ${now.gcode_state}; wait for it to finish`);
  const amsIndex = (m[1] === "A" ? 0 : 4) + Number(m[2]) - 1;
  const plate = Number(opt("--plate", "1"));
  const name = path.basename(file).replace(/[^\w.-]/g, "_");

  // 1. upload (credentials on stdin, not argv)
  const up = spawnSync("curl", ["-sS", "--ssl-reqd", "-k", "--ftp-create-dirs", "-T", file,
    `ftps://${env.PRINTER_HOST}:990/${name}`, "-K", "-"],
    { input: `user = "bblp:${env.BAMBU_TOKEN}"\n`, encoding: "utf8", timeout: 600000 });
  if (up.status !== 0) throw new Error("upload failed: " + mask(up.stderr || up.error));
  console.log(`uploaded ${name} (${(fs.statSync(file).size / 1e6).toFixed(1)} MB)`);

  // 2. start (P1 firmware wants file:///sdcard/; it ignores ftp:/// without an error)
  c.on("message", (_t, buf) => {
    try { const p = JSON.parse(buf).print; if (p?.command === "project_file") console.log("printer reply:", mask(JSON.stringify({ result: p.result, reason: p.reason, err: p.err_code }))); } catch {}
  });
  c.publish(request, JSON.stringify({ print: {
    sequence_id: "0", command: "project_file", param: `Metadata/plate_${plate}.gcode`,
    project_id: "0", profile_id: "0", task_id: "0", subtask_id: "0", subtask_name: name,
    url: `file:///sdcard/${name}`, md5: "", timelapse: false, bed_type: "auto", bed_levelling: true,
    flow_cali: false, vibration_cali: false, layer_inspect: false, use_ams: true, ams_mapping: [amsIndex],
  } }));
  const started = await waitReport(c, (p) => BUSY.has(p.gcode_state) && (!p.subtask_name || p.subtask_name === name), 90000);
  console.log(started ? "started: " + JSON.stringify(summary(started)) : "no start seen in 90 s; check the printer screen");
  c.end();
  if (!started) process.exitCode = 2;
}

main().catch((e) => { console.error("send:", mask(e.message)); process.exit(1); });
