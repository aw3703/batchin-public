/**
 * Zero-Token Deterministic JSON Auto-Healer & Grammar Repair Engine
 *
 * Deterministic, sub-millisecond FSM & grammar repair for LLM completion
 * outputs cut off by context windows or wrapped in markdown fences/prose.
 *
 * All fence/delimiter scans use linear-time string indexing to avoid ReDoS.
 */

export interface JsonHealResult<T = unknown> {
  ok: boolean;
  original: string;
  healedText: string;
  parsed: T | null;
  fixes: string[];
  schemaValid: boolean;
  schemaErrors: string[];
  latencyMs: number;
}

export interface JsonSchemaProperty {
  type?: string;
  description?: string;
  default?: unknown;
  items?: unknown;
}

export interface JsonSchemaDefinition {
  type?: string;
  required?: string[];
  properties?: Record<string, JsonSchemaProperty>;
}

/**
 * 1. Strip Markdown code fences and conversational preamble/postscript (linear-time)
 */
export function stripMarkdownAndPreamble(raw: string): { cleaned: string; strippedProse: boolean } {
  let text = String(raw ?? "").trim();
  let strippedProse = false;

  const openFenceIdx = text.indexOf("```");
  if (openFenceIdx !== -1) {
    let bodyStart = openFenceIdx + 3;
    if (text.slice(bodyStart, bodyStart + 4).toLowerCase() === "json") {
      bodyStart += 4;
    }
    const closeFenceIdx = text.indexOf("```", bodyStart);
    if (closeFenceIdx !== -1) {
      text = text.slice(bodyStart, closeFenceIdx).trim();
      strippedProse = true;
    } else if (openFenceIdx === 0) {
      text = text.slice(bodyStart).trim();
      strippedProse = true;
    }
  }

  if (!strippedProse) {
    const firstBrace = text.indexOf("{");
    const firstBracket = text.indexOf("[");
    let startIdx = -1;

    if (firstBrace !== -1 && firstBracket !== -1) {
      startIdx = Math.min(firstBrace, firstBracket);
    } else if (firstBrace !== -1) {
      startIdx = firstBrace;
    } else if (firstBracket !== -1) {
      startIdx = firstBracket;
    }

    if (startIdx > 0) {
      text = text.slice(startIdx).trim();
      strippedProse = true;
    }
  }

  return { cleaned: text, strippedProse };
}

function escapeInternalQuotesInLineValues(text: string): { text: string; changed: boolean } {
  const n = text.length;
  let out = "";
  let changed = false;
  let i = 0;

  while (i < n) {
    const ch = text[i];
    if (ch !== '"') {
      out += ch;
      i += 1;
      continue;
    }

    // Check if this string starts a value (preceded by ':' ignoring whitespace)
    let prev = i - 1;
    while (prev >= 0 && (text[prev] === " " || text[prev] === "\t" || text[prev] === "\r" || text[prev] === "\n")) {
      prev -= 1;
    }
    const isValueString = prev >= 0 && text[prev] === ":";

    out += '"';
    i += 1;
    let escape = false;

    while (i < n) {
      const c = text[i];
      if (escape) {
        out += c;
        escape = false;
        i += 1;
        continue;
      }
      if (c === "\\") {
        out += c;
        escape = true;
        i += 1;
        continue;
      }
      if (c === '"') {
        if (isValueString) {
          let j = i + 1;
          while (j < n && (text[j] === " " || text[j] === "\t" || text[j] === "\r" || text[j] === "\n")) {
            j += 1;
          }
          if (j < n && text[j] !== "," && text[j] !== "}" && text[j] !== "]") {
            out += '\\"';
            changed = true;
            i += 1;
            continue;
          }
        }
        out += '"';
        i += 1;
        break;
      }
      out += c;
      i += 1;
    }
  }

  return { text: out, changed };
}

function trimTrailingChar(text: string, ch: string): string {
  const trimmed = text.trimEnd();
  if (trimmed.endsWith(ch)) {
    return trimmed.slice(0, -ch.length);
  }
  return text;
}

function endsWithQuotedString(text: string): boolean {
  const trimmed = text.trimEnd();
  if (!trimmed.endsWith('"') || trimmed.length < 2) return false;
  const openQuote = trimmed.lastIndexOf('"', trimmed.length - 2);
  return openQuote !== -1 && openQuote < trimmed.length - 1;
}

/**
 * 2. Deterministic Grammar & Syntax Repair (FSM + Bounded Passes)
 */
