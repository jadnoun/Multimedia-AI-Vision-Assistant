# API Contract v1
## Multimedia Database – AI Vision Assistant

This document defines how the Android application communicates with the Python FastAPI backend.

---

## 1. Purpose

The Android app is responsible for:
- camera capture
- microphone / speech-to-text
- text-to-speech
- user interface

The Python backend is responsible for:
- receiving requests from Android
- analyzing frames using OpenCV, YOLO and OCR
- storing multimedia data in SQLite
- semantic search with CLIP and FAISS
- generating grounded answers with GPT vision

This API contract ensures both sides communicate in a clear and stable way.

---

## 2. Base URL

During local development, the backend will run on the laptop.

Example:

`http://<LAPTOP-IP>:8000`

Examples:
- `http://192.168.1.5:8000`
- `http://10.0.2.2:8000` (Android emulator special case if needed)

All endpoints below are relative to:

`/api/v1`

---

## 3. General Rules

### 3.1 Data format
- Request body format: JSON
- Response body format: JSON
- Character encoding: UTF-8

### 3.2 Time format
- Timestamps should use ISO 8601 format in UTC when possible

Example:
`2026-11-03T14:22:00Z`

### 3.3 Language codes
The system initially supports:
- `en` = English
- `fr` = French
- `ar` = Arabic

### 3.4 Session-based behavior
Android should create or use a session ID so the backend can associate:
- received frames
- saved memory
- user questions
- answers

### 3.5 Visual memory retention
The backend stores selected useful frames for **30 minutes** only.

After 30 minutes, old frames and linked metadata may be deleted automatically.

---

## 4. Standard Response Rules

### 4.1 Success response
A successful request returns:
- HTTP status code 200, 201 or another success code
- JSON response body

### 4.2 Error response format
If an error occurs, the backend should respond in this general format:

```json
{
  "error": true,
  "message": "Human-readable explanation of the error"
}

```

Example error response:

```json
{
  "error": true,
  "message": "Session not found"
}
```

---

## 5. API Endpoints

### 5.1 Health Check

**Method:** GET

**Endpoint:** `/api/v1/health`

**Purpose:** Check whether the Python backend is running.

**Request body:** None

**Example response:**

```json
{
  "status": "ok",
  "service": "Multimedia AI Vision Assistant Backend"
}
```

---

### 5.2 Create Session

**Method:** POST

**Endpoint:** `/api/v1/sessions`

**Purpose:** Create a session for the Android device.

**Request:**

```json
{
  "device_name": "Samsung J7",
  "language": "en"
}
```

**Response (201 Created):**

```json
{
  "session_id": "session_001",
  "language": "en",
  "created_at": "2026-11-03T14:30:00Z"
}
```

**Fields:**
- `device_name`: optional string
- `language`: required string (`en`, `fr`, or `ar`)
- `session_id`: backend-generated unique identifier

---

### 5.3 Get Backend Status

**Method:** GET

**Endpoint:** `/api/v1/status`

**Purpose:** Retrieve backend status for Android and the dashboard.

**Response:**

```json
{
  "backend": "running",
  "database": "connected",
  "retention_minutes": 30,
  "active_sessions": 1
}
```

---

### 5.4 Submit User Question

**Method:** POST

**Endpoint:** `/api/v1/questions`

**Purpose:** Android sends the user's spoken question after converting it to text.

**Request:**

```json
{
  "session_id": "session_001",
  "question": "What was written on the door?",
  "language": "en"
}
```

**Response:**

```json
{
  "answer": "The sign on the door says Library.",
  "language": "en",
  "uncertain": false,
  "frame_ids": [12],
  "created_at": "2026-11-03T14:31:00Z"
}
```

**Response fields:**
- `answer`: string containing the generated answer
- `language`: language code
- `uncertain`: boolean indicating weak evidence
- `frame_ids`: IDs of supporting visual frames
- `created_at`: response timestamp in UTC

**Example when evidence is insufficient:**

```json
{
  "answer": "I'm not sure. The image was not clear enough.",
  "language": "en",
  "uncertain": true,
  "frame_ids": [],
  "created_at": "2026-11-03T14:31:20Z"
}
```

