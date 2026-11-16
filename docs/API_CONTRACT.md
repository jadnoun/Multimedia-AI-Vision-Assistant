# API Contract v1.4 — Backend Integration Reference
## Multimedia Database – AI Vision Assistant

**Updated:** 16 November 2026  
**Backend owner:** Student 1  
**Client application / interface owner:** Student 2  
**Backend implementation:** Python FastAPI, PostgreSQL 18 + pgvector, OpenCV, YOLO11s, EasyOCR, OpenCLIP ViT-B-32  
**Status:** Development draft; updated using backend code and reported tests through 16 November 2026.

> **Purpose:** This document describes what the backend currently provides, the exact HTTP requests and responses clients must use, and the backend features still being developed. It does **not** prescribe a mobile framework, web framework, user-interface design, or client-side implementation technology.
>
> **Availability rule:** Only routes labeled **IMPLEMENTED** are callable today. Routes labeled **PLANNED** are provisional integration proposals, not working API endpoints.

---

## 1. System boundary and completed backend work

The client application is responsible for its user-facing features, obtaining camera images and user questions, presenting results, and calling the backend API. The client may be mobile, web, or another HTTP-capable interface. UI and capture implementation choices are outside the scope of this contract.

**Implemented in the Python backend:**

- FastAPI HTTP application with **eight implemented endpoints**: health, status, session creation/deletion, JPEG uploads, time-filtered frame listing, saved-JPEG retrieval, and natural-language semantic frame search.
- PostgreSQL `sessions` and `frames` storage (SQLite is no longer used by the active backend).
- OpenCV JPEG validation and decoding; YOLO11s object detection; EasyOCR text recognition.
- Local JPEG storage under `backend/data/frames/` with PostgreSQL frame metadata, detected objects (`objects_json` JSONB), OCR text, timestamps, and a nullable `clip_embedding vector(512)` field.
- AI model reuse across uploads, with a processing lock to avoid concurrent access to shared models. CLIP uses a cached local OpenCLIP ViT-B-32 model (LAION pretrained weights) on CPU to generate normalized 512-dimensional image and text embeddings.
- Periodic cleanup of frames older than 30 minutes, scheduled while the FastAPI server is running. CLIP embeddings are stored in the corresponding `frames` rows and removed when those rows are deleted.
- A **separate local test-video utility** that samples video frames, measures sharpness, compares frames for duplicates, and processes selected frames through YOLO, OCR, and PostgreSQL. **Its frame-selection behavior is not yet active in the live upload endpoint.**
- Automated backend tests and real-media testing. The latest reported run passed **27 tests** (including five frame-retrieval tests); a real 26-frame video import succeeded, and automatic frame/JPEG expiration was visually verified. Successful Swagger tests verified time-based/JPEG retrieval and the new semantic-search API. Manual live tests ranked relevant frames first for bottle/chair and several distinct human activities; **the new search endpoint is not yet covered by a dedicated automated test**. These results do not establish that an external client has been connected.

**Planned, NOT implemented yet:** true camera capture timestamps; grounded **Gemini Flash** visual question answering (provider-swappable with GPT Vision if desired); question history; live-streaming protocol; client authentication; dashboard analytics endpoints. **CLIP embeddings and pgvector semantic search are now implemented**, not planned. FAISS is not used by the current backend.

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
| Visual memory retention | 30 minutes after database `saved_at`, with cleanup approximately every 60 seconds while FastAPI runs; stored embeddings share the frame-row lifetime |
| CLIP embeddings | Normalized 512-dimensional image embeddings stored as nullable `clip_embedding vector(512)`; missing/failed CLIP processing leaves `NULL` |
| Semantic retrieval | `POST /api/v1/frames/search` accepts a text description and returns ranked frame metadata, not a spoken answer |
| Authentication | **Not implemented.** Session IDs identify data but do not authorize access |
| Encryption | Development HTTP only; no HTTPS configuration in the current backend |
| Client choice | Any client capable of sending HTTP requests according to these specifications |

**Important processing behavior:** Frame listing and JPEG retrieval are now available, but they are not a streaming API. Each successful upload is analyzed and stored separately. The API does not currently enforce frame-rate limits, detect duplicates, accept batches, or accept a camera capture timestamp. Client requests should be paced to avoid overwhelming the laptop CPU. The first upload may take longer while YOLO and EasyOCR initialize and CLIP loads its locally cached model. CLIP inference runs on CPU in the reported development setup; CLIP failure is logged without failing an otherwise successful YOLO/OCR upload.

---

## 4. Complete endpoint inventory

