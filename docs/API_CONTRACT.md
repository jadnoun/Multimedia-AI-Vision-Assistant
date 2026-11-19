# API Contract v1.6 — Backend Integration Reference
## Multimedia Database – AI Vision Assistant

**Updated:** 19 November 2026  
**Backend owner:** Student 1  
**Client application / interface owner:** Student 2  
**Backend implementation:** Python FastAPI, PostgreSQL 18 + pgvector, OpenCV, YOLO11s, EasyOCR, OpenCLIP ViT-B-32  
**Status:** Development integration draft. Preserves v1.5 implemented REST specifications and records the proposed MediaMTX/WHIP/RTSP integration. Validate endpoints against live `/openapi.json` before shipping.

> **Purpose:** This document describes what the backend currently provides, the exact HTTP requests and responses clients must use, and the backend features still being developed. It does **not** prescribe a mobile framework, web framework, user-interface design, or client-side implementation technology.
>
> **Availability rule:** Only routes labeled **IMPLEMENTED** are callable today. Routes labeled **PLANNED** are provisional integration proposals, not working API endpoints.

---

## 1. System boundary and completed backend work

The client application is responsible for its user-facing features, obtaining camera images and user questions, presenting results, and calling the backend API. The client may be mobile, web, or another HTTP-capable interface. UI and capture implementation choices are outside the scope of this contract.

**Implemented in the Python backend:**

- FastAPI HTTP application with **nine implemented endpoints**: health, status, session creation/deletion, JPEG uploads, time-filtered frame listing, saved-JPEG retrieval, natural-language semantic frame search, and grounded Gemini Vision question answering.
- PostgreSQL `sessions` and `frames` storage (SQLite is no longer used by the active backend).
- OpenCV JPEG validation and decoding; YOLO11s object detection; EasyOCR text recognition.
- Local JPEG storage under `backend/data/frames/` with PostgreSQL frame metadata, detected objects (`objects_json` JSONB), OCR text, timestamps, and a nullable `clip_embedding vector(512)` field.
- AI model reuse across uploads, with a processing lock to avoid concurrent access to shared models. CLIP uses a cached local OpenCLIP ViT-B-32 model (LAION pretrained weights) on CPU to generate normalized 512-dimensional image and text embeddings.
- Periodic cleanup of frames older than 30 minutes, scheduled while the FastAPI server is running. CLIP embeddings are stored in the corresponding `frames` rows and removed when those rows are deleted.
- A **separate local test-video utility** that samples video frames, measures sharpness, compares frames for duplicates, and processes selected frames through YOLO, OCR, and PostgreSQL. **Its frame-selection behavior is not yet active in the live upload endpoint.**
- Automated backend tests and real-media testing. The latest reported backend test run passed **33 tests** (including six mocked question-endpoint tests); a real 26-frame video import succeeded, and automatic frame/JPEG expiration was visually verified. Successful Swagger/manual tests covered semantic search, image retrieval, English/French visual questions, and uncertainty. **These results do not establish that Flutter, WebRTC, or an external phone client has been connected.**

