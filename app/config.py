
import os
from dotenv import load_dotenv

load_dotenv()


# Database Configuration
DATABASE_URL = os.getenv("DATABASE_URL")


# Ollama Configuration
OLLAMA_BASE_URL = os.getenv(
    "OLLAMA_BASE_URL",
    "http://localhost:11434"
)

OLLAMA_MODEL = os.getenv(
    "OLLAMA_MODEL",
    "qwen3-vl:8b-instruct"
)

OLLAMA_TIMEOUT = float(
    os.getenv("OLLAMA_TIMEOUT", "300")
)

OLLAMA_TEMPERATURE = float(
    os.getenv("OLLAMA_TEMPERATURE", "0.1")
)

OLLAMA_NUM_CTX = int(
    os.getenv("OLLAMA_NUM_CTX", "8192")
)

OLLAMA_KEEP_ALIVE = os.getenv(
    "OLLAMA_KEEP_ALIVE", "30m"
)


# Video Processing Configuration
VLM_CONCURRENCY = max(
    1, int(os.getenv("VLM_CONCURRENCY", "1"))
)


# Agent Configuration
AGENT_USE_LLM = (
    os.getenv("AGENT_USE_LLM", "true").lower()
    == "true"
)
