# AI Vision Assistant

**Your world, described aloud.**

University project — Multimedia Database and Image Processing  
Université Antonine | Academic year 2026–2027  
Developed by Jad and Sara.

## Overview

AI Vision Assistant is an assistive application designed to help people with visual impairments access information about their surroundings through voice interaction. It combines live camera streaming, image processing, short-term visual memory and AI-generated spoken answers.

Users can ask about their current surroundings or search for objects and scenes captured earlier in the same session. A web dashboard provides live monitoring and access to saved visual evidence.

## Main features

- **Mobile app:** Flutter Android interface with large, high-contrast controls, English/French language selection, live camera preview, speech-to-text and text-to-speech.
- **Live streaming:** WebRTC/WHIP publishing to MediaMTX, with RTSP ingestion by Python and browser playback for the React dashboard.
- **Image processing:** YOLO11s object detection, EasyOCR text recognition and CLIP image embeddings.
- **Visual memory:** PostgreSQL and pgvector for session-based, temporal and semantic retrieval, with approximately 30 minutes of retained frame history.
- **AI question answering:** Retrieval of relevant JPEG evidence followed by Gemini Vision analysis and spoken responses.
- **Monitoring dashboard:** Live video, saved frames, timestamps, detected objects, OCR results, semantic image search, Ask AI and session synchronization.

## System architecture

### Video ingestion

```mermaid
flowchart LR
    A[Flutter camera] -->|WebRTC / WHIP| B[MediaMTX]
    B -->|RTSP| C[Python receiver]
    C --> D[YOLO11s / EasyOCR / CLIP]
    D --> E[(PostgreSQL + pgvector)]
    D --> F[Local JPEG storage]
    B -->|WebRTC playback| G[React dashboard]
```

The Python receiver decodes the continuous video stream and targets a sampling interval of one second. Each selected frame is analyzed by the AI pipeline. JPEG files are saved locally, while PostgreSQL stores their paths, session IDs, timestamps, object and text metadata, and CLIP embeddings. The actual processing rate depends on hardware and inference time.

### From question to spoken answer

```mermaid
flowchart TD
    A[Flutter: user asks a question] --> B[FastAPI: receives question text]
    B --> C[Python: retrieves the relevant saved image]
    C --> D[Gemini: analyzes the image and question]
    D --> E[Python and FastAPI: return the answer as JSON]
    E --> F[Flutter: reads the answer aloud]
```

**How it works:**

1. Flutter converts speech into text and sends the question and session ID to FastAPI (`POST /api/v1/questions`).
2. Python chooses the retrieval method, searches PostgreSQL and reads the selected JPEG from local storage.
3. Python sends the JPEG and question to the Gemini API, which generates a text answer.
4. Python places that answer in the `answer` field of the response. FastAPI returns the JSON to Flutter.
5. Flutter extracts the answer and speaks it using text-to-speech.

FastAPI is part of the Python backend. It handles communication with Flutter, while Python handles retrieval and the Gemini API call. For semantic image searches, CLIP and pgvector identify relevant saved frames. The React dashboard can display those results without calling Gemini.

## Supported question types

| Type | Example | Retrieval method |
| --- | --- | --- |
| Current scene | What is in front of me right now? | Latest fresh frame |
| Historical | What did I see one minute ago? | Timestamp filtering |
| Semantic | Where did I see my laptop? | CLIP + pgvector similarity |
| Historical + semantic | Did I see a laptop one minute ago? | Time filtering + semantic similarity |

These are example question formats. Answers depend on the frames available in the active session and the quality of visual evidence.

## Technology stack

| Component | Technologies |
| --- | --- |
| Android application | Flutter, Dart, WebRTC, speech-to-text, text-to-speech |
| Streaming | MediaMTX, WHIP, RTSP, WebRTC browser playback |
| Backend | Python, FastAPI, Uvicorn, OpenCV |
| Image processing | YOLO11s, EasyOCR, OpenCLIP (ViT-B-32) |
| Database | PostgreSQL, pgvector |
| Answer generation | Google Gemini Vision API |
| Web dashboard | React, Vite |
| Testing | pytest, FFmpeg, real-device integration |

## Repository structure

```text
Multimedia-AI-Vision-Assistant/
├── android-app/    # Flutter Android application
├── backend/        # FastAPI, RTSP ingestion, AI models and database logic
├── dashboard/      # React monitoring dashboard
├── docs/           # API contract and project documentation
└── README.md
```

## REST API

Base path: `/api/v1`

