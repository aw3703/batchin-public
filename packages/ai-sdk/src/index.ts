/**
 * @batchin/ai-sdk
 * Vercel AI SDK provider adapter for BatchIn's authenticated inference API.
 */

export type BatchInModelId =
  | "kimi-k3.1-pro"
  | "kimi-k3.2-flash"
  | "glm-5.4"
  | "glm-5.3"
  | "glm-5.3-flash"
  | "deepseek-v4-pro"
  | "deepseek-v4.1-flash"
  | "qwen3.8-max"
  | "qwen3.8-flash"
  | "qwen3.7-text-embedding"
  | "kling-v3"
  | (string & {});

export interface BatchInProviderSettings {
  apiKey?: string;
  baseURL?: string;
  headers?: Record<string, string>;
  fetchImpl?: typeof fetch;
}

export interface BatchInModelSettings {
  temperature?: number;
  maxTokens?: number;
  topP?: number;
  presencePenalty?: number;
  frequencyPenalty?: number;
}

export interface BatchInLanguageModel {
  readonly specificationVersion: "v1";
  readonly provider: string;
  readonly modelId: string;
  readonly defaultObjectGenerationMode?: "json" | "tool";
  doGenerate(options: any): Promise<any>;
  doStream(options: any): Promise<any>;
}

interface OpenAIMessage {
  role: string;
  content: string | Array<Record<string, unknown>>;
  tool_call_id?: string;
  tool_calls?: Array<Record<string, unknown>>;
}

function serializePromptParts(parts: unknown[]): { textParts: string[]; toolCalls: Array<Record<string, unknown>>; toolResults: OpenAIMessage[] } {
  const textParts: string[] = [];
  const toolCalls: Array<Record<string, unknown>> = [];
  const toolResults: OpenAIMessage[] = [];

  for (const part of parts) {
    if (typeof part === "string") {
      textParts.push(part);
      continue;
    }
    if (!part || typeof part !== "object") continue;
    const p = part as Record<string, unknown>;
    if (p.type === "text" && typeof p.text === "string") {
      textParts.push(p.text);
    } else if (p.type === "tool-call") {
      toolCalls.push({
        id: String(p.toolCallId ?? ""),
        type: "function",
        function: {
          name: String(p.toolName ?? ""),
          arguments: typeof p.args === "string" ? p.args : JSON.stringify(p.args ?? {}),
        },
      });
    } else if (p.type === "tool-result") {
      toolResults.push({
        role: "tool",
        tool_call_id: String(p.toolCallId ?? ""),
        content: typeof p.result === "string" ? p.result : JSON.stringify(p.result ?? null),
      });
    }
  }
  return { textParts, toolCalls, toolResults };
}

/**
 * Translate Vercel AI SDK `LanguageModelV1Prompt` (including part arrays and tool parts)
 * or plain string/OpenAI messages into OpenAI Chat Completions `messages`.
 */
export function convertPromptToMessages(prompt: unknown): OpenAIMessage[] {
  if (!prompt) return [];
  if (typeof prompt === "string") {
    return [{ role: "user", content: prompt }];
  }
  if (!Array.isArray(prompt)) {
    return [{ role: "user", content: String(prompt) }];
  }

  const messages: OpenAIMessage[] = [];
  for (const entry of prompt) {
    if (!entry || typeof entry !== "object") continue;
    const msg = entry as Record<string, unknown>;
    const role = String(msg.role ?? "user");
    const content = msg.content;

    if (typeof content === "string") {
      messages.push({ role, content });
      continue;
    }

    if (Array.isArray(content)) {
      const { textParts, toolCalls, toolResults } = serializePromptParts(content);
      if (role === "tool" && toolResults.length > 0) {
        messages.push(...toolResults);
      } else {
        const out: OpenAIMessage = {
          role,
          content: textParts.join("\n"),
        };
        if (toolCalls.length > 0) {
          out.tool_calls = toolCalls;
        }
        messages.push(out);
      }
      continue;
    }

    messages.push({ role, content: content === undefined ? "" : JSON.stringify(content) });
  }
  return messages;
}

function parseSseDataPayload(line: string): string | null {
  const trimmed = line.trim();
  if (!trimmed || trimmed.startsWith(":") || !trimmed.startsWith("data:")) {
    return null;
  }
  const afterPrefix = trimmed.slice(5);
  return afterPrefix.startsWith(" ") ? afterPrefix.slice(1) : afterPrefix;
}

export class BatchInProvider {
  private readonly apiKey: string;
  private readonly baseURL: string;
  private readonly headers: Record<string, string>;
  private readonly fetchImpl: typeof fetch;

  constructor(settings: BatchInProviderSettings = {}) {
    const env = (globalThis as { process?: { env?: Record<string, string | undefined> } }).process?.env;
    this.apiKey = settings.apiKey || env?.BATCHIN_API_KEY || "";
    this.baseURL = (
      settings.baseURL ||
      env?.BATCHIN_API_BASE_URL ||
      env?.BATCHIN_BASE_URL ||
      "https://api.batchin.tech/v1"
    ).replace(/\/$/, "");
    this.headers = settings.headers || {};
    this.fetchImpl = settings.fetchImpl || fetch;
  }

