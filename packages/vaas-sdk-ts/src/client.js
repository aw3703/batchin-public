export class VaasClient {
    baseUrl;
    apiKey;
    fetchImpl;
    constructor(options) {
        this.baseUrl = options.baseUrl.replace(/\/$/, "");
        this.apiKey = options.apiKey;
        this.fetchImpl = options.fetchImpl ?? fetch;
    }
    async get(path) {
        const response = await this.fetchImpl(`${this.baseUrl}${path}`, {
            headers: this.apiKey ? { Authorization: `Bearer ${this.apiKey}` } : undefined
        });
        return response.json();
    }
    async post(path, body) {
        const headers = {
            "Content-Type": "application/json"
        };
        if (this.apiKey) {
            headers.Authorization = `Bearer ${this.apiKey}`;
        }
        const response = await this.fetchImpl(`${this.baseUrl}${path}`, {
            method: "POST",
            headers,
            body: JSON.stringify(body)
        });
        return response.json();
    }
    verifySignature(recordId) {
        return this.get(`/v1/audit/${encodeURIComponent(recordId)}/verify`);
    }
    getAudit(recordId) {
        return this.get(`/v1/audit/${encodeURIComponent(recordId)}`);
    }
    getEvidence(recordId) {
        return this.get(`/v1/audit/${encodeURIComponent(recordId)}/evidence`);
    }
    getReceipt(recordId) {
        return this.get(`/v1/audit/${encodeURIComponent(recordId)}/receipt`);
    }
    getBundle(recordId) {
        return this.get(`/v1/audit/${encodeURIComponent(recordId)}/bundle`);
    }
    verifyBundle(bundle) {
        return this.post(`/v1/audit/verify-bundle`, bundle);
    }
    getChain() {
        return this.get(`/v1/audit/chain/integrity`);
    }
    getPubkeyCurrent() {
        return this.get(`/v1/audit/pubkey/current`);
    }
    getAnchorReadiness() {
        return this.get(`/v1/vaas/anchors/readiness`);
    }
    anchorBase(recordId) {
        return this.post(`/v1/vaas/anchor/base`, { record_id: recordId });
    }
    anchorSolana(recordId) {
        return this.post(`/v1/vaas/anchor/solana`, { record_id: recordId });
    }
    requestTestnetAnchor(chain, network, payload) {
        return this.post(`/v1/vaas/anchors/testnet`, { chain, network, ...payload });
    }
    verifyMerkleProofOnServer(payload) {
        return this.post(`/v1/audit/verify-merkle`, payload);
    }
}
/**
 * Client-side Merkle inclusion proof verification helper.
 */
export function verifyMerkleProof(leafHash, proof, expectedRoot, hashFn) {
    let current = leafHash.toLowerCase().replace(/^0x/, "");
    const root = expectedRoot.toLowerCase().replace(/^0x/, "");
    if (proof.length === 0) {
        return current === root;
    }
    if (hashFn) {
        for (const item of proof) {
            if (typeof item === "string") {
                const sibling = item.toLowerCase().replace(/^0x/, "");
                current = current < sibling ? hashFn(current + sibling) : hashFn(sibling + current);
            }
            else {
                const sibling = item.hash.toLowerCase().replace(/^0x/, "");
                current = item.position === "left" ? hashFn(sibling + current) : hashFn(current + sibling);
            }
        }
        return current.toLowerCase().replace(/^0x/, "") === root;
    }
    // A non-empty proof cannot be verified without the canonical hash function.
    // Returning false avoids treating the presence of a proof as evidence.
    return false;
}
export const BatchInVaaSClient = VaasClient;
/**
 * Lightweight Base L2 on-chain attestation reader (Viem v2 compatible structure)
 */
export async function queryBaseL2Attestation(recordId, options = {}) {
    const contract = (options.contractAddress || "").trim();
    if (!contract) {
        return {
            recordId,
            verified: false,
            contract: "",
            verification: "contract_not_configured",
        };
    }
    const rpcUrl = options.rpcUrl || "https://sepolia.base.org";
    const fetcher = options.fetchImpl || fetch;
    try {
        const res = await fetcher(rpcUrl, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
                jsonrpc: "2.0",
                id: 1,
                method: "eth_getCode",
                params: [contract, "latest"],
            }),
        });
        const data = (await res.json());
        const hasCode = Boolean(data.result && data.result !== "0x");
        return {
            recordId,
            // Bytecode presence proves only that the configured contract is deployed.
            // It cannot prove that this receipt is included without the receipt hash,
            // Merkle proof, root, and a contract call that verifies those values.
            verified: false,
            contract,
            verification: hasCode ? "receipt_not_checked" : "rpc_unavailable",
        };
    }
    catch {
        return {
            recordId,
            verified: false,
            contract,
            verification: "rpc_unavailable",
        };
    }
}
