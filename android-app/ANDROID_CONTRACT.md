# Android Application Contract — AI Vision Assistant

**Status:** Draft v0.1 — for review with Jad  
**Owner:** Sara (Flutter Android app)  
**Companion specification:** Backend `API_CONTRACT.md` v1.6 (authoritative for HTTP routes and JSON schemas)  
**Target:** Motorola Moto G 5G (2023), Android 14; Flutter/Dart

## 1. Purpose and ownership

The Android app is the accessible interface for a visually impaired user. It captures and publishes camera video, converts spoken questions into text, sends them to the backend, and speaks the answers aloud.

**Sara owns:** Flutter interface, Android camera/microphone permissions, speech-to-text (STT), text-to-speech (TTS), WHIP/WebRTC publisher, session lifecycle and API client integration, mock API implementation, and user-facing error handling.

**Jad owns:** FastAPI endpoints, server-side frame processing and retention, AI answer generation, PostgreSQL/pgvector, and Python RTSP ingestion from MediaMTX.

**MediaMTX:** Configured by Sara; accepts the phone's WHIP/WebRTC video and exposes a stream that Jad can ingest over RTSP. The React dashboard consumes live video through WHEP; it does not receive live camera frames through the questions API.

## 2. End-to-end flow

1. User opens the app and chooses English or French.
2. App calls `POST /api/v1/sessions` and stores the returned `session_id` for the current session.
3. User starts video. Flutter publishes the camera stream to the configured MediaMTX WHIP endpoint using WebRTC.
4. MediaMTX exposes the stream for Jad's server-side RTSP reader. **The stream-to-`session_id` association must be agreed with Jad before real integration.**
5. User presses the microphone control and asks a question. STT runs on the phone and produces question text.
6. App sends `POST /api/v1/questions` with the current `session_id`, question text, and language.
7. App displays the backend's `answer`, indicates uncertainty when `uncertain` is true, and speaks the returned answer using TTS.
8. On stopping the session, the app ends publishing, releases camera/microphone resources, and invokes the documented session close/delete behavior as appropriate.

**Important:** STT audio is not sent to the backend. The phone sends question *text* over HTTP. Continuous camera video uses WHIP, **not** repeated multipart image uploads.

## 3. Backend HTTP contract (reference only)

The backend `API_CONTRACT.md` v1.6 remains the source of truth. The Android app must not invent new routes or alter required field names.

### 3.1 Start session

`POST /api/v1/sessions`

```json
{
  "language": "en",
  "device_name": "Motorola Moto G 5G"
}
```

The app reads the returned `session_id` and reuses the actual ID in subsequent calls; hard-coded IDs are permitted **only in mock mode**.

### 3.2 Submit a question

`POST /api/v1/questions`

```json
{
  "session_id": "<session-id-returned-by-backend>",
  "question": "What is in front of me?",
  "language": "en"
}
```

Expected response fields defined by the existing contract include:

```json
{
  "answer": "<backend-generated-answer>",
  "language": "en",
  "uncertain": false,
  "frame_ids": [],
  "created_at": "<ISO-8601-UTC-timestamp>"
}
```

The app displays and speaks `answer` as returned. If `uncertain` is `true`, the UI must present the answer as uncertain; it must not turn it into a definitive safety claim.

### 3.3 Other documented endpoints

| Endpoint | Android app usage |
|---|---|
| `GET /api/v1/health` | Reachability/health check |
| `GET /api/v1/status` | Service status, if used in the app |
| `GET /api/v1/frames?session_id=...` | Optional frame history |
| `GET /api/v1/frames/{frame_id}/image?session_id=...` | Retrieve a documented frame image |
| `POST /api/v1/frames/search` | Optional frame search using the exact backend contract schema |
| `POST /api/v1/frames` | Test/fallback multipart JPEG upload **only**, not live-video transport |
| `DELETE /api/v1/sessions/{session_id}` | End/remove the session as documented |

No additional request/response fields are defined here for endpoints whose schemas must be read from `API_CONTRACT.md` v1.6.

## 4. Flutter API design and configuration

The mobile application will expose a **shared client interface** used by the screens/controllers and backed by two implementations:

