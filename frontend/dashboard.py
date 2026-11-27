
# import json
# import uuid

# import requests
# import pandas as pd
# import streamlit as st

# # --------------------------------------------------
# # Page configuration
# # --------------------------------------------------

# st.set_page_config(
#     page_title="Drone Security Analyst",
#     page_icon="🚁",
#     layout="wide"
# )

# st.title("🚁 Drone Security Analyst")
# st.caption("AI-powered drone video monitoring and security analysis")

# # --------------------------------------------------
# # API configuration
# # --------------------------------------------------

# with st.sidebar:
#     st.header("Backend Configuration")

#     API_URL = st.text_input(
#         "FastAPI URL",
#         value="http://127.0.0.1:8000"
#     ).rstrip("/")

#     st.caption("Make sure your FastAPI server is running.")

#     if st.button("Check Backend Connection"):
#         try:
#             response = requests.get(
#                 f"{API_URL}/docs",
#                 timeout=5
#             )
#             if response.status_code == 200:
#                 st.success("Backend is reachable")
#             else:
#                 st.warning(f"Backend returned {response.status_code}")
#         except requests.RequestException as error:
#             st.error(f"Connection failed: {error}")


# # --------------------------------------------------
# # API helper functions
# # --------------------------------------------------

# def api_get(endpoint, params=None):
#     response = requests.get(
#         f"{API_URL}{endpoint}",
#         params=params,
#         timeout=60
#     )
#     response.raise_for_status()
#     return response.json()


# def api_post(endpoint, payload):
#     response = requests.post(
#         f"{API_URL}{endpoint}",
#         json=payload,
#         timeout=180
#     )
#     response.raise_for_status()
#     return response.json()


# def extract_list(data):
#     """Handle APIs returning either a list or a wrapped list."""

#     if isinstance(data, list):
#         return data

#     if isinstance(data, dict):
#         for key in ["items", "results", "data", "alerts",
#                     "sessions", "frames", "observations"]:
#             if isinstance(data.get(key), list):
#                 return data[key]

#     return []


# def show_table(data):
#     if data:
#         st.dataframe(
#             pd.json_normalize(data),
#             width="stretch",
#             hide_index=True
#         )
#     else:
#         st.info("No records available.")


# def show_error(error):
#     if isinstance(error, requests.HTTPError):
#         try:
#             detail = error.response.json()
#         except Exception:
#             detail = error.response.text if error.response else str(error)
#         st.error(f"API error: {detail}")
#     else:
#         st.error(f"Error: {error}")


# # --------------------------------------------------
# # Load sessions
# # --------------------------------------------------

# try:
#     sessions_data = api_get("/api/sessions")
#     sessions = extract_list(sessions_data)
# except requests.RequestException as error:
#     sessions = []
#     st.error(f"Unable to load sessions: {error}")


# # --------------------------------------------------
# # Session selection
# # --------------------------------------------------

# session_options = {
#     f"Session {item['id']} - {item.get('property_name', 'Unknown property')}":
#     item["id"]
#     for item in sessions
#     if isinstance(item, dict) and item.get("id") is not None
# }

# selected_session_id = None

# if session_options:
#     selected_label = st.selectbox(
#         "Select Drone Session",
#         list(session_options.keys())
#     )
#     selected_session_id = session_options[selected_label]
# else:
#     st.warning("No sessions found. Upload a video to start a new session.")


# # --------------------------------------------------
# # Video upload
# # --------------------------------------------------

# st.header("1. Upload Drone Video")

# uploaded_file = st.file_uploader(
#     "Upload an MP4 video",
#     type=["mp4"]
# )

# if uploaded_file:
#     st.video(uploaded_file)

