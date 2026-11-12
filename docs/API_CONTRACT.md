# API Contract v1.2 — Backend Integration Reference
## Multimedia Database – AI Vision Assistant

**Updated:** 12 November 2026  
**Backend owner:** Student 1  
**Client application / interface owner:** Student 2  
**Backend implementation:** Python FastAPI, PostgreSQL, OpenCV, YOLO11s, EasyOCR  
**Status:** Development draft; implementation-aligned as of the backend source review on 12 November 2026.

> **Purpose:** This document describes what the backend currently provides, the exact HTTP requests and responses clients must use, and the backend features still being developed. It does **not** prescribe a mobile framework, web framework, user-interface design, or client-side implementation technology.
>
> **Availability rule:** Only routes labeled **IMPLEMENTED** are callable today. Routes labeled **PLANNED** are provisional integration proposals, not working API endpoints.

---

## 1. System boundary and completed backend work

The client application is responsible for its user-facing features, obtaining camera images and user questions, presenting results, and calling the backend API. The client may be mobile, web, or another HTTP-capable interface. UI and capture implementation choices are outside the scope of this contract.

**Implemented in the Python backend:**

- FastAPI HTTP application with health, status, session creation/deletion, and JPEG frame-upload endpoints.
- PostgreSQL `sessions` and `frames` storage (SQLite is no longer used by the active backend).
- OpenCV JPEG validation and decoding; YOLO11s object detection; EasyOCR text recognition.
- Local JPEG storage under `backend/data/frames/` with PostgreSQL frame metadata, detected objects (`objects_json` JSONB), OCR text, and timestamps.
- AI model reuse across uploads, with a processing lock to avoid concurrent access to shared models.
- Periodic cleanup of frames older than 30 minutes, scheduled while the FastAPI server is running.
- A **separate local test-video utility** that samples video frames, measures sharpness, compares frames for duplicates, and processes selected frames through YOLO, OCR, and PostgreSQL. **Its frame-selection behavior is not yet active in the live upload endpoint.**
- Automated backend tests and real-media testing. The last reported automated run passed **22 tests**; a real 26-frame video import was also successful. This is not proof that unimplemented routes work or that an external client has been connected.

**Planned, NOT implemented in the HTTP API:** time-based frame retrieval; CLIP embeddings; PostgreSQL **pgvector** semantic search; GPT Vision grounded question answering; question history; frame listing and image retrieval; live-streaming protocol; client authentication; dashboard analytics endpoints. **FAISS is not the current planned vector store.**

---

## 2. Base URL, access, and development connectivity

All API routes use the prefix:

```text
/api/v1
```

The base URL depends on where the client runs and how it reaches the laptop hosting FastAPI. Examples:

```text
http://127.0.0.1:8000                 # Only when client and backend run on the same host
http://<LAPTOP-LAN-IP>:8000           # Other device on an accessible local network
```

The address is **configurable**. `127.0.0.1` on a different device refers to that device itself, **not** the backend laptop. Some development emulators have special host-loopback addresses; use the environment's supported address rather than assuming one universal URL.

For LAN development, run FastAPI on the laptop using:

```powershell
.\.venv\Scripts\python.exe -m uvicorn backend.app.main:app --host 0.0.0.0 --port 8000
```

The laptop firewall must permit connections on the trusted development network if necessary. Do not expose this unauthenticated HTTP service to the public internet.

**Connectivity and API inspection:**

- `GET http://<BACKEND-HOST>:8000/api/v1/health` — simple connectivity check.
- `http://<BACKEND-HOST>:8000/docs` — FastAPI interactive Swagger UI.
- `http://<BACKEND-HOST>:8000/openapi.json` — generated OpenAPI specification of **currently implemented** routes.

**Browser-client note:** Cross-origin browser calls require a CORS policy on the server. **The reviewed `main.py` does not currently configure CORS middleware.** If a client UI is served from a different origin, coordinate the allowed origins with the backend developer before relying on cross-origin requests. Non-browser HTTP clients do not use browser CORS enforcement.

---

## 3. Common data and integration rules

