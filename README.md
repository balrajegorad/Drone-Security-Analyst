# Drone Security Analyst

A Python prototype for property security monitoring using simulated drone telemetry and recorded MP4 footage. It indexes sampled frames, tracks entities, applies security rules and answers questions using session-scoped evidence.

## Quick start (Windows PowerShell)
Prerequisites: Python 3.12 recommended for a fresh environment (not independently integration-tested), PostgreSQL with pgvector installed on the server, Ollama, and sufficient memory for Qwen3-VL 8B. Run from the repository root. Existing working environments can be reused.

```powershell
py -3.12 -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
ollama pull qwen3-vl:8b-instruct
```
Create a PostgreSQL database named `drone_security` (or use your existing database). Copy `.env.example` to `.env` and replace the database credentials. URL-encode special characters in the password. Ensure Ollama and PostgreSQL are running.

```powershell
Copy-Item .env.example .env
python -m app.database.init_db
python -m unittest discover -s tests -p "test_*.py" -v
uvicorn app.main:app
```
In a second activated terminal:
```powershell
streamlit run frontend.py
```
Open http://localhost:8501. API documentation: http://localhost:8000/docs. Never use `--reset` on a database containing evidence you need. Avoid auto-reload during jobs.

## Demo workflow
1. Click **Run simulated property day**, select the newly created session and inspect the 20 frames, 20 observations, six entities and seven expected alerts.
2. Search Events for `truck`; search Frames for `blue truck at garage`.
3. Ask the analyst: `How many times did the blue truck enter today?` then `When and where was it seen?` and `Was there any suspicious person at night?`.
4. Upload a short MP4 using **Analyze Video in Background**. Optionally supply the true capture start as ISO 8601 with timezone. Inspect progress, observations and entity records. Do not invent capture timestamps.

## API examples
Use Swagger or PowerShell `Invoke-RestMethod`. Replace 10 with the newly created session ID. The date below matches the historical demonstration, not necessarily a fresh simulation.
```powershell
Invoke-RestMethod 'http://localhost:8000/api/search/events?session_id=10&object_query=truck'
Invoke-RestMethod 'http://localhost:8000/api/search/events?session_id=10&start=2026-11-27T00:00:00%2B05:30&end=2026-11-27T03:00:00%2B05:30'
Invoke-RestMethod 'http://localhost:8000/api/search/frames?session_id=10&query=blue%20truck&limit=5'
```
Event time filtering returns linked frame IDs; the semantic frame endpoint itself does not expose start/end filters. Verify these queries locally before recording.

## Architecture and design
- `app/services/scenario_simulator.py`: scripted text frames and telemetry.
- `video_processor.py`, `vlm_service.py`, `video_analysis_service.py`: sample MP4 frames, extract structured observations using local Ollama.
- `pipeline_service.py`, `entity_memory.py`, `alert_service.py`: shared ingestion, entity tracking and deterministic security rules.
- `app/database/`: SQLAlchemy models and PostgreSQL/pgvector storage.
- `app/agent/`: LangGraph planning, retrieval, deterministic answers, optional guarded phrasing and conversation memory.
- `app/api/`: FastAPI endpoints; `frontend.py`: Streamlit dashboard.
- `video_jobs.py`: in-process background job registry; not a durable distributed queue.

See `docs/ARCHITECTURE.md` and `docs/TESTING.md` for details. Qwen3-VL was selected for local image-to-structured-text analysis; MiniLM provides 384-dimensional text embeddings. The hash embedding option is for offline testing only; do not mix embedding backends in the same index without rebuilding it. YOLO11n/ByteTrack is an optional experiment, disabled for the stable demo. Install `ultralytics lap` separately if experimenting.

## Results and limitations
The historical simulation generated the required truck log and loitering alert. Recorded-video runs stored 56/56 and 24/24 sampled observations but generated no security alerts. A five-second interval reduces workload but may miss short events. Uploaded video locations are unknown without calibrated zones; an empty zone map does not establish intrusion. Capture-time proxies are not proof of nighttime activity. The live camera prototype is not part of the stable baseline. No production real-time latency or detection accuracy claim is made.

## AI-assisted development
ChatGPT assisted with architecture, Python implementation and revisions, prompts, regression tests, troubleshooting and documentation. The candidate ran the local application, provided screenshots and exports, and evaluated experiments. Review and personalize this account before submission; do not claim use of tools not actually used.

## Submission
Keep the repository private, exclude credentials and local data, and invite assignments@flytbase.com. Add the actual demo video URL to the report and verify access. Do not upload the confidential assignment prompt.