#     if st.button("Analyze Video", type="primary"):
#         try:
#             with st.spinner(
#                 "Processing video. This may take several minutes..."
#             ):
#                 response = requests.post(
#                     f"{API_URL}/api/videos/analyze",
#                     files={
#                         "file": (
#                             uploaded_file.name,
#                             uploaded_file.getvalue(),
#                             "video/mp4"
#                         )
#                     },
#                     timeout=1800
#                 )
#                 response.raise_for_status()
#                 result = response.json()

#             st.success("Video processing completed")

#             st.json(result)

#             st.info(
#                 "Refresh the page to load the newly created session."
#             )

#         except requests.RequestException as error:
#             show_error(error)



# # --------------------------------------------------
# # Simulated scenario (no video / no API quota needed)
# # --------------------------------------------------

# st.header("1b. Or Replay a Simulated Property Day")

# st.caption(
#     "Scripted day of text frames + telemetry (night loitering, restricted "
#     "zone, a truck entering twice, low battery...) run through the same "
#     "pipeline as real video."
# )

# if st.button("Run simulated property day"):
#     try:
#         with st.spinner("Replaying scenario..."):
#             scenario_result = api_post(
#                 "/api/scenarios/run", {"name": "property_day"}
#             )
#         st.success(
#             f"Session {scenario_result['session_id']} created: "
#             f"{scenario_result['frames']} frames, "
#             f"{scenario_result['entities']} tracked entities, "
#             f"{len(scenario_result['alerts'])} alerts."
#         )
#         st.info("Refresh the page and pick the new session above.")
#     except requests.RequestException as error:
#         show_error(error)

# # --------------------------------------------------
# # Session dashboard
# # --------------------------------------------------

# if selected_session_id is not None:

#     st.divider()
#     st.header("2. Security Overview")

#     try:
#         session_data = api_get(
#             f"/api/sessions/{selected_session_id}"
#         )

#         frames = extract_list(
#             api_get(
#                 f"/api/sessions/{selected_session_id}/frames"
#             )
#         )

#         observations = extract_list(
#             api_get(
#                 f"/api/sessions/{selected_session_id}/observations"
#             )
#         )

#         alerts = extract_list(
#             api_get(
#                 "/api/alerts/",
#                 params={"session_id": selected_session_id}
#             )
#         )

#         anomaly_observations = [
#             item for item in observations
#             if item.get("observation_type") == "anomaly_check"
#         ]

#         detected_anomalies = [
#             item for item in anomaly_observations
#             if item.get("attributes", {}).get("detected") is True
#         ]

#         total_alerts = len(alerts)
#         high_alerts = sum(
#             1 for alert in alerts
#             if str(alert.get("severity", "")).lower() == "high"
#         )

#         col1, col2, col3, col4 = st.columns(4)

#         col1.metric("Video Frames", len(frames))
#         col2.metric("Observations", len(observations))
#         col3.metric("Security Alerts", total_alerts)
#         col4.metric("Detected Anomalies", len(detected_anomalies))

#         st.subheader("Session Information")
#         st.json(session_data)

#         # --------------------------------------------------
#         # Alerts
#         # --------------------------------------------------

#         st.divider()
#         st.header("3. Security Alerts")

#         if alerts:
#             for alert in alerts:
#                 severity = str(
#                     alert.get("severity", "unknown")
#                 ).upper()

#                 with st.expander(
#                     f"{severity} | {alert.get('alert_type')} | "
#                     f"{alert.get('message')}"
#                 ):
#                     st.write(
#                         "Timestamp:",
#                         alert.get("timestamp_seconds"),
#                         "seconds"
#                     )

#                     st.write(
#                         "Acknowledged:",
#                         alert.get("acknowledged")
#                     )

#                     alert_id = alert.get("id", alert.get("alert_id"))