  languageModel(modelId: BatchInModelId, settings: BatchInModelSettings = {}): BatchInLanguageModel {
    const apiKey = this.apiKey;
    const baseURL = this.baseURL;
    const extraHeaders = this.headers;
    const fetcher = this.fetchImpl;

    return {
      specificationVersion: "v1",
      provider: "batchin",
      modelId,
      defaultObjectGenerationMode: "json",

      async doGenerate(options: any) {
        const messages = convertPromptToMessages(options?.prompt);
        const payload = {
          model: modelId,
          messages,
          temperature: settings.temperature ?? options?.temperature,
          max_tokens: settings.maxTokens ?? options?.maxTokens,
          top_p: settings.topP ?? options?.topP,
        };

        const res = await fetcher(`${baseURL}/chat/completions`, {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            ...(apiKey ? { Authorization: `Bearer ${apiKey}` } : {}),
            ...extraHeaders,
          },
          body: JSON.stringify(payload),
        });

        if (!res.ok) {
          const errorText = await res.text();
          throw new Error(`BatchIn API error (${res.status}): ${errorText}`);
        }

        const data = (await res.json()) as any;
        const choice = data.choices?.[0];
        const text = choice?.message?.content || "";
        const vaasRecordId =
          res.headers.get("x-vaas-record-id") ||
          res.headers.get("x-vaas-receipt-id") ||
          data.vaas_record_id ||
          undefined;

        return {
          text,
          finishReason: choice?.finish_reason || "stop",
          usage: {
            promptTokens: data.usage?.prompt_tokens || 0,
            completionTokens: data.usage?.completion_tokens || 0,
          },
          rawCall: { rawPrompt: payload, rawSettings: settings },
          response: {
            id: data.id,
            timestamp: new Date(),
            modelId: data.model || modelId,
            headers: Object.fromEntries(res.headers.entries()),
            vaasReceiptId: vaasRecordId,
            vaasRecordId,
          },
        };
      },

      async doStream(options: any) {
        const messages = convertPromptToMessages(options?.prompt);
        const payload = {
          model: modelId,
          messages,
          stream: true,
          temperature: settings.temperature ?? options?.temperature,
          max_tokens: settings.maxTokens ?? options?.maxTokens,
          top_p: settings.topP ?? options?.topP,
        };

        const res = await fetcher(`${baseURL}/chat/completions`, {
          method: "POST",
          headers: {
            Accept: "text/event-stream",
            "Content-Type": "application/json",
            ...(apiKey ? { Authorization: `Bearer ${apiKey}` } : {}),
            ...extraHeaders,
          },
          body: JSON.stringify(payload),
        });

        if (!res.ok) {
          const errorText = await res.text();
          throw new Error(`BatchIn stream API error (${res.status}): ${errorText}`);
        }

        const body = res.body;
        if (!body) {
          throw new Error("BatchIn stream API returned an empty response body.");
        }

        const decoder = new TextDecoder("utf-8");
        let buffer = "";
        let lastFinishReason = "stop";
        let usage = { promptTokens: 0, completionTokens: 0 };
        let finishedEmitted = false;

        const stream = new ReadableStream({
          async start(controller) {
            const reader = body.getReader();
            const emitLine = (rawLine: string) => {
              const data = parseSseDataPayload(rawLine);
              if (!data) return;
              if (data === "[DONE]") {
                if (!finishedEmitted) {
                  finishedEmitted = true;
                  controller.enqueue({
                    type: "finish",
                    finishReason: lastFinishReason,
                    usage,
                  });
                }
                return;
              }
              try {
                const chunk = JSON.parse(data) as any;
                const choice = chunk.choices?.[0];
                const textDelta = choice?.delta?.content;
                if (typeof textDelta === "string" && textDelta.length > 0) {
                  controller.enqueue({ type: "text-delta", textDelta });
                }
                if (choice?.finish_reason) {
                  lastFinishReason = choice.finish_reason;
                }
                if (chunk.usage) {
                  usage = {
                    promptTokens: chunk.usage.prompt_tokens ?? usage.promptTokens,
                    completionTokens: chunk.usage.completion_tokens ?? usage.completionTokens,
                  };
                }
              } catch {
                // Skip non-JSON keepalive events
              }
            };

            try {
              while (true) {
                const { done, value } = await reader.read();
                if (done) break;
                buffer += decoder.decode(value, { stream: true });
                const lines = buffer.split("\n");
                buffer = lines.pop() ?? "";
                for (const line of lines) {
                  emitLine(line);
                }
              }
              buffer += decoder.decode();
              if (buffer.trim()) {
                for (const line of buffer.split("\n")) {
                  emitLine(line);
                }
              }
              if (!finishedEmitted) {
                controller.enqueue({
                  type: "finish",
                  finishReason: lastFinishReason,
                  usage,
                });
              }
              controller.close();
            } catch (err) {
              controller.error(err);
            } finally {
              reader.releaseLock();
            }
          },
        });

        return {
          stream,
          rawCall: { rawPrompt: payload, rawSettings: settings },
          response: {
            headers: Object.fromEntries(res.headers.entries()),
          },
        };
      },
    };
  }
}

export function createBatchIn(settings?: BatchInProviderSettings) {
  const provider = new BatchInProvider(settings);
  const modelFactory = (modelId: BatchInModelId, modelSettings?: BatchInModelSettings) =>
    provider.languageModel(modelId, modelSettings);

  modelFactory.languageModel = (modelId: BatchInModelId, modelSettings?: BatchInModelSettings) =>
    provider.languageModel(modelId, modelSettings);

  return modelFactory;
}

export const batchin = createBatchIn();