| Method | Endpoint | Purpose |
| --- | --- | --- |
| GET | `/health` | Health check |
| GET | `/status` | Backend and database status |
| POST | `/sessions` | Create a session |
| DELETE | `/sessions/{session_id}` | End/delete a session |
| POST | `/frames` | Submit a JPEG through HTTP |
| GET | `/frames` | List retained frames for a session |
| GET | `/frames/{frame_id}/image` | Retrieve a saved JPEG (requires session ID) |
| POST | `/frames/search` | Semantic image search |
| POST | `/questions` | Retrieve visual evidence and generate an answer |

For request and response details, see the [API contract](docs/API_CONTRACT.md). FastAPI also provides interactive Swagger documentation at `/docs`.

## Running the integrated prototype

The following commands describe the tested Windows-based launch workflow for an already configured development environment. Replace the example placeholders with your actual network addresses and newly generated session ID.

### Prerequisites

- Python virtual environment with the backend dependencies and AI models installed.
- PostgreSQL with pgvector, an initialized project database and configured connection settings.
- Valid Gemini API credentials configured privately on the backend.
- MediaMTX, Flutter/Android development tools and Node.js/npm for the dashboard.
- Android phone and both laptops connected to a mutually reachable local network; internet access for Gemini.

### 1. Start FastAPI

From the repository root on the backend laptop:

```powershell
.\.venv\Scripts\python.exe -m uvicorn backend.app.main:app --host 0.0.0.0 --port 8000
```

Open `http://127.0.0.1:8000/docs` to inspect the API. The mobile application connects using the backend laptop's local IP address, not `0.0.0.0`.

### 2. Start MediaMTX

Start the configured MediaMTX server on the streaming laptop, using the `camera` stream path. The tested setup uses port `8889` for WHIP/WebRTC and `8554` for RTSP.

### 3. Launch the Flutter application

From the Flutter project directory, with the Android device connected:

```powershell
flutter run --dart-define=USE_REAL_API=true --dart-define=BACKEND_URL=http://BACKEND_IP:8000 --dart-define=WHIP_URL=http://STREAMING_IP:8889/camera/whip
```

Use the existing local configuration for the dashboard session bridge when automatic session synchronization is needed. Start a new session and begin live streaming in the mobile app.

### 4. Start Python RTSP ingestion

In a separate backend terminal, use the new session ID returned by FastAPI:

```powershell
.\.venv\Scripts\python.exe -m backend.tools.rtsp_ingest --url rtsp://STREAMING_IP:8554/camera --session-id NEW_SESSION_ID --interval 1
```

The RTSP worker is started separately; creating a Flutter session does not automatically launch it. Restart the worker with the new session ID when starting a new recording session.

### 5. Start the React dashboard

From the dashboard project directory, configure its backend, MediaMTX and session-bridge settings for your local deployment. With the dependencies installed, start the Vite development server:

```powershell
npm run dev
```

Open the address printed by Vite. Select the active session manually if automatic session synchronization is unavailable.

## Testing and validation

- **Internal testing:** Automated backend tests and individual component checks were used to validate functionality.
- **Independent backend testing:** A local MP4 was published using FFmpeg to a local MediaMTX server, simulating live streaming before integration with the mobile application.
- **Real-device integration:** The Motorola Android phone and two laptops were connected to a shared hotspot to test video streaming, frame processing, visual-memory retrieval, spoken answers and dashboard functionality.

## Limitations and privacy

- This is a local-network university prototype, not a production-ready navigation or safety system.
- Sampling and AI processing can miss brief events; retrieval and generated answers are not always accurate. Some visual-memory questions may return uncertain or incorrect answers.
- Visual memory is limited to retained session frames. Semantic similarity is not proof that an object was present.
- Gemini requires internet access and a configured API key. The local frame retention window does not define the cloud provider's data-retention policy.
- Session synchronization does not imply persistent or shared question history across mobile and dashboard clients.
- The project does not perform face recognition. Use consenting participants and avoid committing private frames, database dumps, credentials or local environment files.

## Team contributions

| Jad — Backend & AI | Sara — Frontend & streaming |
| --- | --- |
| Python RTSP receiver and frame sampling | Flutter Android application and accessibility |
| YOLO11s, EasyOCR and CLIP integration | WebRTC/WHIP publishing and MediaMTX |
| PostgreSQL and pgvector | Speech-to-text and text-to-speech |
| FastAPI, question routing and Gemini integration | React dashboard and session synchronization |

Both team members contributed to system integration and real-device testing.
