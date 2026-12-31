import { createHash } from "node:crypto";
import { BatchIn } from "@batchin/sdk";
import { generateEd25519KeyPair, signBundle, verifyBundle } from "@batchin/vaas";

function sha256Prefixed(input: string): string {
  return `sha256:${createHash("sha256").update(input).digest("hex")}`;
}

async function main(): Promise<void> {
  // 1. Offline RFC-0001 VaaS receipt signing & verification (works without an API key)
  const { privateKeyHex, publicKey } = generateEd25519KeyPair();
  const promptText = "Summarize RFC 8032 Ed25519 verification in one sentence.";
  const completionText = "Ed25519 verifies canonical payload signatures offline using the signer public key.";

  const { receipt, evidence } = signBundle({
    recordId: "vaas_quickstart_ts",
    receiptPayload: { model: "deepseek-v4.1-flash", prompt: promptText },
    evidencePayload: {
      record_id: "vaas_quickstart_ts",
      input_hash: sha256Prefixed(promptText),
      output_hash: sha256Prefixed(completionText),
    },
    privateKeyHex,
  });

  const verification = verifyBundle({ receipt, evidence });
  if (!verification.valid) {
    throw new Error(`Offline VaaS verification failed: ${JSON.stringify(verification)}`);
  }
  console.log(`Offline VaaS bundle verified (${publicKey}): valid=${verification.valid}`);

  // 2. Live API call when BATCHIN_API_KEY is configured
  const apiKey = process.env.BATCHIN_API_KEY?.trim();
  if (!apiKey) {
    console.log("BATCHIN_API_KEY not set; skipping live API request.");
    return;
  }

  const client = new BatchIn({ apiKey });
  const models = await client.models.list();
  const modelIds = (models.data ?? []).map((m) => m.id);
  console.log("Available models:", modelIds.slice(0, 5));

  const targetModel = modelIds.includes("deepseek-v4.1-flash") ? "deepseek-v4.1-flash" : modelIds[0];
  if (!targetModel) {
    throw new Error("No models returned by catalog.");
  }

  const completion = await client.chat.completions.create({
    model: targetModel,
    messages: [{ role: "user", content: "Say hello in five words." }],
    max_tokens: 32,
  });
  console.log("Completion:", completion.choices[0]?.message?.content);
}

main().catch((err) => {
  console.error(err);
  process.exitCode = 1;
});