| Topic | Current contract |
|---|---|
| Normal request/response format | JSON, UTF-8, unless an endpoint specifies otherwise |
| JPEG upload | `multipart/form-data`, not JSON; exact form field names matter |
| Timestamps | UTC ISO 8601 strings, e.g. `2026-11-12T10:30:00Z` |
| Accepted session language values | `en`, `fr`, `ar` |
| OCR languages actually loaded | English and French; **Arabic OCR is not implemented** |
| Session ID | Generated string beginning with `session_`; always use the ID returned by the server |
| Frame ID | Integer generated by PostgreSQL |
| Visual memory retention | 30 minutes after database `saved_at`, with cleanup approximately every 60 seconds while FastAPI runs |
| Authentication | **Not implemented.** Session IDs identify data but do not authorize access |
| Encryption | Development HTTP only; no HTTPS configuration in the current backend |
| Client choice | Any client capable of sending HTTP requests according to these specifications |

**Important processing behavior:** Each successful upload is analyzed and stored separately. The API does not currently enforce frame-rate limits, detect duplicates, accept batches, or accept a camera capture timestamp. Client requests should be paced to avoid overwhelming the laptop CPU. The first upload may take longer while YOLO and EasyOCR initialize.

---

## 4. Complete endpoint inventory

| Method | Path | Availability | Purpose |
|---|---|---|---|
| `GET` | `/api/v1/health` | **IMPLEMENTED** | Service health |
| `GET` | `/api/v1/status` | **IMPLEMENTED** | Backend/database status and stored-session count |
| `POST` | `/api/v1/sessions` | **IMPLEMENTED** | Create session |
| `POST` | `/api/v1/frames` | **IMPLEMENTED** | Upload JPEG; run YOLO/OCR; save and return results |
| `DELETE` | `/api/v1/sessions/{session_id}` | **IMPLEMENTED** | Delete session record |
| `POST` | `/api/v1/questions` | **PLANNED** | Ask a grounded visual question |
| `GET` | `/api/v1/questions?session_id=...` | **PLANNED** | Retrieve question history |
| `GET` | `/api/v1/frames?session_id=...` | **PLANNED** | List retained frames, possibly filtered by time |
| `GET` | `/api/v1/frames/{frame_id}/image` | **PLANNED** | Return stored JPEG bytes |
| Streaming / signaling routes | Not defined | **PLANNED** | Future live transport, if required |
| Semantic retrieval API | Not defined | **PLANNED** | CLIP/pgvector search; may be internal to questions endpoint |
| Analytics / dashboard API | Not defined | **PLANNED** | Future measurements if agreed |

**`POST /api/v1/frames` exists; `GET /api/v1/frames` does not exist yet.** Do not assume HTTP methods share the same availability.

---

## 5. Implemented API endpoints: exact integration details

### 5.1 Health check

**Request:** `GET /api/v1/health` — no body.  
**Success:** `200 OK`, `application/json`.

```json
{
  "status": "ok",
  "service": "Multimedia AI Vision Assistant Backend"
}
```

This confirms FastAPI is reachable; it does **not** independently verify model loading or PostgreSQL connectivity. For database status, call `/status`.

### 5.2 Create a session

**Request:** `POST /api/v1/sessions` with `Content-Type: application/json`.

```json
{
  "device_name": "Test Device",
  "language": "en"
}
```

| Request field | Type | Required | Details |
|---|---|---|---|
| `language` | String | Yes | Exactly `en`, `fr`, or `ar` |
| `device_name` | String or `null` | No | Optional human-readable label |

**Success:** `201 Created`.

```json
{
  "session_id": "session_7c76f6a3e69348d6b174b13912e388cf",
  "language": "en",
  "created_at": "2026-11-12T10:30:00Z"
}
```

**Client contract:** Retain the actual `session_id` from this response. Pass it as a text field in subsequent frame uploads; the server does **not** infer it from the network connection. Calling this endpoint does not start a camera stream.

**Errors:** Invalid/missing `language` and malformed request bodies typically return `422` with FastAPI validation details. Database failures can cause a server error.

### 5.3 Get backend status

**Request:** `GET /api/v1/status` — no body.  
**Success:** `200 OK`, for example:

```json
{
  "backend": "running",
  "database": "connected",
  "retention_minutes": 30,
  "active_sessions": 2
}
```

- `database` is `"connected"` or `"disconnected"` when the counted query raises a PostgreSQL error.
- `active_sessions` is an **integer count of all session rows** in PostgreSQL; it is **not** a live connected-client count. It may be `null` if the database is disconnected.
- The response can still have **HTTP 200** when `database` is `"disconnected"`; inspect the JSON value.
- No detailed processing metrics, camera connection status, or question history is returned by this route.