#                     if (
#                         alert.get("acknowledged") is False
#                         and alert_id is not None
#                     ):
#                         if st.button(
#                             "Acknowledge Alert",
#                             key=f"ack_{alert_id}"
#                         ):
#                             try:
#                                 response = requests.patch(
#                                     f"{API_URL}/api/alerts/"
#                                     f"{alert_id}/acknowledge",
#                                     timeout=30
#                                 )
#                                 response.raise_for_status()
#                                 st.success("Alert acknowledged")
#                                 st.rerun()
#                             except requests.RequestException as error:
#                                 show_error(error)
#         else:
#             st.info("No security alerts found for this session.")


#         # --------------------------------------------------
#         # Event log and tracked entities
#         # --------------------------------------------------

#         st.divider()
#         st.header("3b. Event Log")

#         event_logs = extract_list(
#             api_get(f"/api/sessions/{selected_session_id}/logs")
#         )
#         show_table(event_logs)

#         st.header("3c. Tracked Entities (same truck, same person)")

#         entities = extract_list(
#             api_get(f"/api/sessions/{selected_session_id}/entities")
#         )
#         show_table(entities)

#         event_query = st.text_input(
#             "Search events by object (e.g. truck, person, Ford)",
#             key="event_query"
#         )

#         if st.button("Search Events") and event_query.strip():
#             show_table(extract_list(api_get(
#                 "/api/search/events",
#                 params={
#                     "object_query": event_query,
#                     "session_id": selected_session_id
#                 }
#             )))

#         # --------------------------------------------------
#         # Video frames
#         # --------------------------------------------------

#         st.divider()
#         st.header("4. Video Frame Explorer")

#         show_table(frames)

#         # --------------------------------------------------
#         # Observations
#         # --------------------------------------------------

#         st.divider()
#         st.header("5. Drone Observations")

#         observation_types = sorted({
#             item.get("observation_type", "unknown")
#             for item in observations
#         })

#         selected_type = st.selectbox(
#             "Filter observations",
#             ["All"] + observation_types
#         )

#         filtered_observations = observations

#         if selected_type != "All":
#             filtered_observations = [
#                 item for item in observations
#                 if item.get("observation_type") == selected_type
#             ]

#         show_table(filtered_observations)

#         # --------------------------------------------------
#         # Semantic frame search
#         # --------------------------------------------------

#         st.divider()
#         st.header("6. Semantic Frame Search")

#         search_query = st.text_input(
#             "Describe what you want to find",
#             placeholder="Example: red anomaly symbol"
#         )

#         if st.button("Search Frames"):
#             if search_query.strip():
#                 try:
#                     search_results = api_get(
#                         "/api/search/frames",
#                         params={
#                             "query": search_query,
#                             "session_id": selected_session_id,
#                             "limit": 5
#                         }
#                     )

#                     results = extract_list(search_results)
#                     show_table(results)

#                 except requests.RequestException as error:
#                     show_error(error)
#             else:
#                 st.warning("Enter a search query.")

#         # --------------------------------------------------
#         # AI Agent
#         # --------------------------------------------------

#         st.divider()
#         st.header("7. AI Security Analyst")

#         st.caption(
#             "Ask in plain English. The analyst remembers this conversation, "
#             "so follow-ups like 'when was it seen?' or 'and what about the "
#             "van?' work."
#         )

#         # One conversation per browser tab + session -> follow-up memory.
#         if "conversation_id" not in st.session_state:
#             st.session_state["conversation_id"] = uuid.uuid4().hex[:12]
#         conversation_key = f"chat_{selected_session_id}"
#         st.session_state.setdefault(conversation_key, [])

#         examples = st.columns(3)
#         suggestions = [
#             "Give me a one sentence summary of the video",
#             "How many times did the blue truck enter today?",
#             "Was there any suspicious person at night?",
#         ]
#         for column, text in zip(examples, suggestions):
#             if column.button(text, key=f"ex_{text}"):
#                 st.session_state["pending_question"] = text

#         question = st.chat_input("Ask the AI security analyst...")
#         question = question or st.session_state.pop("pending_question", None)

