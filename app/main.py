
from fastapi import FastAPI

from app.api.video_routes import router as video_router
from app.api.alert_routes import router as alert_router
from app.api.session_routes import router as session_router
from app.api.search_routes import router as search_router
from app.api.agent_routes import router as agent_router
from app.api.scenario_routes import router as scenario_router


app = FastAPI(
    title="Drone Security Analyst",
    description="AI-powered drone security monitoring prototype",
    version="1.0.0"
)

app.include_router(video_router)
app.include_router(alert_router)
app.include_router(session_router)
app.include_router(search_router)
app.include_router(agent_router)
app.include_router(scenario_router)



@app.get("/")
def home():
    return {
        "message": "Drone Security Analyst API is running"
    }


@app.get("/health")
def health():
    return {
        "status": "healthy"
    }
