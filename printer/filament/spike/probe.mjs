#!/usr/bin/env node
// Throwaway spike probe (Task 0). Deleted in Task 7.
//   --listen <sec> [--out <dir>]  MQTT reports, saved with serial and IP masked
//   --ftp-list [path]              list the SD card over FTPS
//   --ftp-get <remote> <local>     download one file
import fs from "node:fs";
import path from "node:path";
import os from "node:os";
import mqtt from "mqtt";
import { Client } from "basic-ftp";

function loadEnv() {
  const f = path.join(os.homedir(), ".config/bambu/printer.env");
  const env = {};
  for (const line of fs.readFileSync(f, "utf8").split("\n")) {
    const m = line.match(/^([A-Z_]+)=(.*)$/);
    if (m) env[m[1]] = m[2];
  }
  if (!env.PRINTER_HOST || !env.BAMBU_TOKEN || !env.BAMBU_SERIAL) throw new Error("printer.env incomplete");
  return env;
}
const env = loadEnv();
const mask = (s) => s.split(env.BAMBU_SERIAL).join("SERIAL").split(env.PRINTER_HOST).join("PRINTER_IP").split(env.BAMBU_TOKEN).join("TOKEN");

const [cmd, a1, a2] = process.argv.slice(2);

if (cmd === "--listen") {
  const secs = Number(a1 || 30);
  const outIdx = process.argv.indexOf("--out");
  const out = outIdx > 0 ? process.argv[outIdx + 1] : null;
  if (out) fs.mkdirSync(out, { recursive: true });
  const c = mqtt.connect(`mqtts://${env.PRINTER_HOST}:8883`, {
    username: "bblp", password: env.BAMBU_TOKEN, rejectUnauthorized: false, connectTimeout: 10000,
  });
  let n = 0, lastState = null;
  c.on("connect", () => {
    console.log("connected");
    c.subscribe(`device/${env.BAMBU_SERIAL}/report`);
    c.publish(`device/${env.BAMBU_SERIAL}/request`, JSON.stringify({ pushing: { sequence_id: "1", command: "pushall" } }));
  });
  c.on("message", (_t, buf) => {
    n++;
    const text = mask(buf.toString());
    if (out) fs.writeFileSync(path.join(out, `${String(n).padStart(4, "0")}.json`), text);
    try {
      const p = JSON.parse(text).print || {};
      const st = p.gcode_state;
      if (st && st !== lastState) { console.log(new Date().toISOString(), "state", st, p.subtask_name ?? "", p.mc_percent ?? ""); lastState = st; }
    } catch {}
  });
  c.on("error", (e) => console.log("error", e.message));
  c.on("close", () => console.log("closed"));
  setTimeout(() => { console.log(`messages: ${n}`); c.end(true); process.exit(0); }, secs * 1000);
} else if (cmd === "--ftp-list" || cmd === "--ftp-get") {
  const ftp = new Client(15000);
  try {
    await ftp.access({ host: env.PRINTER_HOST, port: 990, user: "bblp", password: env.BAMBU_TOKEN, secure: "implicit", secureOptions: { rejectUnauthorized: false } });
    if (cmd === "--ftp-list") {
      for (const f of await ftp.list(a1 || "/")) console.log(f.isDirectory ? "d" : "-", String(f.size).padStart(10), f.modifiedAt?.toISOString?.() ?? f.rawModifiedAt ?? "", f.name);
    } else {
      await ftp.downloadTo(a2, a1);
      console.log("saved", a2, fs.statSync(a2).size, "bytes");
    }
  } catch (e) {
    console.log("ftp error:", mask(String(e.message)));
    process.exitCode = 1;
  } finally { ftp.close(); }
} else {
  console.log("usage: --listen <sec> [--out dir] | --ftp-list [path] | --ftp-get <remote> <local>");
}