#         if question and question.strip():
#             try:
#                 with st.spinner("Analyzing session data..."):
#                     answer = api_post(
#                         "/api/agent/ask",
#                         {
#                             "question": question,
#                             "session_id": selected_session_id,
#                             "conversation_id": st.session_state["conversation_id"]
#                         }
#                     )
#                 st.session_state[conversation_key].append(("user", question, None))
#                 st.session_state[conversation_key].append(
#                     ("assistant", answer.get("answer", str(answer)), answer)
#                 )
#             except requests.RequestException as error:
#                 show_error(error)

#         for role, content, details in st.session_state[conversation_key]:
#             with st.chat_message(role):
#                 st.write(content)
#                 if details:
#                     st.caption(
#                         f"intent: {details.get('intent')} | "
#                         f"object: {details.get('object')} | "
#                         f"follow-up: {details.get('followup')} | "
#                         f"LLM phrasing: {details.get('used_llm')}"
#                     )

#         if st.button("Clear conversation"):
#             st.session_state[conversation_key] = []
#             st.session_state["conversation_id"] = uuid.uuid4().hex[:12]

#     except requests.RequestException as error:
#         show_error(error)

# else:
#     st.info("Select an existing session or upload a video.")



import json
import uuid

import requests
import pandas as pd
import streamlit as st

# --------------------------------------------------
# Page configuration
# --------------------------------------------------

st.set_page_config(
    page_title="Drone Security Analyst",
    page_icon="🚁",
    layout="wide"
)

st.title("🚁 Drone Security Analyst")
st.caption("AI-powered drone video monitoring and security analysis")

# --------------------------------------------------
# API configuration
# --------------------------------------------------

with st.sidebar:
    st.header("Backend Configuration")

    API_URL = st.text_input(
        "FastAPI URL",
        value="http://127.0.0.1:8000"
    ).rstrip("/")

    st.caption("Make sure your FastAPI server is running.")

    if st.button("Check Backend Connection"):
        try:
            response = requests.get(
                f"{API_URL}/docs",
                timeout=5
            )
            if response.status_code == 200:
                st.success("Backend is reachable")
            else:
                st.warning(f"Backend returned {response.status_code}")
        except requests.RequestException as error:
            st.error(f"Connection failed: {error}")


# --------------------------------------------------
# API helper functions
# --------------------------------------------------

def api_get(endpoint, params=None):
    response = requests.get(
        f"{API_URL}{endpoint}",
        params=params,
        timeout=60
    )
    response.raise_for_status()
    return response.json()


def api_post(endpoint, payload):
    response = requests.post(
        f"{API_URL}{endpoint}",
        json=payload,
        timeout=180
    )
    response.raise_for_status()
    return response.json()


def extract_list(data):
    """Handle APIs returning either a list or a wrapped list."""

    if isinstance(data, list):
        return data

    if isinstance(data, dict):
        for key in ["items", "results", "data", "alerts",
                    "sessions", "frames", "observations"]:
            if isinstance(data.get(key), list):
                return data[key]

    return []


def show_table(data):
    if data:
        st.dataframe(
            pd.json_normalize(data),
            width="stretch",
            hide_index=True
        )
    else:
        st.info("No records available.")


def show_error(error):
    if isinstance(error, requests.HTTPError):
        try:
            detail = error.response.json()
        except Exception:
            detail = error.response.text if error.response else str(error)
        st.error(f"API error: {detail}")
    else:
        st.error(f"Error: {error}")


# Background video upload and progress (Phase 3D)
st.header("1. Upload Drone Video")
job_key = f"video_job:{API_URL}"
selected_key = f"selected_session:{API_URL}"
uploaded_file = st.file_uploader("Upload an MP4 video", type=["mp4"])
capture_start = st.text_input("Capture start (optional, ISO 8601 with timezone)",
    placeholder="2026-11-27T00:00:00+05:30",
    help="Use actual recording time or explicitly simulated time; leave blank if unknown.")
