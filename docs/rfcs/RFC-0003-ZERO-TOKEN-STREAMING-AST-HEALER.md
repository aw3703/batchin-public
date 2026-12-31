# RFC-0003: Zero-Token String-Aware PDA JSON Auto-Healer

- **RFC Number**: 0003
- **Title**: Zero-Token String-Aware PDA JSON Auto-Healer Specification
- **Authors**: BatchIn Architecture Working Group (`architect@batchin.tech`)
- **Status**: Implemented / Standard
- **Created**: 2026-04-18
- **Updated**: 2026-12-31

---

## 1. Abstract

LLM tool calls and structured responses frequently break standard JSON parsers due to context-window truncation, markdown code fences, conversational preambles/postscripts, unquoted keys, single-quoted strings, missing commas, trailing commas, or unescaped double quotes inside string values.

This RFC specifies a **single-pass, linear-time, string-aware Pushdown Automaton (PDA) lexer** implemented offline in both TypeScript and Python (`packages/json-auto-healer`). Unlike regex-based postprocessors, token boundaries ensure URLs, colons, single quotes, keywords, and delimiters **inside** JSON string literals remain untouched.

---

## 2. Repair Stages

1. **Linear-Time Fence & Preamble Stripping**:
   Extract fenced code blocks via substring indexing (avoiding catastrophic backtracking), handle truncated fences lacking a closing ```` ``` ````, or slice from the first `{` or `[`.
2. **Valid-JSON Fast Path**:
   Attempt strict `JSON.parse` / `json.loads` first so well-formed payloads pass through unmodified.
3. **String-Aware Lexer & Container Stack**:
   - Track container nesting (`{` / `[`) and parser expectation (`VALUE`, `KEY_OR_CLOSE`, `COLON`, `COMMA_OR_CLOSE`).
   - Preserve contents of `"..."` string literals; normalize `'...'` outside double-quoted strings; escape unescaped inner `"` when lookahead indicates non-structural string continuation; drop odd trailing `\` escape sequences immediately before EOF.
   - Quote bare identifier keys only in object-key position outside strings; inject missing commas between adjacent properties/items; strip trailing commas before closers or EOF.
   - Stop structural emission once the balanced root container closes, discarding trailing conversational postscripts.
   - Synthesize missing `: null` values for cut-off object keys/colons and pop remaining containers in LIFO order.
4. **Schema Validation & Default Injection**:
   Verify container type (`array` vs `object` vs primitive) before applying missing-property defaults to plain objects (`__proto__`, `constructor`, `prototype` explicitly skipped).

---

## 3. Complexity

- **Time Complexity**: $O(N)$ single pass over input length $N$ (with linear fence indexing and zero ReDoS-susceptible backtracking regexes).
- **Space Complexity**: $O(N + D)$ for output tokens and container nesting stack depth $D$.
- **Token Cost**: Zero additional LLM inference calls.
