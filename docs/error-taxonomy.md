# BatchIn API Error Taxonomy

All endpoints use standard JSON error envelopes (`error` or `detail`) and HTTP status codes so agents and retry loops can react deterministically.

| HTTP Status | Category | Cause | Client Action |
| :---: | :--- | :--- | :--- |
| `400` | Invalid Request | Missing required field (`model`, `messages`), invalid parameter range, or unsupported option for the selected route. | Inspect response message and fix request payload before retrying. |
| `401` | Authentication Error | Missing, malformed, or revoked `BATCHIN_API_KEY` (`Authorization: Bearer ...` or `x-api-key`). | Verify `BATCHIN_API_KEY` is configured and active (`AuthenticationError` in Python SDK). |
| `402` | Insufficient Balance | Workspace USD balance is insufficient for the requested route/operation. | Top up workspace balance in Console before retrying. |
| `403` | Entitlement / Access Error | Model or endpoint requires an entitlement not enabled on the current API key. | Check `GET /v1/models` with the same key and select an enabled model. |
| `404` | Not Found / Model Unavailable | Model ID is unknown, disabled, or `record_id` does not exist for this workspace. | Refresh `GET /v1/models` or check the VaaS record ID. |
| `429` | Rate Limit | Request rate or concurrent quota exceeded for workspace/tier. | Respect `Retry-After` if present and retry with exponential backoff (`RateLimitError` in Python SDK). |
| `502` / `503` / `504` | Upstream Transient Error | Upstream model route returned an error, is temporarily degraded, or timed out. | Safe to retry with bounded backoff or fall back via another catalog model. |

## SDK Exception Mapping

- **Python (`batchin`)**:
  - `401` -> `AuthenticationError` (both standard requests and streaming)
  - `429` -> `RateLimitError` (both standard requests and streaming)
  - `4xx / 5xx` -> `BatchInError(message, status_code=..., payload=...)`
- **TypeScript (`@batchin/sdk` & `@batchin/vaas`)**:
  - Non-2xx -> `BatchInError` (`status`, `payload`) or `VaasApiError` (`status`, `body`)
