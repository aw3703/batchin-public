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

test("autoHealJson preserves URLs, quotes, colons, and delimiters inside strings while stripping trailing prose", () => {
  const resProse = autoHealJson(
    '{"url": "https://api.batchin.tech/v1?q=\'hello\'", "note": "Keep true, next_key: 1, }", unquoted: \'v\'\n"x": 2}\n\nHope that helps!'
  );
  assert.equal(resProse.ok, true);
  assert.equal(resProse.parsed.url, "https://api.batchin.tech/v1?q='hello'");
  assert.equal(resProse.parsed.note, "Keep true, next_key: 1, }");
  assert.equal(resProse.parsed.unquoted, "v");
  assert.equal(resProse.parsed.x, 2);

  // Odd trailing backslash before EOF inside unterminated string must not escape synthesized closing quote
  const resBackslash = autoHealJson('{"path": "C:\\\\users\\');
  assert.equal(resBackslash.ok, true);
  assert.equal(resBackslash.parsed.path, "C:\\users");

  // Type mismatch against array must fail schemaValid cleanly without Object.assign([], ...)
  const resArr = autoHealJson("[1, 2, 3]", { type: "object", required: ["id"] });
  assert.equal(resArr.ok, true);
  assert.equal(resArr.schemaValid, false);
  assert.ok(resArr.schemaErrors.length > 0);
});