**Already implemented:** grounded Gemini visual question answering using `gemini-3.5-flash-lite`, as well as CLIP embeddings and pgvector semantic search. **Planned, NOT implemented yet in this project:** Python RTSP ingestion from MediaMTX; true Android camera capture timestamps; current-scene versus historical question routing; question history; Flutter/MediaMTX live integration; live video dashboard; client authentication; dashboard analytics endpoints. FAISS is not used by the current backend.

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
| Visual questions | `POST /api/v1/questions` retrieves an eligible JPEG and asks Gemini Vision to produce a short text answer; no audio bytes returned |
| Mobile framework | Flutter/Dart planned for Motorola Moto G 5G (2023), model XT2313-6; not yet integrated |
| Live streaming design | **Planned only**: Flutter publishes via WebRTC/WHIP to MediaMTX; Python ingests MediaMTX RTSP output internally; `POST /api/v1/frames` remains multipart JPEG upload, not a stream endpoint |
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
| `POST` | `/api/v1/questions` | **IMPLEMENTED** | Ask Gemini a grounded question about one selected, retained JPEG |
| `GET` | `/api/v1/questions?session_id=...` | **PLANNED** | Retrieve question history |
| `GET` | `/api/v1/frames?session_id=...` | **IMPLEMENTED** | List retained frames, optionally filtered by capture time |
| `GET` | `/api/v1/frames/{frame_id}/image?session_id=...` | **IMPLEMENTED** | Return retained JPEG bytes for the supplied session |
| Live MediaMTX transport | Outside the FastAPI endpoint inventory | **PLANNED** | Flutter publishes to MediaMTX WHIP; Python reads MediaMTX RTSP output (no custom Python WebRTC receiver planned) |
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

**Important for client developers:** The frame-listing response does not embed JPEG bytes. Make a separate HTTP GET if the client needs the image (e.g. web dashboard/debugging), include the `session_id` query parameter, and expect the image to become unavailable after retention expiry. **A voice-first Android app does not need to display this image to its visually impaired user.** The implemented questions endpoint retrieves evidence images internally.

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

**Role in the planned voice experience:** Android can call this route for an explicit *Find* feature, but **does not need to call it before each spoken question**. The **implemented** `POST /api/v1/questions` route performs semantic retrieval and image interpretation internally, then returns a text answer for the client to speak using text-to-speech. The search route itself does not provide a natural-language answer or audio.


### 5.9 Ask a grounded visual question with Gemini Vision

**Request:** `POST /api/v1/questions` with `Content-Type: application/json`. **IMPLEMENTED.** This route generates a short text answer; Android/Flutter is responsible for speech recognition and speech synthesis.

**Request body:**

```json
{
  "session_id": "session_7c76f6a3e69348d6b174b13912e388cf",
  "question": "Is the door open or closed?",
  "language": "en"
}
```

| JSON field | Type | Required | Current validation / use |
|---|---|---|---|
| `session_id` | String | Yes | Must identify an existing session; session-scoped retrieval |
| `question` | String | Yes | Trimmed nonempty text, **1–500 characters** |
| `language` | String | No | Defaults to `en`; allowed values `en`, `fr`, `ar` |

**Successful result:** `200 OK`, `application/json`:

```json
{
  "answer": "The door is open.",
  "language": "en",
  "uncertain": false,
  "frame_ids": [49],
  "created_at": "2026-11-16T10:22:23Z"
}
```

This example corresponds to a prior manual door-image test. **Never hardcode example frame IDs, timestamps, answers or session IDs.** A second manual test sent `"language": "fr"` with a French door question and received `"answer": "La porte est ouverte."` with `frame_ids: [49]`. These are isolated successful demonstrations, not comprehensive multilingual accuracy guarantees.

| Response field | Type | Meaning / handling |
|---|---|---|
| `answer` | String | Short answer; Flutter displays and speaks this text |
| `language` | String | Requested response language |
| `uncertain` | Boolean | Backend's parsed Gemini `KNOWN`/`UNKNOWN` status; **not a calibrated correctness probability** |
| `frame_ids` | Array of integers | ID of the **one** image actually sent to Gemini when available; empty when no image was available |
| `created_at` | UTC ISO 8601 string | Time the backend created this answer |

**Current implementation detail (important for integrations):**