| Method | Path | Availability | Purpose |
|---|---|---|---|
| `GET` | `/api/v1/health` | **IMPLEMENTED** | Service health |
| `GET` | `/api/v1/status` | **IMPLEMENTED** | Backend/database status and stored-session count |
| `POST` | `/api/v1/sessions` | **IMPLEMENTED** | Create session |
| `POST` | `/api/v1/frames` | **IMPLEMENTED** | Upload JPEG; run YOLO/OCR, attempt CLIP embedding; save and return YOLO/OCR results |
| `POST` | `/api/v1/frames/search` | **IMPLEMENTED** | Find recent session frames by CLIP text-to-image similarity |
| `DELETE` | `/api/v1/sessions/{session_id}` | **IMPLEMENTED** | Delete session record |
| `POST` | `/api/v1/questions` | **PLANNED** | Ask a grounded visual question |
| `GET` | `/api/v1/questions?session_id=...` | **PLANNED** | Retrieve question history |
| `GET` | `/api/v1/frames?session_id=...` | **IMPLEMENTED** | List retained frames, optionally filtered by capture time |
| `GET` | `/api/v1/frames/{frame_id}/image?session_id=...` | **IMPLEMENTED** | Return retained JPEG bytes for the supplied session |
| Streaming / signaling routes | Not defined | **PLANNED** | Future live transport, if required |
| Analytics / dashboard API | Not defined | **PLANNED** | Future measurements if agreed |

**`POST /api/v1/frames`**, **`GET /api/v1/frames`**, and **`POST /api/v1/frames/search`** are different operations: multipart JPEG upload, query-parameter frame listing, and JSON semantic search respectively.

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

### 5.4 Upload, analyze, and store one JPEG frame — primary working image endpoint (YOLO, OCR, CLIP)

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

No project-specific YOLO confidence override has been confirmed; the model may use its inference-library defaults. EasyOCR excludes recognized text below `0.50` confidence. Duplicate objects may appear as separate detections. Recognition is probabilistic: an empty `objects` array or empty `ocr_text` does not mean the upload failed.

**Backend storage:**

- Stores a JPEG in `backend/data/frames/` under a generated name.
- Creates a PostgreSQL `frames` row containing `frame_id`, `session_id`, `image_path`, `captured_at`, `saved_at`, `objects_json` (JSONB), `ocr_text`, and **`clip_embedding vector(512)`** (nullable).
- The current `captured_at` and `saved_at` both represent **backend storage time**, not the original camera time; time-filtered retrieval is implemented, but original camera capture timestamps are still planned.
- Does **not** return image bytes or an `image_url` from the upload response. Separate `GET` routes now provide frame metadata and JPEG bytes.
- Runs the AI model processing in a shared lock. After YOLO/OCR are saved, it **attempts** to generate a normalized OpenCLIP image embedding from the saved JPEG and persist it in PostgreSQL. If CLIP fails, the upload can still return `201` with YOLO/OCR data and a `NULL` embedding; the upload response does not report CLIP success/failure.
- Processing can be slower on CPU; allow for network/processing timeouts without assuming a fixed number of seconds.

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

### 5.6 List retained frames, optionally filtered by time

**Request:** `GET /api/v1/frames` — no request body. Query parameters:

| Query parameter | Type | Required | Rules |
|---|---|---|---|
| `session_id` | String | Yes | Existing session ID returned by session creation |
| `start_time` | ISO 8601 datetime | No | Inclusive lower bound for `captured_at`; **must include timezone** (e.g. `Z` or `+02:00`) |
| `end_time` | ISO 8601 datetime | No | Inclusive upper bound for `captured_at`; **must include timezone** |
| `limit` | Integer | No | Default `100`; allowed range `1`–`100` |

Example (URL-encode query parameter values when constructing requests):

```text
GET /api/v1/frames?session_id=<REAL_SESSION_ID>&start_time=2026-11-15T19%3A14%3A00Z&end_time=2026-11-15T19%3A15%3A00Z&limit=5
```

**Success:** `200 OK`, `application/json`:

```json
{
  "session_id": "session_90997066dbcc4e129e452c9f729480eb",
  "retention_minutes": 30,
  "items": [
    {
      "frame_id": 38,
      "timestamp": "2026-11-15T19:14:08.033785Z",
      "ocr_text": "PUSH",
      "objects": [
        {"name": "toilet", "confidence": 0.888}
      ]
    }
  ]
}
```

This is a real prior test example; the detector incorrectly labeled a trash bin as a toilet. Detection values must not be interpreted as ground truth.