if uploaded_file:
    st.video(uploaded_file)
active_job = st.session_state.get(job_key)
if st.button("Analyze Video in Background", type="primary", disabled=not uploaded_file or bool(active_job)):
    try:
        if capture_start.strip():
            from datetime import datetime
            dt = datetime.fromisoformat(capture_start.strip().replace("Z", "+00:00"))
            if dt.utcoffset() is None:
                raise ValueError("Capture start must include a timezone offset.")
        with st.spinner("Uploading video..."):
            response = requests.post(f"{API_URL}/api/videos/jobs",
                files={"file": (uploaded_file.name, uploaded_file.getvalue(), "video/mp4")},
                data={"capture_start": capture_start.strip()} if capture_start.strip() else {},
                timeout=(10, 180))
            response.raise_for_status()
            st.session_state[job_key] = response.json()["job_id"]
        st.rerun()
    except (requests.RequestException, ValueError, KeyError) as error:
        show_error(error)

@st.fragment(run_every=3 if st.session_state.get(job_key) else None)
def show_job_progress():
    job_id = st.session_state.get(job_key)
    if not job_id:
        last = st.session_state.get(f"last_job:{API_URL}")
        if last:
            if last.get("status") == "completed":
                st.success(f"Video analysis completed — session {last.get('result', {}).get('session_id')}")
            else:
                st.error(f"Video analysis failed: {last.get('error', 'Unknown error')}")
            with st.expander("Last job details"):
                st.json(last)
        return
    st.caption(f"Job ID: {job_id}")
    try:
        response = requests.get(f"{API_URL}/api/videos/jobs/{job_id}", timeout=10)
        response.raise_for_status()
        job = response.json()
    except requests.RequestException as error:
        st.warning(f"Unable to retrieve job status: {error}. Polling will retry.")
        if st.button("Stop tracking this job", key="forget_job"):
            st.session_state.pop(job_key, None)
            st.rerun()
        return
    status = job.get("status", "unknown")
    st.write(f"Status: **{status}** | Stage: **{job.get('stage', status)}**")
    processed = job.get("processed_frames") or 0
    total = job.get("total_frames") or 0
    if total > 0:
        st.progress(min(1.0, max(0.0, processed / total)), text=f"{processed} / {total} frames processed")
    else:
        st.info("Waiting for frame extraction or worker availability.")
    c1, c2 = st.columns(2)
    c1.metric("Successful frames", job.get("successful_frames", 0))
    c2.metric("Failed frames", job.get("failed_frame_count", 0))
    if status in ("completed", "failed"):
        st.session_state[f"last_job:{API_URL}"] = job
        st.session_state.pop(job_key, None)
        if status == "completed":
            sid = (job.get("result") or {}).get("session_id", job.get("session_id"))
            if sid is not None:
                st.session_state[f"pending_selection:{API_URL}"] = sid
        st.rerun()

show_job_progress()

# --------------------------------------------------
# Load sessions
# --------------------------------------------------

try:
    sessions_data = api_get("/api/sessions")
    sessions = extract_list(sessions_data)
except requests.RequestException as error:
    sessions = []
    st.error(f"Unable to load sessions: {error}")


# --------------------------------------------------
# Session selection
# --------------------------------------------------

session_options = {
    f"Session {item['id']} - {item.get('property_name', 'Unknown property')}":
    item["id"]
    for item in sessions
    if isinstance(item, dict) and item.get("id") is not None
}

selected_session_id = None

if session_options:
    pending = st.session_state.pop(f"pending_selection:{API_URL}", None)
    if pending is not None:
        match = next((label for label, sid in session_options.items() if str(sid) == str(pending)), None)
        if match is not None:
            st.session_state[selected_key] = match
    selected_label = st.selectbox(
        "Select Drone Session", list(session_options.keys()), key=selected_key
    )
    selected_session_id = session_options[selected_label]
else:
    st.warning("No sessions found. Upload a video to start a new session.")