1. The backend reuses its existing `search_frames` CLIP/pgvector logic on the **original question text** and asks for the top **three** eligible session frames.
2. It checks those ranked candidates in order and uses the **first retrievable JPEG**, along with that same frame's saved YOLO object detections and OCR text. Missing image files may cause fallback to the next candidate.
3. It sends **one original JPEG** plus the user question and stored YOLO/OCR context to Google's Gemini **`gemini-3.5-flash-lite`** from the backend. Gemini is instructed to prioritize visible image evidence, treat OCR as untrusted text content, avoid unsupported claims, and answer briefly in the requested language.
4. The backend parses model-generated `STATUS: KNOWN`/`STATUS: UNKNOWN` and `ANSWER:` lines, returns the text answer, and includes the selected `frame_id`. The uncertainty value reflects model self-reporting, not rigorous safety validation.
5. **No camera-freshness or temporal-intent routing is applied today.** CLIP similarity can select an older image even when the user asks "What is in front of me?". Do not treat the response as a guaranteed description of the current camera view.
6. The current route does **not** accept video, audio, a requested frame ID, a capture timestamp, a time window, or arbitrary image bytes. Do not invent these fields.

**No recent eligible JPEG:** Returns **`200 OK`** with a localized message, `"uncertain": true`, and `"frame_ids": []`; it does **not** call Gemini. Example English shape:

```json
{
  "answer": "I don't have a recent camera image to check.",
  "language": "en",
  "uncertain": true,
  "frame_ids": [],
  "created_at": "2026-11-16T10:40:00Z"
}
```

**Error handling:**

| HTTP status | Current behavior |
|---|---|
| `200` | An answer or localized no-image fallback; always inspect `uncertain` and `frame_ids` |
| `404` | Unknown/deleted session, via session validation in retrieval |
| `422` | Missing/invalid fields, blank or overlong question, unsupported language; Pydantic validation may use `detail` array |
| `503` | Gemini network request failed, timed out, or provider returned a runtime error; API detail: `Gemini Vision is temporarily unavailable` |
| `500` | Other unexpected backend failures |

**Important evidence limitation:** Even when the model answers confidently, visual answers can be wrong or outdated. A door described as open is **not** proof that the doorway or route is safe. The backend sends text answers only; audio is the responsibility of the mobile application.

**Illustrative integration request:**

```bash
curl -X POST "http://<BACKEND-HOST>:8000/api/v1/questions" \
  -H "Content-Type: application/json" \
  -d '{"session_id":"<REAL_SESSION_ID>","question":"Is the door open or closed?","language":"en"}'
```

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

The questions endpoint may also return `503` if the Gemini provider is unavailable. An unexpected `500` may return non-JSON plain text. A client must be prepared for JSON error strings, JSON validation arrays, non-JSON errors, connectivity failure, and network timeouts. **Do not parse every failure as a fixed `message` property.** Status codes, not the literal error wording, are the stable first signal.

---

## 7. End-to-end integration sequences

### 7.1 Working REST/JPEG flow — IMPLEMENTED

1. Call `GET /api/v1/health` (and optionally `/status`).
2. Call `POST /api/v1/sessions` and keep the returned `session_id`.
3. Upload a valid JPEG with `POST /api/v1/frames`, multipart parts `session_id` and `image`. The backend runs YOLO/EasyOCR and attempts CLIP embedding, saves JPEG/metadata, and returns `frame_id`, `objects`, `ocr_text`.
4. Optionally list frame history, retrieve JPEGs, or run standalone semantic search through the existing endpoints.
5. Convert speech to text in Flutter (or accept a typed question) and call `POST /api/v1/questions` with the same session ID and requested language.
6. Read the `answer`, `uncertain`, and `frame_ids` fields; Flutter speaks the returned answer through local text-to-speech. Handle `404`, `422`, `503` and network failures.
7. End the session using the existing `DELETE` route when appropriate; note that complete media purging is not guaranteed.

**These steps describe a working REST flow.** Streaming video, RTSP ingestion, and time-intent routing are not implied by current REST tests.

### 7.2 Planned live-video flow — NOT IMPLEMENTED / NOT INTEGRATION-TESTED

