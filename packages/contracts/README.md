# @batchin/contracts

Public Solidity interfaces for **BatchIn VaaS (Verifiable AI as a Service)** receipt registries and Merkle proof verification.

---

## Deployment status

Solidity interfaces in this package are provided for reference and custom deployments; no default hardcoded on-chain registry address is assumed. Always pass an explicit, verified `contractAddress` and verify the active Ed25519 signing keys via `GET https://api.batchin.tech/v1/vaas/public-key` or [batchin.tech/en/verify](https://batchin.tech/en/verify).

| Network | Contract | Status | Verification |
| :--- | :--- | :--- | :--- |
| **Base L2** | `BatchInVaaSRegistry` | Configured per deployment | Pass `contractAddress` explicitly |
| **Base L2** | `BatchInEnterpriseTreasury` | Experimental interface | Requires enterprise settlement contract |

---

## Contract Interfaces

### 1. `BatchInVaaSRegistry.sol`
- Anchors periodic Merkle roots of AI inference receipts onto Base L2.
- Stores Ed25519 signer attestations and PCR0 enclave measurements.
- Verifies Merkle inclusion proofs on-chain for zero-knowledge or optimistic dispute resolution.

### 2. `IERC8004.sol`
- Proposed Ethereum standard interface for verifiable AI inference attribution.

### 3. `BatchInEnterpriseTreasury.sol`
- Treasury and settlement interfaces are experimental and must not be treated as a live payment rail without verifier, entitlement, ledger, refund, and reconciliation evidence.

---

## Integration

Use Foundry or Hardhat:

```solidity
import { IBatchInVaaSRegistry } from "@batchin/contracts/src/BatchInVaaSRegistry.sol";

contract MyAuditor {
    IBatchInVaaSRegistry public registry;

    constructor(address _registry) {
        registry = IBatchInVaaSRegistry(_registry);
    }

    function verifyInference(bytes32 leaf, bytes32[] calldata proof, bytes32 root) external view returns (bool) {
        return registry.verifyMerkleProof(leaf, proof, root);
    }
}
```
