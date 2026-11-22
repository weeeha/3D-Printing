#!/usr/bin/env node
import { run } from "../src/cli.mjs";
import { ledgerDir } from "../src/ledger.mjs";
import { loadShelf } from "../src/spools.mjs";

const { stdout, code } = run(process.argv.slice(2), { dir: ledgerDir(), spools: loadShelf() });
if (stdout) console.log(stdout);
process.exit(code);
