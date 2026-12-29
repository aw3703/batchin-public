import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";

import { autoHealJson } from "../dist/index.js";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const fixturePath = path.join(__dirname, "..", "tests", "fixtures", "pathological_json_100.json");

test("autoHealJson repairs all 100 pathological LLM JSON fixtures", () => {
  const cases = JSON.parse(fs.readFileSync(fixturePath, "utf8"));
  assert.equal(cases.length, 100);
  let passed = 0;
  for (const c of cases) {
    const res = autoHealJson(c.raw, c.schema);
    if (res.ok && res.schemaValid) {
      passed += 1;
    }
  }
  assert.equal(passed, 100);
});

test("autoHealJson handles adversarial whitespace without ReDoS", () => {
  const longSpaces = "```json\n" + " ".repeat(20000) + '{"ok": true}' + " ".repeat(20000);
  const res = autoHealJson(longSpaces);
  assert.equal(res.ok, true);
  assert.deepEqual(res.parsed, { ok: true });
  assert.ok(res.latencyMs < 200);
});
