# API Standards

## 1. General Principles

- Follow RESTful API conventions.
- Use JSON for request and response bodies unless an endpoint requires another format.
- Use consistent naming and response structures across endpoints.
- Use `/api/v1/` as the API version prefix.
- Use plural nouns for collection resources.
- Use HTTP methods according to their intended semantics.
- Never expose internal implementation details through API responses.

## 2. Response Structure

### Success

- Return resource data inside a `data` property.
- Return collection data as an array inside `data`.
- Use HTTP `201 Created` when creating resources.
- Use HTTP `204 No Content` when an operation succeeds without returning data.
- Use consistent pagination metadata for collection endpoints.

### Errors

All API errors must follow this structure:

```json
{
  "error": {
    "code": "ERROR_CODE",
    "message": "Human-readable technical message.",
    "details": {}
  }
}
```

Rules:

- `code` is mandatory and stable.
- `message` is written in English.
- `details` contains optional structured error information.
- Never use `message` as a machine-readable identifier.
- Never expose stack traces, database errors, credentials, or sensitive internal information.
- Use appropriate HTTP status codes.

## 3. Error Codes

- Use uppercase `SCREAMING_SNAKE_CASE`.
- Use descriptive, domain-specific names.
- Keep error codes stable across wording changes.
- Do not reuse one error code for unrelated failure conditions.
- Use `VALIDATION_ERROR` for generic request validation failures.
- Use specific codes for important business rule violations.

Examples:

- `BANK_ACCOUNT_HOLDER_MISMATCH`
- `BANK_ACCOUNT_NOT_FOUND`
- `INSUFFICIENT_BALANCE`
- `ESCROW_ALREADY_RELEASED`
- `IDENTITY_VERIFICATION_REQUIRED`
- `QUEST_ALREADY_COMPLETED`

## 4. HTTP Status Codes

Use appropriate status codes:

- `200`: Successful request.
- `201`: Resource created.
- `202`: Request accepted for asynchronous processing.
- `204`: Successful request without response content.
- `400`: Invalid request.
- `401`: Authentication required.
- `403`: Permission denied.
- `404`: Resource not found.
- `409`: Resource state or business conflict.
- `429`: Rate limit exceeded.
- `500`: Internal server error.
- `502`: Invalid upstream provider response.
- `503`: Service unavailable.

Do not use successful HTTP status codes for failed business operations.

## 5. Request Validation

- Validate all external input on the backend.
- Never trust client-side validation as the only validation layer.
- Return structured field-level errors through `details`.
- Validate ownership and authorization before accessing user-owned resources.
- Use `Decimal` for monetary values.
- Never use floating-point numbers for financial calculations.

## 6. Authentication and Authorization

- Authenticate protected endpoints.
- Enforce object-level ownership checks.
- Never rely on client-supplied user IDs to determine the authenticated actor.
- Keep authorization and business invariants enforced by the backend.

## 7. Pagination and Filtering

- Paginate collection endpoints.
- Use consistent pagination metadata.
- Define reasonable maximum page sizes.
- Validate filter and ordering parameters.
- Avoid exposing unrestricted database ordering or filtering.

## 8. Financial API Requirements

- Use idempotency for operations where duplicate execution could cause financial consequences.
- Perform balance mutations within database transactions.
- Apply appropriate row locking for concurrent financial operations.
- Keep immutable historical snapshots of transaction destinations and amounts.
- Never trust client-supplied balances, fees, or transaction statuses.
- Treat external provider responses as untrusted until verified.
- Support reconciliation for asynchronous provider operations.

## 9. API Documentation

- Keep API schemas synchronized with serializers, views, and actual behavior.
- Document request parameters, response structures, status codes, and error codes.
- Update API documentation and Bruno collections when endpoint contracts change.
- Use synthetic data in all examples.
- Do not document behavior that has not been implemented and verified.

## 10. Versioning

- Use URL-based versioning: `/api/v1/`.
- Avoid breaking existing clients through silent contract changes.
- Introduce a new API version when a breaking change is necessary.
- Prefer backward-compatible additions when possible.