- **Mock API client:** deterministic local responses and mock session IDs for development without Jad's laptop.
- **HTTP API client:** makes real calls to Jad's FastAPI server, parses the same models, and handles network failures.

The app code must switch between mock and HTTP clients through **centralized configuration**, without changing screens or response models. Configure at least:

- API base URL (backend host/port; no route duplication inside screens)
- WHIP publishing URL or base URL (MediaMTX)
- Mock-versus-HTTP mode
- UI / STT / TTS language (`en` and `fr`)

For real-device testing, `localhost` on the phone is **the phone itself**, not Jad's laptop. Use the reachable LAN IP address of the relevant development computer, on a trusted network.

## 5. Mobile user experience and accessibility

- High-contrast, large, labeled controls for **Start/Stop camera stream**, **Ask question**, **Speak/replay answer**, and **Language**.
- Clear visual and spoken status for camera, microphone, streaming, and backend connectivity.
- User-initiated speech recording; clear feedback while listening and while waiting for a response.
- Display the recognized question before or while submitting, when practical.
- Read short returned answers through TTS; allow stopping/replaying speech.
- Respect permission denial, missing microphone/camera, network loss, and server errors without crashing.
- Do not perform face recognition or claim an obstacle/path is “safe.” If evidence is insufficient, communicate uncertainty.

## 6. Streaming interface

**Publisher:** Flutter camera → WebRTC/WHIP → MediaMTX.  
**Server consumer:** MediaMTX → RTSP → Jad's Python ingestion pipeline.  
**Dashboard consumer:** MediaMTX → WHEP → React dashboard.

- Streaming and HTTP questions are independent transports that must refer to the same active session.
- Start and stop controls must release the camera/WebRTC peer connection and reflect the true connection state.
- Streaming addresses, path names, and session association are configuration/integration details; do not hard-code unconfirmed URLs or invent backend video endpoints.
- The backend decides how to sample, process, retain, and retrieve useful frames. The Android app does not implement YOLO, OCR, CLIP, or PostgreSQL processing.

## 7. Error and privacy behavior

- **No camera/microphone permission:** explain which permission is needed and offer retry.
- **No Internet/LAN access or backend unavailable:** show a connection error; do not fabricate an AI answer.
- **No live stream:** display a disconnected state and permit retry.
- **Backend `uncertain: true`:** preserve uncertainty when displaying/speaking the answer.
- **No usable frames:** show the backend's uncertainty or an explicit unavailable state; do not invent scene details.
- **Privacy:** stream only with user consent, avoid unnecessary local frame retention, and rely on backend retention policy (30 minutes per project plan). Use a trusted development LAN while HTTP/WHIP endpoints do not have production security controls.

## 8. Acceptance checklist

- [ ] Flutter app launches on the physical Motorola over USB.
- [ ] Accessible UI starts/stops a local camera preview and requests permissions correctly.
- [ ] Speech-to-text recognizes an English question and a French question.
- [ ] App can display and speak an answer using TTS in the selected language.
- [ ] Mock API flow creates a session and returns a sample answer with the agreed JSON model.
- [ ] Real API flow creates a session and submits a text question using contract v1.6.
- [ ] Backend error, timeout, and uncertain-answer cases are handled without crashes or invented content.
- [ ] Flutter publishes camera video to MediaMTX via WHIP; MediaMTX exposes it for RTSP ingestion.
- [ ] Real session-to-stream mapping is verified jointly with Jad.
- [ ] Configuration switches mock/real mode and server addresses without editing screen code.
- [ ] Changes are committed and pushed to `sara-frontend`; integration with `main` occurs by reviewed merge/pull request.

## 9. Items to confirm with Jad before finalizing

1. Exact MediaMTX stream path / WHIP URL and how it maps to the backend's `session_id`.
2. Backend address/port on the trusted integration LAN.
3. Any lifecycle requirements for stopping a stream versus deleting a session.
4. Exact request schemas for optional frame search/history features, from API contract v1.6.
5. Whether the team wants this document retained as `android-app/ANDROID_CONTRACT.md` or moved into `docs/`.

---

**Contract rule:** If this document conflicts with the existing backend `API_CONTRACT.md` v1.6 for an HTTP endpoint, the backend contract governs until both team members explicitly agree on a revision.