1. Flutter calls the **existing** `POST /api/v1/sessions` and retains the real ID.
2. Flutter publishes its camera video to **MediaMTX using WebRTC/WHIP**. This uses the MediaMTX service/protocol, **not** a new FastAPI `/frames` or `/webrtc/offer` route.
3. A session-to-stream association, agreed by both developers, lets the Python backend locate that session's MediaMTX stream. **No mapping scheme or start/stop REST routes are implemented or finalized.**
4. **Python (Student 1)** opens the stream using **RTSP**, samples selected frames at a measured, CPU-sustainable cadence, and reuses the existing frame processing/persistence functions after refactoring. Save frame timestamps and `session_id` consistently.
5. The existing `POST /api/v1/questions` takes question text from Flutter. Planned backend retrieval chooses a recent frame for current-scene questions, a timestamp-near frame for historical questions, or a CLIP match for semantic-memory questions. The endpoint's existing request and response fields should remain stable unless the contract is explicitly revised.
6. The backend sends the selected saved JPEG and question to Gemini, returns JSON, and Flutter reads the answer aloud.
7. The React dashboard may display the live stream from **MediaMTX WHEP or a compatible player**, while using FastAPI REST to display stored-frame history/status. Live dashboard playback is not provided by `GET /api/v1/frames`.
8. On disconnect/stop, the client stops publishing and the backend RTSP reader terminates/reconnects according to an agreed lifecycle policy. Treat stream URLs, session isolation, permissions, and retention as security-sensitive.

**Compatibility fallback:** Keep `POST /api/v1/frames` available for manual upload, smoke testing, or an explicitly designed fallback. Do **not** simultaneously upload every video frame over REST and send it through MediaMTX by default.

---

## 8. Planned integration additions — **NOT IMPLEMENTED**

The routes and protocols described in this section are **proposals only** and must not be called until Student 1 implements and tests them and updates this contract. **`POST /api/v1/questions` is already implemented and is documented in Section 5.9, not here.**

### 8.1 Flutter → MediaMTX (WHIP) → Python (RTSP) — PLANNED

The agreed **target architecture**, not an assertion of completed integration, uses **Flutter/Dart** on the Motorola Moto G 5G (2023), **WebRTC/WHIP** for upstream video transport, **MediaMTX** as the media server, and a **Python RTSP consumer** inside the backend. We are **not planning a custom `aiortc` WebRTC receiver or custom FastAPI SDP offer endpoint** unless the architecture is intentionally changed later.

**Proposed video and question paths:**

```text
VIDEO PATH (planned)
Motorola camera → Flutter flutter_webrtc → WebRTC/WHIP publish → MediaMTX
    ├── RTSP output → Python ingest/selected-frame sampler → existing YOLO/EasyOCR/CLIP
    │                 → saved JPEG + PostgreSQL/pgvector (session-scoped)
    └── WHEP / compatible playback → React dashboard live player

QUESTION PATH (existing REST + planned smarter retrieval)
Flutter speech-to-text → POST /api/v1/questions (question text + session_id + language)
    → selected stored JPEG → Gemini Vision → JSON answer → Flutter text-to-speech
```

**Responsibility assignment:**

| Component | Owner | Status in this project |
|---|---|---|
| Flutter camera, permissions, accessible UI, speech-to-text and text-to-speech | Student 2 | Planned/client implementation not yet verified |
| WebRTC/WHIP publisher and MediaMTX installation/configuration, including RTSP availability | Student 2 | Planned/client-side integration not yet verified |
| React dashboard and MediaMTX playback via WHEP/compatible method | Student 2 | Planned/not yet verified |
| Python RTSP stream connection, frame extraction, sampling, reconnection | Student 1 | **Not implemented** |
| YOLO/OCR/CLIP, PostgreSQL storage, Gemini REST answering | Student 1 | **Implemented for JPEG uploads**; shared processing refactor for live frames pending |
| Stream name ↔ session ID mapping, end-to-end security/network testing | Both | **To define and test** |

**What the parties must agree before streaming integration:**