export function repairJsonSyntax(input: string): { text: string; fixes: string[] } {
  let text = input.trim();
  const fixes: string[] = [];

  if (!text) {
    return { text: "{}", fixes: ["Empty input defaulted to empty object"] };
  }

  // A. Replace single quotes on keys: {'foo': 1} -> {"foo": 1}
  const singleQuoteKeyRegex = /([{,][ \t]*)'([a-zA-Z0-9_.-]+)'[ \t]*:/g;
  if (singleQuoteKeyRegex.test(text)) {
    text = text.replace(singleQuoteKeyRegex, '$1"$2":');
    fixes.push("Converted single-quoted keys to standard double quotes");
  }

  // B. Replace unquoted object keys: { key: "value" } -> { "key": "value" }
  const unquotedKeyRegex = /([{,\n][ \t]*)([a-zA-Z_][a-zA-Z0-9_-]*)[ \t]*:/g;
  if (unquotedKeyRegex.test(text)) {
    text = text.replace(unquotedKeyRegex, '$1"$2":');
    fixes.push("Quoted bare unquoted identifier keys");
  }

  // C. Replace single quoted string values: : 'value' -> : "value"
  const singleQuoteValueRegex = /:[ \t]*'([^']*)'/g;
  if (singleQuoteValueRegex.test(text)) {
    text = text.replace(singleQuoteValueRegex, ': "$1"');
    fixes.push("Normalized single-quoted string values to double quotes");
  }

  // D. Missing commas between lines
  const missingCommaRegex = /(["\d\]}truefalsenull])[ \t]*\n[ \t]*(["{a-zA-Z_])/g;
  if (missingCommaRegex.test(text)) {
    text = text.replace(missingCommaRegex, "$1,\n$2");
    fixes.push("Injected missing commas between line-separated properties");
  }

  // Re-run unquoted keys after newline comma insertion
  if (unquotedKeyRegex.test(text)) {
    text = text.replace(unquotedKeyRegex, '$1"$2":');
  }

  // E. Remove trailing commas before } or ]
  const trailingCommaRegex = /,[ \t\r\n]*([}\]])/g;
  if (trailingCommaRegex.test(text)) {
    text = text.replace(trailingCommaRegex, "$1");
    fixes.push("Removed illegal trailing commas before closing braces/brackets");
  }

  // F. Escape illegal internal unescaped double quotes inside single-line values
  const escapedRes = escapeInternalQuotesInLineValues(text);
  if (escapedRes.changed) {
    text = escapedRes.text;
    fixes.push("Escaped illegal internal double-quotes inside string values");
  }

  // G. Linear FSM pass for context-window truncation
  let inString = false;
  let escapeNext = false;
  const braceStack: string[] = [];
  let lastStructuralChar: string | null = null;

  for (let i = 0; i < text.length; i++) {
    const char = text[i];
    if (escapeNext) {
      escapeNext = false;
      continue;
    }
    if (char === "\\") {
      escapeNext = true;
      continue;
    }
    if (char === '"') {
      inString = !inString;
      continue;
    }
    if (!inString) {
      if (char === "{" || char === "[") {
        braceStack.push(char);
        lastStructuralChar = char;
      } else if (char === ":" || char === ",") {
        lastStructuralChar = char;
      } else if (char === "}") {
        if (braceStack.length > 0 && braceStack[braceStack.length - 1] === "{") {
          braceStack.pop();
        }
        lastStructuralChar = char;
      } else if (char === "]") {
        if (braceStack.length > 0 && braceStack[braceStack.length - 1] === "[") {
          braceStack.pop();
        }
        lastStructuralChar = char;
      }
    }
  }

  if (inString) {
    text += '"';
    fixes.push("Auto-closed unterminated string literal at EOF");
    if (braceStack.length > 0 && braceStack[braceStack.length - 1] === "{" && (lastStructuralChar === "{" || lastStructuralChar === ",")) {
      text += ": null";
      fixes.push("Injected null placeholder for cut-off key without value");
    }
  } else if (braceStack.length > 0 && braceStack[braceStack.length - 1] === "{" && (lastStructuralChar === "{" || lastStructuralChar === ",")) {
    if (endsWithQuotedString(text)) {
      text += ": null";
      fixes.push("Injected null placeholder for cut-off key string");
    }
  }

  // Strip trailing comma or complete dangling key colon (linear-time)
  text = trimTrailingChar(text, ",");
  if (text.trimEnd().endsWith(":")) {
    text = text.trimEnd() + " null";
    fixes.push("Injected null value for dangling key colon");
  }

  while (braceStack.length > 0) {
    const openChar = braceStack.pop();
    if (openChar === "{") {
      text += "}";
      fixes.push("Auto-closed unterminated object brace '}'");
    } else if (openChar === "[") {
      text += "]";
      fixes.push("Auto-closed unterminated array bracket ']'");
    }
  }

  return { text, fixes };
}