The assistant must never claim that a situation is safe.

---

### 5.5 Retrieve Question History

**Method:** GET

**Endpoint:** `/api/v1/questions?session_id=session_001`

**Purpose:** Retrieve previous questions and answers.

**Response:**

```json
{
  "session_id": "session_001",
  "items": [
    {
      "question_id": 1,
      "question": "What was written on the door?",
      "answer": "The sign on the door says Library.",
      "language": "en",
      "uncertain": false,
      "created_at": "2026-11-03T14:31:00Z"
    }
  ]
}
```

---

### 5.6 Retrieve Stored Frames

**Method:** GET

**Endpoint:** `/api/v1/frames?session_id=session_001`

**Purpose:** Retrieve selected saved frames from the last 30 minutes.

**Response:**

```json
{
  "session_id": "session_001",
  "retention_minutes": 30,
  "items": [
    {
      "frame_id": 12,
      "timestamp": "2026-11-03T14:29:50Z",
      "image_url": "/api/v1/frames/12/image",
      "ocr_text": "LIBRARY",
      "objects": ["door", "sign"]
    }
  ]
}
```

The image URL refers to a backend endpoint rather than a local Windows file path.

---

### 5.7 Retrieve Frame Image

**Method:** GET

**Endpoint:** `/api/v1/frames/{frame_id}/image`

**Purpose:** Return the stored JPEG image for an authorized request.

**Response:**
- HTTP 200
- Content-Type: `image/jpeg`
- Binary JPEG content

If the frame has expired or does not exist, return HTTP 404.

---

### 5.8 Delete Session

**Method:** DELETE

**Endpoint:** `/api/v1/sessions/{session_id}`

**Purpose:** End a session and clear its temporary data.

**Response:**

```json
{
  "message": "Session deleted successfully",
  "session_id": "session_001"
}
```

---

## 6. Streaming Contract

Live video streaming will be documented separately in:

`docs/STREAMING_CONTRACT.md`

The streaming contract must define:
- WebRTC signaling
- Video connection establishment
- Session identification
- Frame timestamps
- Connection and disconnection behavior
- Fallback streaming strategy

Streaming implementation details are not yet finalized.

---

## 7. Development and Integration Rules

### 7.1 Mock Responses

During initial development, FastAPI may return predefined responses.

This allows the Android developer to test networking before the AI pipeline is complete.

### 7.2 Stable API Fields

Both developers must use the field names defined in this document.

Any breaking changes must be agreed upon and documented before implementation.

### 7.3 Error Handling

The backend should use appropriate HTTP status codes:

- `400`: Invalid request
- `404`: Session or frame not found
- `422`: Request validation error
- `500`: Internal backend error
- `503`: Required service unavailable

The standard error format in Section 4 is our proposed application format. FastAPI's default validation errors must be adapted if we decide to use this format consistently.

### 7.4 Privacy and Safety

- No face recognition.
- Test only with consenting participants.
- Never expose API keys to Android.
- Do not claim that an environment is safe.
- Admit uncertainty when visual evidence is weak.
- Expire selected frames after 30 minutes.
- Delete expired image files and linked database/search records.

### 7.5 Testing

Each endpoint should be tested independently before Android integration.

The backend developer will provide examples that the Android developer can use to verify requests and responses.

---

## 8. API Summary

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/api/v1/health` | Health check |
| POST | `/api/v1/sessions` | Create session |
| GET | `/api/v1/status` | Backend status |
| POST | `/api/v1/questions` | Submit question |
| GET | `/api/v1/questions` | Question history |
| GET | `/api/v1/frames` | Frame history |
| GET | `/api/v1/frames/{frame_id}/image` | Retrieve JPEG |
| DELETE | `/api/v1/sessions/{session_id}` | Delete session |

---

## 9. Contract Status

**Version:** 1.0 Draft

**Backend Developer:** Student 1

**Android Developer:** Student 2

**Visual Memory Retention:** 30 minutes

**Status:** Pending joint approval.

The streaming contract, language priorities, authentication rules, and final error behavior must be agreed upon before freezing API Contract v1.