### 5.4 Upload, analyze, and store one JPEG frame — primary working image endpoint

**Request:** `POST /api/v1/frames`  
**Content type:** `multipart/form-data` (let the HTTP library generate the boundary).

| Multipart form part name | Part type | Required | Exact meaning |
|---|---|---|---|
| `session_id` | Text field | Yes | Real ID returned from `POST /api/v1/sessions` |
| `image` | File field | Yes | JPEG image file bytes; file MIME type `image/jpeg` (also accepts `image/jpg`) |

**Limitations and validation:**

- **One image per request**; no MP4 upload, live socket transport, batch of files, or JSON/base64 image body.
- Nonempty valid JPEG with the JPEG signature and decodable image data.
- File size at most **10 MiB (10,485,760 bytes)**.
- Decoded image area at most **20,000,000 pixels** (width × height).
- Existing session required; uploading with a deleted/nonexistent session returns `404`.
- **No current fields for `captured_at`, `timestamp`, `device_name`, `language`, or `question` on this endpoint.** Do not assume additional fields are persisted.

**Success:** `201 Created`. Example AI values are illustrative; real detections depend on the image.

```json
{
  "frame_id": 42,
  "session_id": "session_7c76f6a3e69348d6b174b13912e388cf",
  "objects": [
    { "name": "cup", "confidence": 0.94 },
    { "name": "bottle", "confidence": 0.83 }
  ],
  "ocr_text": "NAJIAR Gold"
}
```

| Response field | Type | Meaning |
|---|---|---|
| `frame_id` | Integer | New PostgreSQL frame row ID |
| `session_id` | String | Session attached to this frame |
| `objects` | Array | YOLO detections; each item has `name` (string) and `confidence` (number, usually 0–1) |
| `ocr_text` | String | EasyOCR recognized words joined with spaces; empty string `""` when none |

YOLO currently uses a `0.25` detection confidence threshold. EasyOCR excludes recognized text below `0.50` confidence. Duplicate objects may appear as separate detections. Recognition is probabilistic: an empty `objects` array or empty `ocr_text` does not mean the upload failed.

**Backend storage:**

- Stores a JPEG in `backend/data/frames/` under a generated name.
- Creates a PostgreSQL `frames` row containing `frame_id`, `session_id`, `image_path`, `captured_at`, `saved_at`, `objects_json` (JSONB), and `ocr_text`.
- The current `captured_at` and `saved_at` both represent **backend storage time**, not the original camera time; this will be revisited when time-based retrieval is implemented.
- Does **not** return the image bytes or an `image_url`, and does **not** expose frame-history retrieval yet.
- Runs the AI model processing in a shared lock. Processing can be slower on CPU; allow for network/processing timeouts without assuming a fixed number of seconds.

**Upload error guide:**

| HTTP status | Typical current cause |
|---|---|
| `400` | Empty image or JPEG cannot be decoded |
| `404` | Unknown/deleted `session_id` |
| `413` | File over 10 MiB or decoded image over 20 MP |
| `415` | Wrong file MIME type or invalid JPEG signature |
| `422` | Missing `session_id` / `image` multipart part |
| `500` | Unexpected AI, filesystem, or database problem; may be a plain-text body |

**Example integration request** (replace the placeholders; shell-style example):

```bash
curl -X POST "http://<BACKEND-HOST>:8000/api/v1/frames" \
  -F "session_id=<REAL_SESSION_ID>" \
  -F "image=@sample.jpg;type=image/jpeg"
```

**Client-side integration caution:** A request that times out might still have saved its frame on the backend. Automatic retries may create duplicate stored frames. Coordinate a retry/idempotency policy later.

### 5.5 Delete a session

**Request:** `DELETE /api/v1/sessions/{session_id}` — no request body.  
**Success:** `200 OK`.

```json
{
  "message": "Session deleted successfully",
  "session_id": "session_7c76f6a3e69348d6b174b13912e388cf"
}
```

**Missing session:** `404`, e.g. `{"detail":"Session not found"}`.

**Privacy/behavior warning:** The current endpoint executes a `DELETE` on the **session database row only**. It does **not explicitly delete saved JPEG files or implement a complete session-data purge**. Behavior of associated frame rows when a session has frames may depend on the PostgreSQL schema/constraints, and has not been established by this contract. Do not display a promise like “all visual data erased” based solely on this response. A full per-session deletion guarantee needs separate backend implementation and testing.

