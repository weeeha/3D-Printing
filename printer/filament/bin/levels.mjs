#!/usr/bin/env node
import { run } from "../src/cli.mjs";
import { ledgerDir } from "../src/ledger.mjs";
import { loadShelf } from "../src/spools.mjs";
import { runAms, readLiveAms, loadPrinterEnv, makeMask } from "../src/ams.mjs";

const argv = process.argv.slice(2);
let result;
if (argv[0] === "ams") {
  const env = loadPrinterEnv();
  result = await runAms(argv.slice(1), { read: () => readLiveAms(env), mask: makeMask(env) });
} else {
  result = run(argv, { dir: ledgerDir(), spools: loadShelf() });
}
if (result.stdout) console.log(result.stdout);
process.exit(result.code);