- The **MediaMTX publish URL/path** and **RTSP read URL/path**, including which host is reachable from phone, laptop/backend and dashboard; do not hardcode sample IP addresses as real endpoints.
- A reliable **stream-to-`session_id` binding**, including validation that an incoming stream belongs to the same session used for `/questions`. A stream path must not be treated as authentication by itself.
- Stream creation/disconnection/reconnection, deletion behavior, stale-stream detection and how the Python RTSP reader is started and stopped. Stream-control REST endpoints are **not implemented** and should only be added if required.
- WHIP/WHEP/browser compatibility, network ports, ICE/NAT/firewall behavior, CORS where applicable, and secure access. Do not publish an unauthenticated development setup to the internet.
- Frame sampling, maximum processing backlog, JPEG persistence, timestamp source, retention and maximum acceptable end-to-end answer latency. Measure performance on the actual CPU-only laptop; do not promise a fixed 5 Hz or 1 fps processing rate.

**Important boundary:** MediaMTX transports video; it does **not** call FastAPI `/api/v1/frames` or automatically run YOLO. The Python RTSP ingestion worker must explicitly extract and submit selected video frames into the same internal backend processing/storage pipeline used by the existing JPEG endpoint. The 9 implemented REST endpoint paths remain unchanged.

**Non-streaming fallback:** `POST /api/v1/frames` still accepts a single JPEG via multipart `session_id` + `image`. It is a test/fallback route, not a WHIP endpoint.

### 8.2 Time-aware and intent-aware frame selection — PLANNED

- **Current-scene questions** ("What is in front of me?", "Is the door open?"): use the newest *sufficiently fresh* camera frame, or explicitly report that no fresh frame is available. Never quietly substitute an older CLIP match as though it were current.
- **Historical-time questions** ("What was ahead five minutes ago?"): filter frames around the requested time.
- **Semantic-memory questions** ("Where did I see a bottle?"): search CLIP embeddings with pgvector.
- **Combined time + semantics**: filter by a meaningful time window and rank eligible frames by semantic similarity.
- **Capture timestamps**: design a device capture-time field and its validation/storage semantics separately from backend receipt/save time. Do not assume `POST /api/v1/frames` already supports this field.
- **Multilingual retrieval**: the current CLIP text model is English-oriented; French retrieval succeeded once but Arabic and broad French ranking require evaluation. Translation to English for retrieval is a potential enhancement, not existing behavior.

These changes require backend routing/query logic (and potentially new API fields), not a modification inside CLIP itself. Flutter should never invent unsupported fields.

### 8.3 Question history / dashboard — PLANNED

The project also requires a web dashboard showing live stream, status, a recent-frame timeline, and past questions and answers. The backend does **not** currently persist a queryable question history or expose dashboard analytics endpoints.

A possible future history route, **NOT IMPLEMENTED**, is:

`GET /api/v1/questions?session_id=<REAL_SESSION_ID>`

Its response, pagination, retention and access controls have **not been finalized**. Do not build client logic against a proposed schema without joint agreement. The current implemented question route is **POST** only.

---

## 9. Retention, privacy, security, and limitations