---

## 6. Errors and HTTP behavior to handle now

The old proposed format `{"error":true,"message":"..."}` is **not** the current FastAPI API format.

Explicit API errors normally use a JSON `detail` **string**, for example:

```json
{
  "detail": "Session not found"
}
```

Pydantic/FastAPI input validation failures use `422` and a JSON `detail` **array**, for example (fields may vary by version):

```json
{
  "detail": [
    {
      "type": "missing",
      "loc": ["body", "language"],
      "msg": "Field required",
      "input": {}
    }
  ]
}
```

An unexpected `500` may return non-JSON plain text. A client must be prepared for JSON error strings, JSON validation arrays, non-JSON errors, connectivity failure, and network timeouts. **Do not parse every failure as a fixed `message` property.** Status codes, not the literal error wording, are the stable first signal.

---

## 7. End-to-end integration sequence available today

1. Send `GET /api/v1/health` to verify that the backend is reachable.
2. Optionally send `GET /api/v1/status` to confirm `database` is `"connected"`.
3. Send `POST /api/v1/sessions` and store the returned `session_id`.
4. Obtain a JPEG image and send its bytes to `POST /api/v1/frames` as multipart parts named **`session_id`** and **`image`**.
5. Read `frame_id`, `objects`, and `ocr_text` from the `201` response and display or otherwise use them in the interface.
6. Repeat step 4 with other JPEGs if needed, while controlling request frequency; no live-streaming endpoint currently exists.
7. If ending the session, call `DELETE /api/v1/sessions/{session_id}`, observing the deletion caveat above.

**Important:** The client can implement and validate this entire flow now, regardless of which client-side framework is chosen. Client-side speech features, display design, camera controls, and web layout are outside the API contract; the backend currently returns text/JSON and **does not generate speech/audio**.

---

## 8. Provisional future API — for integration planning only

Nothing in this section is a working route. Names, payloads, authorization, retention, and error behavior must be confirmed when Student 1 implements the corresponding features. Client developers may use **local mocks**, but should not rely on live backend availability.

### 8.1 Submit a user question — PLANNED

`POST /api/v1/questions`  
`Content-Type: application/json`

Proposed request:

```json
{
  "session_id": "session_7c76f6a3e69348d6b174b13912e388cf",
  "question": "What was written on the door?",
  "language": "en"
}
```

Proposed response:

```json
{
  "answer": "The sign on the door says Library.",
  "language": "en",
  "uncertain": false,
  "frame_ids": [42],
  "created_at": "2026-11-12T10:31:00Z"
}
```

`answer` is text for the client to present or speak. `frame_ids` refers to evidence frames. `uncertain=true` should be used when visual evidence is weak. The system must not claim that an environment is safe. Multilingual question/answer behavior and question-history retention are **not** implemented/finalized yet.

### 8.2 Question history — PLANNED

`GET /api/v1/questions?session_id=<SESSION_ID>`

Proposed response:

```json
{
  "session_id": "session_7c76f6a3e69348d6b174b13912e388cf",
  "items": [
    {
      "question_id": 1,
      "question": "What was written on the door?",
      "answer": "The sign says Library.",
      "language": "en",
      "uncertain": false,
      "created_at": "2026-11-12T10:31:00Z"
    }
  ]
}
```

### 8.3 List retained frames / retrieve by time — PLANNED

`GET /api/v1/frames?session_id=<SESSION_ID>`

The exact query parameters for time filtering are **not set**. Proposed basic response:

```json
{
  "session_id": "session_7c76f6a3e69348d6b174b13912e388cf",
  "retention_minutes": 30,
  "items": [
    {
      "frame_id": 42,
      "timestamp": "2026-11-12T10:30:15Z",
      "image_url": "/api/v1/frames/42/image",
      "ocr_text": "LIBRARY",
      "objects": [
        { "name": "door", "confidence": 0.91 }
      ]
    }
  ]
}
```

The eventual `image_url` is a backend HTTP route and must **not** be a local filesystem path. This is an **example**, not a promised implemented schema.

### 8.4 Retrieve a stored JPEG — PLANNED

`GET /api/v1/frames/{frame_id}/image`

Proposed success: `200 OK`, `Content-Type: image/jpeg`, raw binary bytes. A missing or expired frame should return `404`. Access controls must be designed before exposing users' saved images.