- Returns the **newest frames first**, ordered by `captured_at DESC`, then `frame_id DESC`.
- Only includes rows with `saved_at > current UTC time - 30 minutes` at query execution. It does **not** return expired frames even if cleanup has not run yet.
- Returns `{"items": []}` when no unexpired frames match; this is still HTTP `200`.
- `timestamp` is `captured_at` formatted in **UTC ISO 8601**; it is currently a backend-assigned timestamp, **not the original camera capture time**.
- `ocr_text` is a string (empty when no text was found); `objects` is an array (empty when no detections were found).
- **No `image_url` field is currently returned.** To display an image, construct the separate route in Section 5.7 using the returned `frame_id` and the same `session_id`.
- `404` with `{"detail":"Session not found"}` when session ID is unknown.
- `422` when required parameters are missing, limit is out of range, a datetime is invalid or lacks timezone information, or `start_time` is after `end_time`. A custom `422` response may use a string `detail`; framework validation errors may use an array.

### 5.7 Retrieve one retained JPEG image

**Request:** `GET /api/v1/frames/{frame_id}/image` — no body.

| Parameter | Location | Required | Meaning |
|---|---|---|---|
| `frame_id` | URL path | Yes | Integer frame ID from upload or frame listing |
| `session_id` | Query string | Yes | Session to which the frame must belong |

Example:

```text
GET /api/v1/frames/38/image?session_id=session_90997066dbcc4e129e452c9f729480eb
```

**Success:** HTTP `200 OK` with `Content-Type: image/jpeg` and **binary JPEG data** (not a JSON object and not a local Windows path). The backend currently serves the file inline.

**Error behavior:**

- `404` and `{"detail":"Frame not found or expired"}` if the frame does not exist, does not belong to the given session, or is outside the 30-minute retention window.
- `404` and `{"detail":"Frame image not found"}` if its stored image path is invalid or the JPEG is missing.
- `422` for a missing `session_id` or invalid `frame_id` type.

**Access-control limitation:** Requiring a matching `session_id` is basic data isolation, **not authentication**. A user knowing another session ID could potentially access its frames. Restrict use to a trusted development network until authentication/authorization is implemented.

**Important for client developers:** The frame-listing response does not embed JPEG bytes. Make a separate HTTP GET if the client needs the image (e.g. web dashboard/debugging), include the `session_id` query parameter, and expect the image to become unavailable after retention expiry. **A voice-first Android app does not need to display this image to its visually impaired user.** The future questions endpoint will retrieve evidence images internally.

### 5.8 Search retained frames with CLIP semantic similarity

**Request:** `POST /api/v1/frames/search` with `Content-Type: application/json`.

This is a **working retrieval endpoint**. It takes a text *description* rather than an uploaded photo, converts the description to a 512-dimensional OpenCLIP embedding, and uses PostgreSQL pgvector cosine distance to rank retained image embeddings **within the specified session**.

**Request body:**

```json
{
  "session_id": "session_7c76f6a3e69348d6b174b13912e388cf",
  "query": "a water bottle",
  "limit": 5
}
```

| JSON field | Type | Required | Validation |
|---|---|---|---|
| `session_id` | String | Yes | Must identify an existing session |
| `query` | String | Yes | Trimmed; must contain **1–500 characters** after trimming |
| `limit` | Integer | No | Default `5`, allowed range **1–20** |

**Success:** `200 OK`, `application/json`. Example values below follow a successful manual Swagger test; IDs/session and timestamps are examples and must not be hardcoded by clients.

```json
{
  "session_id": "session_7c76f6a3e69348d6b174b13912e388cf",
  "query": "a water bottle",
  "retention_minutes": 30,
  "items": [
    {
      "frame_id": 40,
      "timestamp": "2026-11-16T07:17:02.134173Z",
      "cosine_distance": 0.6845,
      "cosine_similarity": 0.3155,
      "objects": [
        {"name": "bottle", "confidence": 0.932},
        {"name": "dining table", "confidence": 0.553}
      ],
      "ocr_text": "8 PURIFIED ADDED FOR TASTE"
    }
  ]
}
```

**Result semantics:**

- `items` is a ranked array: **lowest cosine distance first** (equivalently, highest cosine similarity first), with `frame_id DESC` for ties. This is *semantic relevance ranking*, **not face recognition** or a guarantee that the scene description is correct.
- `cosine_similarity = 1 - cosine_distance`; both fields are rounded to four decimal places. **Neither is a calibrated probability, detection confidence, or an answer about the scene.** Do not speak a score as though it were certainty.
- `timestamp` is formatted UTC `captured_at`, currently assigned by the backend when saving the frame.
- `objects` and `ocr_text` are the persisted YOLO and OCR outputs; they may be empty or imperfect.
- Results include **only the requested session's frames** with `saved_at` inside the last **30 minutes** and **non-null** `clip_embedding`. A successfully uploaded frame can be absent if its CLIP embedding failed or it expired.
- `200` and `"items": []` means no eligible matches. Current implementation returns top-N ranked frames **without a minimum similarity threshold**; a returned frame is not guaranteed to answer the question.
- Images are **not** embedded in this JSON response. The optional binary JPEG retrieval endpoint is documented in Section 5.7.

