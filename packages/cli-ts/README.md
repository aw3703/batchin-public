# @batchin/cli

Official command-line interface for the **BatchIn AI Inference Control Plane**.

---

## Installation

Build and run from this monorepo (packages are distributed from GitHub source):

```bash
git clone https://github.com/aw3703/batchin-public.git
cd batchin-public
npm ci && npm run build
node packages/cli-ts/dist/cli.js --help
```

---

## Commands

### 1. List Available Models & Routes

```bash
batchin models
```

### 2. Chat Testing (JSON or Text)

```bash
batchin chat --model deepseek-v4.1-flash "Explain optimistic rollups in one sentence."
batchin chat --model deepseek-v4.1-flash --json "Return OK"
```

### 3. Cryptographic VaaS Receipt Verification (Online or Offline)

```bash
# Hosted verification
batchin verify vaas_98bf12

# Offline RFC 8032 Ed25519 bundle verification (no API key or network required)
batchin verify --receipt receipt.json --evidence evidence.json [--public-key ed25519:pk_...]
```

### 4. Diagnostics & Connectivity Check

```bash
batchin doctor
```

---

## Configuration

```bash
export BATCHIN_API_KEY="your-api-key"
export BATCHIN_API_BASE_URL="https://api.batchin.tech/v1" # optional
```