### 8.5 CLIP, pgvector, GPT Vision and streaming — PLANNED

- **CLIP** will create embeddings representing image and text meaning.
- **pgvector** will store/query vectors in PostgreSQL, supporting visual memory retrieval within the retention period.
- **GPT Vision** will produce grounded answers using currently relevant or retrieved frames, respecting uncertainty.
- Semantic search might be handled **inside** the questions endpoint; no separate public route has been committed to.
- A streaming/signaling protocol, reconnect behavior, capture-timestamp rules, and any alternate transport require a separate agreed contract. **No streaming or WebRTC endpoint is currently implemented.** The available integration mechanism today is repeated JPEG upload over HTTP.

---

## 9. Retention, privacy, security, and limitations

1. **30-minute visual-memory policy:** Saved frames become eligible for cleanup when `saved_at <= now - 30 minutes`. The cleanup task runs when FastAPI runs; actual deletion is not guaranteed at the exact 30-minute instant. It deletes selected expired JPEGs and matching PostgreSQL rows. The live 30-minute end-to-end cleanup check was still pending when this document was drafted.
2. **No automatic session expiry:** Frame cleanup does not remove all session records. `active_sessions` is therefore not a live-user count.
3. **No full delete-session guarantee yet:** The session deletion route is not a verified purge of all associated visual files and analysis.
4. **No client authentication or image-access control yet:** Use only consenting test participants and a controlled development network. Never expose database credentials, model API keys, or other secrets in client code.
5. **No face recognition** is part of the implemented backend. Do not infer identities from camera frames.
6. **No live sharpness/duplicate rejection:** `frame_selector.py` and the local `video_import.py` utility exist, but the HTTP upload endpoint processes each accepted image without automatically skipping blurred/duplicate frames.
7. **No original camera timestamp yet:** `captured_at` is presently populated at backend save time; real capture-time support requires a future coordinated API change.
8. **No Arabic OCR:** `ar` is accepted for session metadata, but EasyOCR currently loads only English/French.
9. **No guaranteed object recognition correctness:** YOLO is limited by its pretrained classes and can mislabel items. An empty detection or OCR response is a legitimate result.
10. **No browser CORS policy yet:** Coordinate backend configuration for cross-origin browser integration before treating a cross-origin dashboard as supported.
11. **Future question, embedding, image-access, and analytics retention:** Must be specified before enabling those features, so expired visual data is not retained elsewhere.

---

## 10. Coordination rules and acceptance criteria

**Stable today:** The five implemented methods/paths and their current request/response field names as documented in Section 5. Client implementations should rely on these fields, not on future example fields.

**Before adding or changing an endpoint:** Agree on method, URL, request body/parts, types, response JSON, errors, authorization, timestamp meaning, and retention. Update this document and verify the working endpoint using FastAPI `/docs` and a real integration request.

**Practical acceptance tests for the currently implemented integration:**

- Health endpoint can be reached from the client device or environment.
- Session creation returns `201` and a real, unique `session_id`.
- Uploading a valid JPEG with the correct `session_id` returns `201`, numeric `frame_id`, `objects` array and `ocr_text` string.
- Invalid session produces `404`; wrong image format produces `415`; oversize image produces `413`; missing required fields produce `422`.
- `GET /status` returns a readable backend/database state.
- The client handles timeout, network failure, non-JSON errors, empty detections/OCR, and session deletion without claiming that all visual files are immediately erased.
- Later: verify 30-minute cleanup and future question/retrieval endpoints in separate integration tests when implemented.

---

## 11. Version and change history

**v1.2 — 12 November 2026:** Made this an implementation-first, **client-technology-neutral** contract. Detailed the five real endpoints, exact multipart field names, JSON response types, error handling, session lifecycle, connectivity, browser CORS limitation, CPU processing, current PostgreSQL storage, real video-import versus live-frame-selection behavior, retention limitations, and planned AI/retrieval interfaces. Clarified that the backend does **not** guarantee full frame-file deletion when a session is deleted.

**v1.1:** Replaced outdated SQLite/FAISS references with PostgreSQL/CLIP/pgvector and added the working `POST /frames` endpoint. Previous draft used Android-specific implementation language.

**v1.0:** Initial proposed interface. Some routes in that draft were not yet built.

**Contract status:** Ready to share as an **integration reference for implemented endpoints**. Future endpoints remain subject to joint agreement and implementation.