# --------------------------------------------------
# Simulated scenario (no video / no API quota needed)
# --------------------------------------------------

st.header("1b. Or Replay a Simulated Property Day")

st.caption(
    "Scripted day of text frames + telemetry (night loitering, restricted "
    "zone, a truck entering twice, low battery...) run through the same "
    "pipeline as real video."
)

if st.button("Run simulated property day"):
    try:
        with st.spinner("Replaying scenario..."):
            scenario_result = api_post(
                "/api/scenarios/run", {"name": "property_day"}
            )
        st.success(
            f"Session {scenario_result['session_id']} created: "
            f"{scenario_result['frames']} frames, "
            f"{scenario_result['entities']} tracked entities, "
            f"{len(scenario_result['alerts'])} alerts."
        )
        st.info("Refresh the page and pick the new session above.")
    except requests.RequestException as error:
        show_error(error)

# --------------------------------------------------
# Session dashboard
# --------------------------------------------------

if selected_session_id is not None:

    st.divider()
    st.header("2. Security Overview")

    try:
        session_data = api_get(
            f"/api/sessions/{selected_session_id}"
        )

        frames = extract_list(
            api_get(
                f"/api/sessions/{selected_session_id}/frames"
            )
        )

        observations = extract_list(
            api_get(
                f"/api/sessions/{selected_session_id}/observations"
            )
        )

        alerts = extract_list(
            api_get(
                "/api/alerts/",
                params={"session_id": selected_session_id}
            )
        )

        anomaly_observations = [
            item for item in observations
            if item.get("observation_type") == "anomaly_check"
        ]

        detected_anomalies = [
            item for item in anomaly_observations
            if item.get("attributes", {}).get("detected") is True
        ]

        total_alerts = len(alerts)
        high_alerts = sum(
            1 for alert in alerts
            if str(alert.get("severity", "")).lower() == "high"
        )

        col1, col2, col3, col4 = st.columns(4)

        col1.metric("Video Frames", len(frames))
        col2.metric("Observations", len(observations))
        col3.metric("Security Alerts", total_alerts)
        col4.metric("Detected Anomalies", len(detected_anomalies))

        st.subheader("Session Information")
        st.json(session_data)

        # --------------------------------------------------
        # Alerts
        # --------------------------------------------------

        st.divider()
        st.header("3. Security Alerts")

        if alerts:
            for alert in alerts:
                severity = str(
                    alert.get("severity", "unknown")
                ).upper()

                with st.expander(
                    f"{severity} | {alert.get('alert_type')} | "
                    f"{alert.get('message')}"
                ):
                    st.write(
                        "Timestamp:",
                        alert.get("timestamp_seconds"),
                        "seconds"
                    )

                    st.write(
                        "Acknowledged:",
                        alert.get("acknowledged")
                    )

                    alert_id = alert.get("id", alert.get("alert_id"))

                    if (
                        alert.get("acknowledged") is False
                        and alert_id is not None
                    ):
                        if st.button(
                            "Acknowledge Alert",
                            key=f"ack_{alert_id}"
                        ):
                            try:
                                response = requests.patch(
                                    f"{API_URL}/api/alerts/"
                                    f"{alert_id}/acknowledge",
                                    timeout=30
                                )
                                response.raise_for_status()
                                st.success("Alert acknowledged")
                                st.rerun()
                            except requests.RequestException as error:
                                show_error(error)
        else:
            st.info("No security alerts found for this session.")


        # --------------------------------------------------
        # Event log and tracked entities
        # --------------------------------------------------

        st.divider()
        st.header("3b. Event Log")

        event_logs = extract_list(
            api_get(f"/api/sessions/{selected_session_id}/logs")
        )
        show_table(event_logs)

        st.header("3c. Tracked Entities (same truck, same person)")

        entities = extract_list(
            api_get(f"/api/sessions/{selected_session_id}/entities")
        )
        show_table(entities)

        event_query = st.text_input(
            "Search events by object (e.g. truck, person, Ford)",
            key="event_query"
        )

        if st.button("Search Events") and event_query.strip():
            show_table(extract_list(api_get(
                "/api/search/events",
                params={
                    "object_query": event_query,
                    "session_id": selected_session_id
                }
            )))

        # --------------------------------------------------
        # Video frames
        # --------------------------------------------------

        st.divider()
        st.header("4. Video Frame Explorer")

        show_table(frames)

        # --------------------------------------------------
        # Observations
        # --------------------------------------------------

        st.divider()
        st.header("5. Drone Observations")

        observation_types = sorted({
            item.get("observation_type", "unknown")
            for item in observations
        })

        selected_type = st.selectbox(
            "Filter observations",
            ["All"] + observation_types
        )

        filtered_observations = observations

        if selected_type != "All":
            filtered_observations = [
                item for item in observations
                if item.get("observation_type") == selected_type
            ]

        show_table(filtered_observations)

        # --------------------------------------------------
        # Semantic frame search
        # --------------------------------------------------

        st.divider()
        st.header("6. Semantic Frame Search")

        search_query = st.text_input(
            "Describe what you want to find",
            placeholder="Example: red anomaly symbol"
        )

        if st.button("Search Frames"):
            if search_query.strip():
                try:
                    search_results = api_get(
                        "/api/search/frames",
                        params={
                            "query": search_query,
                            "session_id": selected_session_id,
                            "limit": 5
                        }
                    )

                    results = extract_list(search_results)
                    show_table(results)

                except requests.RequestException as error:
                    show_error(error)
            else:
                st.warning("Enter a search query.")

        # --------------------------------------------------
        # AI Agent
        # --------------------------------------------------

        st.divider()
        st.header("7. AI Security Analyst")

        st.caption(
            "Ask in plain English. The analyst remembers this conversation, "
            "so follow-ups like 'when was it seen?' or 'and what about the "
            "van?' work."
        )

        # One conversation per browser tab + session -> follow-up memory.
        if "conversation_id" not in st.session_state:
            st.session_state["conversation_id"] = uuid.uuid4().hex[:12]
        conversation_key = f"chat_{selected_session_id}"
        st.session_state.setdefault(conversation_key, [])

        examples = st.columns(3)
        suggestions = [
            "Give me a one sentence summary of the video",
            "How many times did the blue truck enter today?",
            "Was there any suspicious person at night?",
        ]
        for column, text in zip(examples, suggestions):
            if column.button(text, key=f"ex_{text}"):
                st.session_state["pending_question"] = text

        question = st.chat_input("Ask the AI security analyst...")
        question = question or st.session_state.pop("pending_question", None)

        if question and question.strip():
            try:
                with st.spinner("Analyzing session data..."):
                    answer = api_post(
                        "/api/agent/ask",
                        {
                            "question": question,
                            "session_id": selected_session_id,
                            "conversation_id": st.session_state["conversation_id"]
                        }
                    )
                st.session_state[conversation_key].append(("user", question, None))
                st.session_state[conversation_key].append(
                    ("assistant", answer.get("answer", str(answer)), answer)
                )
            except requests.RequestException as error:
                show_error(error)

        for role, content, details in st.session_state[conversation_key]:
            with st.chat_message(role):
                st.write(content)
                if details:
                    st.caption(
                        f"intent: {details.get('intent')} | "
                        f"object: {details.get('object')} | "
                        f"follow-up: {details.get('followup')} | "
                        f"LLM phrasing: {details.get('used_llm')}"
                    )

        if st.button("Clear conversation"):
            st.session_state[conversation_key] = []
            st.session_state["conversation_id"] = uuid.uuid4().hex[:12]

    except requests.RequestException as error:
        show_error(error)

else:
    st.info("Select an existing session or upload a video.")