1. **30-minute visual-memory policy:** Saved frames become eligible for cleanup when `saved_at <= now - 30 minutes`. The cleanup task runs when FastAPI runs; actual deletion is not guaranteed at the exact 30-minute instant. It deletes selected expired JPEGs and matching PostgreSQL rows. A real 26-frame import was observed to disappear from PostgreSQL and the JPEG folder after the retention period. Retrieval endpoints also exclude expired rows even before cleanup.
2. **No automatic session expiry:** Frame cleanup does not remove all session records. `active_sessions` is therefore not a live-user count.
3. **No full delete-session guarantee yet:** The session deletion route is not a verified purge of all associated visual files and analysis.
4. **No client authentication or image-access control yet:** Use only consenting test participants and a controlled development network. Never expose database credentials, model API keys, or other secrets in client code.
5. **No face recognition** is part of the implemented backend. Do not infer identities from camera frames.
6. **No live sharpness/duplicate rejection:** `frame_selector.py` and the local `video_import.py` utility exist, but the HTTP upload endpoint processes each accepted image without automatically skipping blurred/duplicate frames.
7. **No original camera timestamp yet:** `captured_at` is presently populated at backend save time; time filters currently operate on this value. The planned RTSP worker can initially record an explicit backend-observation timestamp, but that must not be mislabeled an original camera capture time; true device timestamps need a deliberate, tested design.
8. **No Arabic OCR:** `ar` is accepted for session metadata, but EasyOCR currently loads only English/French.
9. **No guaranteed object recognition correctness:** YOLO is limited by its pretrained classes and can mislabel items. An empty detection or OCR response is a legitimate result.
10. **No browser CORS policy yet:** Coordinate backend configuration for cross-origin browser integration before treating a cross-origin dashboard as supported.
11. **Embeddings and retention:** The current `clip_embedding` is a column on the frame row, so deleting that row removes its stored vector. Semantic retrieval excludes expired rows before physical cleanup. Gemini requests currently transmit selected original JPEGs to an external AI provider; **local 30-minute retention does not determine Google's provider-side data retention**. Future question history, image-access logs and analytics require explicit retention rules.
12. **Current-scene freshness is not guaranteed yet:** Questions use CLIP similarity rather than latest-frame/time-aware retrieval. Do not represent an older answer as the user's current surroundings.
13. **AI uncertainty is not a safety certification:** `uncertain: false` reflects the model's generated status, not proof of correctness. Never assert that a path, doorway or obstacle is safe.
14. **Live-stream integration is not implemented in this backend:** The target is Flutter WHIP → MediaMTX → Python RTSP ingestion, with MediaMTX dashboard playback. The RTSP worker, reliable stream/session association, device capture timestamps, streaming authentication and end-to-end validation are not implemented or verified.

---

## 10. Coordination rules and acceptance criteria

**Stable today:** The **nine** implemented methods/paths and their current request/response field names as documented in Section 5. Client implementations should rely on these fields, not on future example fields.

**Before adding or changing an endpoint:** Agree on method, URL, request body/parts, types, response JSON, errors, authorization, timestamp meaning, and retention. Update this document and verify the working endpoint using FastAPI `/docs` and a real integration request.

**Practical acceptance tests for the currently implemented integration:**

- Health endpoint can be reached from the client device or environment.
- Session creation returns `201` and a real, unique `session_id`.
- Uploading a valid JPEG with the correct `session_id` returns `201`, numeric `frame_id`, `objects` array and `ocr_text` string.
- Invalid session produces `404`; wrong image format produces `415`; oversize image produces `413`; missing required fields produce `422`.
- `GET /status` returns a readable backend/database state.
- The client handles timeout, network failure, non-JSON errors, empty detections/OCR, and session deletion without claiming that all visual files are immediately erased.
- Retrieval: `GET /frames` returns only unexpired frames from the requested session; time filters include the matching timestamp; `GET /frames/{id}/image` returns the original JPEG for the matching session, and `404` for wrong sessions, missing images, or expired frames.
- Semantic search: `POST /frames/search` returns ranked eligible frames in the requested session, validates `query` and `limit`, returns empty results appropriately, and does not expose missing/expired embeddings. **Manual Swagger ranking tests have passed; no new semantic-search-only automated test was reported in the last reviewed v1.4 baseline.**
- Questions: `POST /api/v1/questions` returns `200` with text answer, `language`, `uncertain`, `frame_ids` and `created_at`; handles no-image fallback (`200`, `frame_ids: []`), bad session (`404`), invalid body (`422`), and provider failure (`503`). Six mock-based backend tests were reported passing, but Flutter has not called this endpoint yet.
- Flutter/MediaMTX/RTSP: verify session creation on Motorola, WHIP video publication, MediaMTX stream readiness, Python RTSP ingestion, stored-frame association to the correct session, fresh-frame versus historical retrieval, microphone/STT/TTS accessibility, and WHEP dashboard playback separately. None should be marked implemented merely because the REST backend tests pass.

