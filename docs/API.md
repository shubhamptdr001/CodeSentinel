# API Contract — CodeSentinel

> Phase 1 baseline. Update whenever endpoint contracts change.

## Base URL

Development: `http://127.0.0.1:8000`
Frontend proxy: all `/api/*` requests are proxied through Vite dev server.

## Endpoints

### GET /api/v1/health

**Purpose:** Service liveness check.

**Authentication:** None.

**Response 200:**
```json
{
  "status": "ok",
  "service": "CodeSentinel",
  "version": "0.1.0",
  "timestamp": "2024-01-01T12:00:00+00:00",
  "python_version": "3.13.0"
}
```

---

### POST /api/v1/review *(Phase 5)*

**Purpose:** Submit source code for review.

**Request body:**
```json
{
  "source_code": "string (required, max MAX_SOURCE_BYTES)",
  "language": "python | cpp | java | javascript | null",
  "filename": "string | null"
}
```

**Response 200:**
```json
{
  "review_id": "uuid",
  "language": "python",
  "detection_status": "explicit | detected | ambiguous",
  "detection_confidence": 0.95,
  "status": "complete | partial | failed",
  "summary": "string",
  "statistics": {
    "total": 5,
    "critical": 0,
    "high": 1,
    "medium": 2,
    "low": 2,
    "info": 0
  },
  "findings": [...],
  "analyzer_status": {
    "static": "ok | unavailable | timeout | error",
    "ai": "ok | unavailable | timeout | error"
  },
  "created_at": "2024-01-01T12:00:00+00:00"
}
```

---

### GET /api/v1/reviews *(Phase 5)*

Returns paginated list of past reviews.

---

### GET /api/v1/reviews/{review_id} *(Phase 5)*

Returns a single review by ID.

---

## Standard Finding Schema

```json
{
  "title": "string",
  "severity": "CRITICAL | HIGH | MEDIUM | LOW | INFO",
  "category": "BUG | SECURITY | PERFORMANCE | QUALITY | MAINTAINABILITY",
  "line": 42,
  "source": "STATIC_ANALYSIS | AI_ANALYSIS",
  "description": "string",
  "suggestion": "string",
  "suggested_code": "string | null"
}
```

## Error responses

```json
{
  "detail": "string"
}
```

| HTTP status | Meaning |
|---|---|
| 400 | Validation error (bad input) |
| 413 | Source code too large |
| 422 | Pydantic schema validation failure |
| 500 | Internal server error |
| 503 | Analyzer or AI unavailable |
