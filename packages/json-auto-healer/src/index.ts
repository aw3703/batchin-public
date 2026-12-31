/**
 * Zero-Token Deterministic JSON Auto-Healer & Grammar Repair Engine
 *
 * String-aware Pushdown Automaton (PDA) lexer and repair engine for LLM
 * completion outputs cut off by context windows, wrapped in markdown
 * fences/prose, or containing syntax defects (single quotes, bare keys,
 * missing/trailing commas, unescaped value quotes).
 *
 * Runs offline in linear time with zero ReDoS-prone regexes over string contents.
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

type ExpectState = "VALUE" | "KEY_OR_CLOSE" | "COLON" | "COMMA_OR_CLOSE";

/**
 * 1. Strip Markdown code fences and conversational preamble/postscript (linear-time)
 */
export function stripMarkdownAndPreamble(raw: string): { cleaned: string; strippedProse: boolean } {
  let text = String(raw ?? "").trim();
  let strippedProse = false;

  const openFenceIdx = text.indexOf("```");
  if (openFenceIdx !== -1) {
    let bodyStart = openFenceIdx + 3;
    // Skip optional language tag on fence opening line (e.g. ```json\n or ```JSON\r\n)
    let langEnd = bodyStart;
    while (langEnd < text.length && /[a-zA-Z0-9_-]/.test(text[langEnd])) {
      langEnd += 1;
    }
    if (langEnd > bodyStart) {
      if (langEnd < text.length && (text[langEnd] === "\n" || text[langEnd] === "\r")) {
        bodyStart = langEnd;
      } else if (text.slice(bodyStart, langEnd).toLowerCase() === "json") {
        bodyStart = langEnd;
      }
    }
    const closeFenceIdx = text.indexOf("```", bodyStart);
    if (closeFenceIdx !== -1) {
      text = text.slice(bodyStart, closeFenceIdx).trim();
      strippedProse = true;
    } else {
      // Handle truncated completions where closing fence was cut off even after preamble prose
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

function isWhitespace(ch: string): boolean {
  return ch === " " || ch === "\t" || ch === "\r" || ch === "\n";
}

function isIdentStart(ch: string): boolean {
  return (ch >= "a" && ch <= "z") || (ch >= "A" && ch <= "Z") || ch === "_" || ch === "$";
}

function isIdentContinue(ch: string): boolean {
  return isIdentStart(ch) || (ch >= "0" && ch <= "9") || ch === "-";
}

function peekNextNonWs(text: string, idx: number): { ch: string; pos: number; crossedNewline: boolean } {
  let crossedNewline = false;
  let j = idx;
  while (j < text.length && isWhitespace(text[j])) {
    if (text[j] === "\n") crossedNewline = true;
    j += 1;
  }
  return { ch: j < text.length ? text[j] : "", pos: j, crossedNewline };
}

function looksLikeKeyOrStructuralFollowup(text: string, posAfterQuote: number): boolean {
  const { ch, pos, crossedNewline } = peekNextNonWs(text, posAfterQuote);
  if (!ch) return true;
  if (ch === "," || ch === "}" || ch === "]") return true;
  if (!crossedNewline) return false;
  // Across newline, next line starting a new JSON string, bracket, brace, or bare key confirms value ended
  if (ch === '"' || ch === "'" || ch === "{" || ch === "[") return true;
  if (isIdentStart(ch)) {
    let k = pos;
    while (k < text.length && isIdentContinue(text[k])) k += 1;
    const afterIdent = peekNextNonWs(text, k);
    if (afterIdent.ch === ":") return true;
  }
  return false;
}

function stripTrailingOddBackslashes(buf: string): { result: string; stripped: boolean } {
  let count = 0;
  let idx = buf.length - 1;
  while (idx >= 0 && buf[idx] === "\\") {
    count += 1;
    idx -= 1;
  }
  if (count % 2 === 1) {
    return { result: buf.slice(0, -1), stripped: true };
  }
  return { result: buf, stripped: false };
}

/**
 * 2. String-Aware Deterministic Lexer & PDA Grammar Repair
 */
export function repairJsonSyntax(input: string): { text: string; fixes: string[] } {
  const trimmed = input.trim();
  const fixes = new Set<string>();

  if (!trimmed) {
    return { text: "{}", fixes: ["Empty input defaulted to empty object"] };
  }

  // Fast-path: if already valid strict JSON with no trailing prose, return untouched
  try {
    JSON.parse(trimmed);
    return { text: trimmed, fixes: [] };
  } catch {
    // Proceed with deterministic PDA repair
  }

  const n = trimmed.length;
  const out: string[] = [];
  const stack: Array<"{" | "["> = [];
  let expect: ExpectState = "VALUE";
  let rootStarted = false;
  let rootClosed = false;
  let i = 0;

  const pushCommaIfMissing = () => {
    if (expect === "COMMA_OR_CLOSE" && stack.length > 0) {
      out.push(",");
      fixes.add("Injected missing commas between properties/elements");
      expect = stack[stack.length - 1] === "{" ? "KEY_OR_CLOSE" : "VALUE";
    }
  };

  while (i < n) {
    if (rootClosed) {
      const rest = trimmed.slice(i).trim();
      if (rest.length > 0) {
        fixes.add("Trimmed trailing prose after balanced root JSON");
      }
      break;
    }

    const ch = trimmed[i];

    if (isWhitespace(ch)) {
      out.push(ch);
      i += 1;
      continue;
    }

    // Structural openers & closers (outside strings)
    if (ch === "{" || ch === "[") {
      if (expect === "COLON") {
        out.push(": ");
        fixes.add("Injected missing colon between object key and value");
      } else {
        pushCommaIfMissing();
      }
      out.push(ch);
      stack.push(ch);
      rootStarted = true;
      expect = ch === "{" ? "KEY_OR_CLOSE" : "VALUE";
      i += 1;
      continue;
    }

    if (ch === "}" || ch === "]") {
      const expectedClose = stack.length > 0 ? (stack[stack.length - 1] === "{" ? "}" : "]") : null;
      // Drop any trailing comma already pushed immediately before this closer
      for (let k = out.length - 1; k >= 0; k -= 1) {
        if (out[k].trim() === "") continue;
        if (out[k] === ",") {
          out[k] = "";
          fixes.add("Removed illegal trailing commas before closing braces/brackets");
        } else if (out[k] === ":" || out[k] === ": ") {
          out.push(" null");
          fixes.add("Injected null value for dangling key colon");
        } else if (expect === "COLON" && stack[stack.length - 1] === "{") {
          out.push(": null");
          fixes.add("Injected null placeholder for key without value");
        }
        break;
      }

      if (expectedClose === ch) {
        stack.pop();
        out.push(ch);
        if (stack.length === 0 && rootStarted) {
          rootClosed = true;
          expect = "COMMA_OR_CLOSE";
        } else {
          expect = "COMMA_OR_CLOSE";
        }
      } else if (expectedClose !== null) {
        // Mismatched closer (ignore stray token so EOF stack closes accurately)
        fixes.add(`Ignored mismatched closing delimiter '${ch}'`);
      }
      i += 1;
      continue;
    }

    if (ch === ":") {
      if (expect === "COLON" || (stack.length > 0 && stack[stack.length - 1] === "{")) {
        out.push(":");
        expect = "VALUE";
      }
      i += 1;
      continue;
    }

    if (ch === ",") {
      if (expect === "COMMA_OR_CLOSE" && stack.length > 0) {
        out.push(",");
        expect = stack[stack.length - 1] === "{" ? "KEY_OR_CLOSE" : "VALUE";
      } else {
        fixes.add("Removed redundant comma");
      }
      i += 1;
      continue;
    }

    // Quoted strings (double or single quote, outside existing strings)
    if (ch === '"' || ch === "'") {
      if (expect === "COLON") {
        out.push(": ");
        fixes.add("Injected missing colon between object key and value");
        expect = "VALUE";
      } else {
        pushCommaIfMissing();
      }

      const quoteChar = ch;
      const inObjectKeyPos = stack.length > 0 && stack[stack.length - 1] === "{" && expect === "KEY_OR_CLOSE";
      const isValuePos = !inObjectKeyPos;

      if (quoteChar === "'") {
        fixes.add(
          inObjectKeyPos
            ? "Converted single-quoted keys to standard double quotes"
            : "Normalized single-quoted string values to double quotes"
        );
      }

      let strBuf = '"';
      i += 1;
      let closed = false;

      while (i < n) {
        const c = trimmed[i];
        if (c === "\\") {
          if (i + 1 >= n) {
            fixes.add("Dropped dangling escape backslash before EOF");
            i += 1;
            break;
          }
          const nextC = trimmed[i + 1];
          if (quoteChar === "'" && nextC === "'") {
            strBuf += "'";
          } else {
            strBuf += "\\" + nextC;
          }
          i += 2;
          continue;
        }
        if (c === quoteChar) {
          if (quoteChar === '"' && isValuePos && !looksLikeKeyOrStructuralFollowup(trimmed, i + 1)) {
            strBuf += '\\"';
            fixes.add("Escaped illegal internal double-quotes inside string values");
            i += 1;
            continue;
          }
          strBuf += '"';
          i += 1;
          closed = true;
          break;
        }
        if (quoteChar === "'" && c === '"') {
          strBuf += '\\"';
          i += 1;
          continue;
        }
        if (c === "\n") {
          strBuf += "\\n";
          i += 1;
          continue;
        }
        if (c === "\r") {
          strBuf += "\\r";
          i += 1;
          continue;
        }
        if (c === "\t") {
          strBuf += "\\t";
          i += 1;
          continue;
        }
        strBuf += c;
        i += 1;
      }

      if (!closed) {
        const cleaned = stripTrailingOddBackslashes(strBuf);
        if (cleaned.stripped) {
          fixes.add("Dropped dangling escape backslash before EOF");
        }
        strBuf = cleaned.result + '"';
        fixes.add("Auto-closed unterminated string literal at EOF");
      }

      out.push(strBuf);
      if (inObjectKeyPos) {
        expect = "COLON";
      } else {
        expect = "COMMA_OR_CLOSE";
      }
      continue;
    }

    // Numbers (outside strings)
    if (ch === "-" || (ch >= "0" && ch <= "9")) {
      if (expect === "COLON") {
        out.push(": ");
        fixes.add("Injected missing colon before numeric value");
      } else {
        pushCommaIfMissing();
      }
      const start = i;
      i += 1;
      while (i < n && /[0-9eE.+\-]/.test(trimmed[i])) {
        i += 1;
      }
      let numToken = trimmed.slice(start, i);
      // Guard incomplete truncated trailing exponents/dots/signs
      while (numToken.length > 0 && (numToken.endsWith(".") || numToken.endsWith("e") || numToken.endsWith("E") || numToken.endsWith("+") || numToken.endsWith("-"))) {
        numToken = numToken.slice(0, -1);
      }
      if (!numToken) numToken = "0";
      out.push(numToken);
      expect = "COMMA_OR_CLOSE";
      continue;
    }

    // Identifiers / Booleans / null (outside strings)
    if (isIdentStart(ch)) {
      const start = i;
      while (i < n && isIdentContinue(trimmed[i])) {
        i += 1;
      }
      const word = trimmed.slice(start, i);
      const after = peekNextNonWs(trimmed, i);

      // Bare unquoted object key (e.g. { status: "ok" } or after missing comma on new line)
      if (after.ch === ":" && stack.length > 0 && stack[stack.length - 1] === "{") {
        pushCommaIfMissing();
        out.push(`"${word}"`);
        fixes.add("Quoted bare unquoted identifier keys");
        expect = "COLON";
        continue;
      }

      // Standard JSON keywords (or truncated keyword prefixes at EOF)
      if (word === "true" || word === "false" || word === "null") {
        if (expect === "COLON") {
          out.push(": ");
        } else {
          pushCommaIfMissing();
        }
        out.push(word);
        expect = "COMMA_OR_CLOSE";
        continue;
      }

      if (i >= n) {
        if ("true".startsWith(word)) {
          out.push("true");
          fixes.add("Completed truncated boolean literal 'true'");
          expect = "COMMA_OR_CLOSE";
          continue;
        }
        if ("false".startsWith(word)) {
          out.push("false");
          fixes.add("Completed truncated boolean literal 'false'");
          expect = "COMMA_OR_CLOSE";
          continue;
        }
        if ("null".startsWith(word)) {
          out.push("null");
          fixes.add("Completed truncated literal 'null'");
          expect = "COMMA_OR_CLOSE";
          continue;
        }
      }

      // Fallback unquoted bare identifier inside object/value
      if (expect === "KEY_OR_CLOSE" && stack.length > 0 && stack[stack.length - 1] === "{") {
        out.push(`"${word}"`);
        fixes.add("Quoted truncated bare key identifier");
        expect = "COLON";
      } else {
        if (expect === "COLON") out.push(": ");
        else pushCommaIfMissing();
        out.push(JSON.stringify(word));
        fixes.add(`Quoted bare string token '${word}'`);
        expect = "COMMA_OR_CLOSE";
      }
      continue;
    }

    // Any other unrecognized character outside strings: skip
    i += 1;
  }

  // EOF structural completion
  let assembled = out.join("");
  // Remove trailing comma left right before EOF
  for (let k = assembled.length - 1; k >= 0; k -= 1) {
    if (isWhitespace(assembled[k])) continue;
    if (assembled[k] === ",") {
      assembled = assembled.slice(0, k);
      fixes.add("Removed trailing comma at EOF");
    }
    break;
  }

  if (stack.length > 0 && stack[stack.length - 1] === "{") {
    if (expect === "COLON") {
      assembled += ": null";
      fixes.add("Injected null placeholder for cut-off key string");
    } else if (assembled.trimEnd().endsWith(":")) {
      assembled = assembled.trimEnd() + " null";
      fixes.add("Injected null value for dangling key colon");
    }
  } else if (assembled.trimEnd().endsWith(":")) {
    assembled = assembled.trimEnd() + " null";
    fixes.add("Injected null value for dangling key colon");
  }

  while (stack.length > 0) {
    const openChar = stack.pop();
    if (openChar === "{") {
      assembled += "}";
      fixes.add("Auto-closed unterminated object brace '}'");
    } else if (openChar === "[") {
      assembled += "]";
      fixes.add("Auto-closed unterminated array bracket ']'");
    }
  }

  return { text: assembled, fixes: [...fixes] };
}

function defaultForSchemaType(propDef?: JsonSchemaProperty): unknown {
  if (propDef?.default !== undefined) {
    return propDef.default;
  }
  switch (propDef?.type) {
    case "string":
      return "";
    case "number":
    case "integer":
      return 0;
    case "boolean":
      return false;
    case "array":
      return [];
    case "object":
      return {};
    default:
      return null;
  }
}

/**
 * 3. Validate and patch missing schema fields without mutating non-object values
 */
export function validateAndPatchSchema<T = unknown>(
  parsed: unknown,
  schema?: JsonSchemaDefinition
): { patched: T; valid: boolean; errors: string[]; fixes: string[] } {
  if (!schema) {
    return { patched: parsed as T, valid: true, errors: [], fixes: [] };
  }

  const errors: string[] = [];
  const fixes: string[] = [];

  if (Array.isArray(parsed)) {
    if (schema.type && schema.type !== "array") {
      errors.push(`Expected schema type '${schema.type}', got 'array'`);
      return { patched: parsed as T, valid: false, errors, fixes };
    }
    return { patched: parsed as T, valid: true, errors, fixes };
  }

  if (typeof parsed !== "object" || parsed === null) {
    const actualType = parsed === null ? "null" : typeof parsed;
    if (schema.type && schema.type !== actualType && !(schema.type === "integer" && Number.isInteger(parsed))) {
      errors.push(`Expected schema type '${schema.type}', got '${actualType}'`);
      return { patched: parsed as T, valid: false, errors, fixes };
    }
    return { patched: parsed as T, valid: !schema.required?.length, errors, fixes };
  }

  const patched: Record<string, unknown> = { ...(parsed as Record<string, unknown>) };

  if (Array.isArray(schema.required)) {
    for (const reqKey of schema.required) {
      if (reqKey === "__proto__" || reqKey === "constructor" || reqKey === "prototype") {
        continue;
      }
      if (!(reqKey in patched) || patched[reqKey] === undefined || patched[reqKey] === null) {
        errors.push(`Missing required property: '${reqKey}'`);
        const fallbackValue = defaultForSchemaType(schema.properties?.[reqKey]);
        patched[reqKey] = fallbackValue;
        fixes.push(`Injected default for missing schema key '${reqKey}' (${JSON.stringify(fallbackValue)})`);
      }
    }
  }

  const allRequiredPresent = !Array.isArray(schema.required) ||
    schema.required.every((k) => k === "__proto__" || k === "constructor" || k === "prototype" || k in patched);

  return {
    patched: patched as T,
    valid: allRequiredPresent,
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
    parseOk = false;
    const message = err instanceof Error ? err.message : "SyntaxError";
    appliedFixes.push(`JSON.parse fatal: ${message}`);
  }

  let schemaErrors: string[] = [];
  let schemaValid = parseOk;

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