/**
 * 3. Validate and patch missing schema fields
 */
export function validateAndPatchSchema<T = unknown>(
  parsed: unknown,
  schema?: JsonSchemaDefinition
): { patched: T; valid: boolean; errors: string[]; fixes: string[] } {
  if (!schema || typeof parsed !== "object" || parsed === null) {
    return { patched: parsed as T, valid: true, errors: [], fixes: [] };
  }

  const errors: string[] = [];
  const fixes: string[] = [];
  const patched: Record<string, unknown> = Array.isArray(parsed)
    ? (Object.assign([], parsed) as unknown as Record<string, unknown>)
    : { ...(parsed as Record<string, unknown>) };

  if (schema.required && Array.isArray(schema.required)) {
    for (const reqKey of schema.required) {
      if (reqKey === "__proto__" || reqKey === "constructor" || reqKey === "prototype") {
        continue;
      }
      if (!(reqKey in patched) || patched[reqKey] === undefined || patched[reqKey] === null) {
        errors.push(`Missing required property: '${reqKey}'`);
        const propDef = schema.properties?.[reqKey];
        let fallbackValue: unknown = null;
        if (propDef?.default !== undefined) {
          fallbackValue = propDef.default;
        } else if (propDef?.type === "string") {
          fallbackValue = "";
        } else if (propDef?.type === "number" || propDef?.type === "integer") {
          fallbackValue = 0;
        } else if (propDef?.type === "boolean") {
          fallbackValue = false;
        } else if (propDef?.type === "array") {
          fallbackValue = [];
        } else if (propDef?.type === "object") {
          fallbackValue = {};
        }

        patched[reqKey] = fallbackValue;
        fixes.push(`Injected default for missing schema key '${reqKey}' (${JSON.stringify(fallbackValue)})`);
      }
    }
  }

  return {
    patched: patched as T,
    valid: true,
    errors,
    fixes,
  };
}

/**
 * Main Public API: Auto-heal any raw LLM completion into valid JSON
 */
export function autoHealJson<T = unknown>(rawInput: string, schema?: JsonSchemaDefinition): JsonHealResult<T> {
  const t0 = typeof performance !== "undefined" ? performance.now() : Date.now();
  const appliedFixes: string[] = [];

  const { cleaned, strippedProse } = stripMarkdownAndPreamble(rawInput);
  if (strippedProse) {
    appliedFixes.push("Stripped conversational prose preamble / markdown fences");
  }

  const { text: syntaxRepaired, fixes: syntaxFixes } = repairJsonSyntax(cleaned);
  appliedFixes.push(...syntaxFixes);

  let parsed: unknown = null;
  let parseOk = false;

  try {
    parsed = JSON.parse(syntaxRepaired);
    parseOk = true;
  } catch (err: unknown) {
    try {
      const trimmed = syntaxRepaired.replace(/,[ \t\r\n]*([}\]])/g, "$1").trim();
      parsed = JSON.parse(trimmed);
      parseOk = true;
      appliedFixes.push("Applied secondary cleanup pass to complete parsing");
    } catch {
      parseOk = false;
      const message = err instanceof Error ? err.message : "SyntaxError";
      appliedFixes.push(`JSON.parse fatal: ${message}`);
    }
  }

  let schemaErrors: string[] = [];
  let schemaValid = true;

  if (parseOk && schema) {
    const schemaResult = validateAndPatchSchema<T>(parsed, schema);
    parsed = schemaResult.patched;
    schemaValid = schemaResult.valid;
    schemaErrors = schemaResult.errors;
    appliedFixes.push(...schemaResult.fixes);
  }

  const t1 = typeof performance !== "undefined" ? performance.now() : Date.now();
  const latencyMs = Number((t1 - t0).toFixed(3));
  const finalHealedText = parseOk ? JSON.stringify(parsed, null, 2) : syntaxRepaired;

  return {
    ok: parseOk,
    original: rawInput,
    healedText: finalHealedText,
    parsed: parsed as T | null,
    fixes: appliedFixes,
    schemaValid,
    schemaErrors,
    latencyMs,
  };
}

export default autoHealJson;