---

## 11. Version and change history

**v1.6 — 19 November 2026:** Replaced the earlier proposed direct Python `aiortc` WebRTC receiver with the **planned MediaMTX-based design**: Flutter WHIP publisher → MediaMTX server → Python RTSP sampler/AI ingestion, plus MediaMTX live playback for the React dashboard. Clarified Student 2 vs Student 1 responsibilities, stream/session mapping, REST vs streaming separation, speech-to-text and text-to-speech flow, CPU cadence/retention concerns, and current-scene/history routing plans. Preserved **all nine implemented REST endpoint methods, paths, and request/response schemas unchanged**. This is documentation of an integration plan, **not** confirmation that live video ingestion works.

**v1.5 — 17 November 2026:** Promoted **`POST /api/v1/questions`** from PLANNED to **IMPLEMENTED** and documented request/response fields, supported languages, single-JPEG Gemini evidence, semantic top-three candidate lookup, localized no-image fallback, uncertainty semantics, and HTTP `404`/`422`/`503` handling. Updated automated-test count from 27 to **33 reported passing**, including six question tests. Updated the client end-to-end sequence to include question answering. Added **Flutter + WebRTC architecture as planned only**, along with time-aware retrieval, camera timestamps, stream-to-processing bridging, security and integration requirements. Original v1.4 endpoint details remain the baseline for existing REST routes.

**v1.4 — 16 November 2026:** Documented the **eighth implemented endpoint**, `POST /api/v1/frames/search`, including exact JSON fields, validation, `200` response schema, ranked cosine metrics, 30-minute/session filtering, and error behavior. Updated uploads to reflect best-effort OpenCLIP ViT-B-32 embedding into PostgreSQL pgvector `vector(512)`. Recorded successful real chair/bottle and people/activity semantic-ranking demonstrations and **27 existing passing tests** (no new dedicated search tests yet). Clarified the voice-first Android flow, optional image retrieval, and the planned (not yet callable) **Gemini Flash** questions endpoint.

**v1.3 — 15 November 2026:** Marked `GET /api/v1/frames` and `GET /api/v1/frames/{frame_id}/image` IMPLEMENTED. Documented exact query parameters, time filtering and timezone requirements, successful JSON/binary responses, session-specific JPEG access, 30-minute retrieval cutoff, `404` and validation behavior, five new automated tests (27 passing total), and successful real Swagger retrieval. Updated client integration sequence and retention verification.

**v1.2 — 12 November 2026:** Made this an implementation-first, **client-technology-neutral** contract. Detailed the five real endpoints, exact multipart field names, JSON response types, error handling, session lifecycle, connectivity, browser CORS limitation, CPU processing, current PostgreSQL storage, real video-import versus live-frame-selection behavior, retention limitations, and planned AI/retrieval interfaces. Clarified that the backend does **not** guarantee full frame-file deletion when a session is deleted.

**v1.1:** Replaced outdated SQLite/FAISS references with PostgreSQL/CLIP/pgvector and added the working `POST /frames` endpoint. Previous draft used Android-specific implementation language.

**v1.0:** Initial proposed interface. Some routes in that draft were not yet built.

**Contract status:** Ready to share with the Flutter developer as an **integration reference for the nine reported implemented REST endpoints** and a **clearly labeled proposed MediaMTX integration plan**. This revision was based on the uploaded v1.5 contract and conversation decisions; no new source audit or live-stream test was performed. Cross-check actual endpoints using the running server's `/openapi.json` or `/docs`. Python RTSP ingestion, stream/session association, capture timestamps, temporal retrieval and dashboard playback remain subject to implementation and testing.