**Errors:** `404` with `{"detail":"Session not found"}` for an unknown session. `422` with a `detail` string for blank/overlong `query` or `limit` outside 1–20; Pydantic may return a `detail` array for malformed or missing fields. Unexpected model/database errors may result in `500`.

**Example request:**

```bash
curl -X POST "http://<BACKEND-HOST>:8000/api/v1/frames/search" \
  -H "Content-Type: application/json" \
  -d '{"session_id":"<REAL_SESSION_ID>","query":"a water bottle","limit":5}'
```

**Role in the planned voice experience:** Android can call this route for an explicit *Find* feature, but **does not need to call it before each spoken question**. The future `POST /api/v1/questions` route is intended to perform semantic retrieval and image interpretation internally, then return a text answer for Android Text-to-Speech. The search route **does not yet provide a natural-language answer or audio**.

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
6. To list recent frames, call `GET /api/v1/frames` with `session_id` and optional time filters (Section 5.6).
7. To perform a standalone text-to-frame search, call `POST /api/v1/frames/search` with JSON `session_id`, `query`, and optional `limit` (Section 5.8); inspect ranked results and their timestamps.
8. If a user-facing or dashboard feature needs the actual JPEG, call `GET /api/v1/frames/{frame_id}/image` with the same `session_id` (Section 5.7). Image display is **optional**, not required for the voice-first use case.
9. Repeat selected JPEG uploads while controlling request frequency; no live-streaming endpoint currently exists.
10. If ending the session, call `DELETE /api/v1/sessions/{session_id}`, observing the deletion caveat above.

**Important:** The client can implement and validate this retrieval flow now, regardless of its framework. A voice-first Android client would use camera capture → repeated frame uploads, then (once implemented) speech-to-text → `POST /api/v1/questions` → Android text-to-speech. **Question answering is NOT implemented yet.** Speech recognition, speech synthesis, display design, camera controls, and web layout are client responsibilities; the backend currently returns text/JSON and **does not generate speech/audio**.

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

### 8.3 Gemini Flash visual answers and streaming — PLANNED

- **Already implemented:** OpenCLIP embeds accepted JPEG frames (best effort) and text descriptions; PostgreSQL pgvector stores/queries 512-dimensional vectors, and the public `POST /api/v1/frames/search` route returns ranked matches as described in Section 5.8.
- **Planned:** A backend-managed `POST /api/v1/questions` flow will retrieve relevant, session-scoped frames, validate that evidence is still available, and ask **Gemini Flash** to produce a grounded natural-language answer. Gemini is the intended first provider; a provider-independent design could allow GPT Vision later. The provider call, API key management, prompt/evidence rules, and response are **not implemented yet**.
- **Planned client behavior:** Android may convert spoken questions to text and read returned answers aloud via its own speech-to-text/text-to-speech components. The server does not currently accept audio or return synthesized speech.
- **Planned streaming/capture changes:** A streaming/signaling protocol, reconnect behavior, original capture-timestamp rules, and any alternate transport require a separate agreed contract. **No streaming or WebRTC endpoint is currently implemented.** Input remains repeated JPEG upload over HTTP.

---

## 9. Retention, privacy, security, and limitations

