---
title: API Integrations
parent: Developing
nav_order: 6
---

# API Integrations

`bullwheel/api_integrations/` contains a base class for connecting to other companies' REST APIs.
**No integration is live yet**: `ExampleAPIClient`, and `SidelineAPIClient` in `bullwheel/sideline_swap/`,
are placeholders without authentication.

## Adding an integration

1. Copy `api_integrations/example_client.py` and rename the class.
2. Return the login headers from `get_authentication_headers()`.
3. Add a method for each endpoint.
4. Return the new class from `APIIntegrationSettings.get_client()`.

```python
class AcmeAPIClient(BaseAPIClient):
	def get_authentication_headers(self):
		api_key = frappe.get_single("API Integration Settings").get_password("api_key")
		return {"Authorization": f"Bearer {api_key}"}

	def list_products(self, page=1):
		return self.get("/products", params={"page": page})


with AcmeAPIClient(base_url="https://api.example.com/v1") as client:
	products = client.list_products()
```

**API Integration Settings** holds the base URL, timeout, an encrypted API key and an *Enabled* switch. For
OAuth 2, use Frappe's *Connected App* instead of the key.

## What `BaseAPIClient` does

- `get`, `post`, `put`, `patch` and `delete` return the decoded JSON, or `None` for an empty response.
- Requests time out after 30 seconds by default.
- When the API answers "too many requests" (429), the client waits and tries again, up to 3 times. It
  follows the API's `Retry-After` value, up to 60 seconds.
- Failures are written to Frappe's Error Log and raised as one of the exceptions below.
- `log_requests=True` records each successful request as an *Integration Request*. This **commits the
  current transaction**.

| Exception | Raised when |
|---|---|
| `APIConnectionError` | The API cannot be reached, or times out |
| `APIResponseError` | The API returns an error. Has `status_code` and `response_body` |
| `APIRateLimitError` | It still answers 429 after every retry. A kind of `APIResponseError` |

All inherit from `APIClientError`.

Because of the waits and retries, call slow APIs from a background job (`frappe.enqueue`).

## Tests

The tests use a fake HTTP session, and so should yours:

```bash
bench --site <site> run-tests --app bullwheel --module bullwheel.api_integrations.test_api_client
```