1. **30-minute visual-memory policy:** Saved frames become eligible for cleanup when `saved_at <= now - 30 minutes`. The cleanup task runs when FastAPI runs; actual deletion is not guaranteed at the exact 30-minute instant. It deletes selected expired JPEGs and matching PostgreSQL rows. A real 26-frame import was observed to disappear from PostgreSQL and the JPEG folder after the retention period. Retrieval endpoints also exclude expired rows even before cleanup.
2. **No automatic session expiry:** Frame cleanup does not remove all session records. `active_sessions` is therefore not a live-user count.
3. **No full delete-session guarantee yet:** The session deletion route is not a verified purge of all associated visual files and analysis.
4. **No client authentication or image-access control yet:** Use only consenting test participants and a controlled development network. Never expose database credentials, model API keys, or other secrets in client code.
5. **No face recognition** is part of the implemented backend. Do not infer identities from camera frames.
6. **No live sharpness/duplicate rejection:** `frame_selector.py` and the local `video_import.py` utility exist, but the HTTP upload endpoint processes each accepted image without automatically skipping blurred/duplicate frames.
7. **No original camera timestamp yet:** `captured_at` is presently populated at backend save time; time filters currently operate on this value. Real capture-time support requires a future coordinated API change.
8. **No Arabic OCR:** `ar` is accepted for session metadata, but EasyOCR currently loads only English/French.
9. **No guaranteed object recognition correctness:** YOLO is limited by its pretrained classes and can mislabel items. An empty detection or OCR response is a legitimate result.
10. **No browser CORS policy yet:** Coordinate backend configuration for cross-origin browser integration before treating a cross-origin dashboard as supported.
11. **Embeddings and retention:** The current `clip_embedding` is a column on the frame row, so deleting that row removes its stored vector. Semantic retrieval also excludes expired rows before physical cleanup. Future question history, external vision-provider processing, image-access logs, and analytics retention require separate explicit rules; do not assume external providers delete data on the backend retention schedule.

---

## 10. Coordination rules and acceptance criteria

**Stable today:** The **eight** implemented methods/paths and their current request/response field names as documented in Section 5. Client implementations should rely on these fields, not on future example fields.

**Before adding or changing an endpoint:** Agree on method, URL, request body/parts, types, response JSON, errors, authorization, timestamp meaning, and retention. Update this document and verify the working endpoint using FastAPI `/docs` and a real integration request.

**Practical acceptance tests for the currently implemented integration:**

- Health endpoint can be reached from the client device or environment.
- Session creation returns `201` and a real, unique `session_id`.
- Uploading a valid JPEG with the correct `session_id` returns `201`, numeric `frame_id`, `objects` array and `ocr_text` string.
- Invalid session produces `404`; wrong image format produces `415`; oversize image produces `413`; missing required fields produce `422`.
- `GET /status` returns a readable backend/database state.
- The client handles timeout, network failure, non-JSON errors, empty detections/OCR, and session deletion without claiming that all visual files are immediately erased.
- Retrieval: `GET /frames` returns only unexpired frames from the requested session; time filters include the matching timestamp; `GET /frames/{id}/image` returns the original JPEG for the matching session, and `404` for wrong sessions, missing images, or expired frames.
- Semantic search: `POST /frames/search` returns ranked eligible frames in the requested session, validates `query` and `limit`, returns empty results appropriately, and does not expose missing/expired embeddings. **Manual Swagger ranking tests have passed; targeted automated tests remain to be added.**
- Later: verify grounded question-answering, voice-client integration, and streaming separately once implemented.

---

## 11. Version and change history

**v1.4 — 16 November 2026:** Documented the **eighth implemented endpoint**, `POST /api/v1/frames/search`, including exact JSON fields, validation, `200` response schema, ranked cosine metrics, 30-minute/session filtering, and error behavior. Updated uploads to reflect best-effort OpenCLIP ViT-B-32 embedding into PostgreSQL pgvector `vector(512)`. Recorded successful real chair/bottle and people/activity semantic-ranking demonstrations and **27 existing passing tests** (no new dedicated search tests yet). Clarified the voice-first Android flow, optional image retrieval, and the planned (not yet callable) **Gemini Flash** questions endpoint.

**v1.3 — 15 November 2026:** Marked `GET /api/v1/frames` and `GET /api/v1/frames/{frame_id}/image` IMPLEMENTED. Documented exact query parameters, time filtering and timezone requirements, successful JSON/binary responses, session-specific JPEG access, 30-minute retrieval cutoff, `404` and validation behavior, five new automated tests (27 passing total), and successful real Swagger retrieval. Updated client integration sequence and retention verification.

**v1.2 — 12 November 2026:** Made this an implementation-first, **client-technology-neutral** contract. Detailed the five real endpoints, exact multipart field names, JSON response types, error handling, session lifecycle, connectivity, browser CORS limitation, CPU processing, current PostgreSQL storage, real video-import versus live-frame-selection behavior, retention limitations, and planned AI/retrieval interfaces. Clarified that the backend does **not** guarantee full frame-file deletion when a session is deleted.

**v1.1:** Replaced outdated SQLite/FAISS references with PostgreSQL/CLIP/pgvector and added the working `POST /frames` endpoint. Previous draft used Android-specific implementation language.

**v1.0:** Initial proposed interface. Some routes in that draft were not yet built.

**Contract status:** Ready to share as an **integration reference for implemented endpoints**. Future endpoints remain subject to joint agreement and implementation.
