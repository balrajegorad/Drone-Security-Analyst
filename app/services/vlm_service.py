
# import os
# from dotenv import load_dotenv
# from google import genai
# from google.genai import types
# from pydantic import BaseModel, Field
# import time
# import random

# load_dotenv()


# # Fixed schema for object attributes.
# # Avoid unrestricted dictionaries in Gemini response schemas.
# class ObjectAttributes(BaseModel):
#     color: str = Field(description="Visible color, or empty string if unknown")
#     make: str = Field(description="Vehicle manufacturer, or empty string if unknown")
#     model: str = Field(description="Vehicle model, or empty string if unknown")
#     activity: str = Field(description="Observed activity, or empty string if unknown")
#     other_details: str = Field(description="Other visible details, or empty string")


# class DetectedObject(BaseModel):
#     object_type: str
#     attributes: ObjectAttributes


# class FrameAnalysis(BaseModel):
#     description: str
#     objects: list[DetectedObject]
#     activities: list[str]
#     security_observation: str


# MODEL_NAME = os.getenv("GEMINI_MODEL", "gemini-3.8-flash")

# _client = None


# def _get_client():
#     """Create the Gemini client on first use, so importing this module (and running
#     unit tests) never requires an API key."""
#     global _client
#     if _client is None:
#         api_key = os.getenv("GOOGLE_API_KEY")
#         if not api_key:
#             raise ValueError("GOOGLE_API_KEY is missing")
#         _client = genai.Client(api_key=api_key)
#     return _client


# def analyze_frame(image_path: str, max_retries=4) -> dict:

#     with open(image_path, "rb") as image_file:
#         image_bytes = image_file.read()

#     prompt = """
#     You are a visual security analyst monitoring a property.

#     Analyze the provided surveillance image.

#     Identify people, vehicles, animals and other relevant objects.

#     For every object provide:
#     - Object type
#     - Color
#     - Vehicle make and model if visually identifiable
#     - Observable activity
#     - Other visible details

#     Also provide:
#     - Factual frame description
#     - Visible activities
#     - Potential security observations

#     Rules:
#     1. Report only visually observable information.
#     2. Never invent vehicle brands or models.
#     3. Do not assume suspicious intent from appearance.
#     4. Use empty strings for unknown attributes.
#     5. Do not infer timestamps or geographical locations.
#     6. Do not classify someone as loitering from one image.
#     """

#     for attempt in range(max_retries):

#         try:
#             response = _get_client().models.generate_content(
#                 model=MODEL_NAME,
#                 contents=[
#                     prompt,
#                     types.Part.from_bytes(
#                         data=image_bytes,
#                         mime_type="image/jpeg"
#                     )
#                 ],
#                 config=types.GenerateContentConfig(
#                     response_mime_type="application/json",
#                     response_schema=FrameAnalysis
#                 )
#             )

#             if not response.text:
#                 raise ValueError("Gemini returned an empty response")

#             analysis = FrameAnalysis.model_validate_json(
#                 response.text
#             )

#             return analysis.model_dump()

#         except Exception as error:

#             error_message = str(error).upper()

#             # Retry only temporary API failures
#             temporary_errors = [
#                 "503",
#                 "UNAVAILABLE",
#                 "429",
#                 "RESOURCE_EXHAUSTED",
#                 "500",
#                 "INTERNAL",
#                 "504",
#                 "DEADLINE_EXCEEDED"
#             ]

#             should_retry = any(
#                 code in error_message
#                 for code in temporary_errors
#             )

#             if not should_retry:
#                 raise

#             if attempt == max_retries - 1:
#                 raise

#             # Exponential backoff with jitter
#             delay = (2 ** attempt) + random.uniform(0, 1)

#             print(
#                 f"Gemini temporarily unavailable. "
#                 f"Retry {attempt + 1}/{max_retries} "
#                 f"after {delay:.1f} seconds."
#             )

#             time.sleep(delay)

#     raise RuntimeError("Gemini analysis failed")

import time
import random
import logging

import httpx
from ollama import Client, ResponseError
from pydantic import BaseModel, Field, ValidationError
from typing import Literal

from app.config import (
    OLLAMA_BASE_URL,
    OLLAMA_MODEL,
    OLLAMA_TIMEOUT,
    OLLAMA_TEMPERATURE,
    OLLAMA_NUM_CTX,
    OLLAMA_KEEP_ALIVE,
)


logger = logging.getLogger(__name__)


# ---------------------------------------------------------
# Structured Response Schema
# ---------------------------------------------------------

class ObjectAttributes(BaseModel):
    bbox_2d: list[int] | None = Field(default=None, description="Object bounding box [x_min,y_min,x_max,y_max], normalized 0-1000, or null if uncertain")
    color: str = Field(
        description="Visible color, or empty string if unknown"
    )

    make: str = Field(
        description="Vehicle manufacturer, or empty string if unknown"
    )

    model: str = Field(
        description="Vehicle model, or empty string if unknown"
    )

    activity: str = Field(
        description="Observed activity, or empty string if unknown"
    )

    other_details: str = Field(
        description="Other visible details, or empty string"
    )


class DetectedObject(BaseModel):
    object_type: str
    attributes: ObjectAttributes


class FrameAnalysis(BaseModel):
    lighting: Literal["daylight", "dark", "uncertain"] = "uncertain"
    description: str
    objects: list[DetectedObject]
    activities: list[str]
    security_observation: str


# ---------------------------------------------------------
# Ollama Client
# ---------------------------------------------------------

MODEL_NAME = OLLAMA_MODEL

_client = None


def _get_client():
    """Initialize the Ollama client on first use."""

    global _client

    if _client is None:
        _client = Client(
            host=OLLAMA_BASE_URL,
            timeout=OLLAMA_TIMEOUT
        )

    return _client


# ---------------------------------------------------------
# Security Analysis Prompt
# ---------------------------------------------------------

SECURITY_PROMPT = """
You are a professional drone-based visual security analyst
monitoring a fixed property.

Analyze the provided surveillance image carefully.

OBJECT DETECTION:
Identify all clearly visible relevant objects, including:

- People
- Cars
- Pickup trucks
- Vans
- Motorcycles
- Bicycles
- Animals

Describe gates, fences, buildings and markings in description only, not objects.
Use one objects entry per visible mobile object. Use pickup truck, car, van, or vehicle (unknown subtype) as appropriate.
Never guess subtype from color alone. Before returning, cross-check activities and description against objects: every clearly visible person or vehicle mentioned must have a matching object entry. If visibility is uncertain, state uncertainty rather than inventing an object.

For every detected object provide:

- Object type
- Visible color
- Vehicle manufacturer if visually identifiable
- Vehicle model if visually identifiable
- Observable activity
- Other visible details
- bbox_2d: tight bounding box [x_min,y_min,x_max,y_max] on a 0-1000 scale relative to the full image; null if uncertain

ACTIVITY ANALYSIS:
Describe visible activities such as:

- A person walking or standing
- A vehicle positioned near a gate
- A vehicle parked near a building
- A person near a fence
- An open or closed gate
- Visible obstructions
- Visible property damage

SECURITY ANALYSIS:
Report visible conditions that may require further review.

RULES:

1. Report only visually observable information.
2. Never invent vehicle brands or models.
3. Do not assume suspicious intent from appearance.
4. Use empty strings for unknown attributes.
5. Do not infer timestamps or geographical locations.
6. Do not classify someone as loitering from one image.
7. Do not infer movement direction unless visually supported.
8. Do not claim repeated visits from a single image.
9. Do not invent people, vehicles or security incidents.
10. If no relevant objects are visible, return an empty list.
11. Describe potential security concerns factually.
12. Do not claim that a zone is restricted unless explicitly
    identified by visible signage or markings.
13. Return only the requested structured JSON response.

Classify visible illumination as daylight, dark, or uncertain in lighting. Darkness alone does not establish clock time.

Your response must contain:

- lighting

- description
- objects
- activities
- security_observation
"""


# ---------------------------------------------------------
# Frame Analysis
# ---------------------------------------------------------

def analyze_frame(
    image_path: str,
    max_retries: int = 4
) -> dict:

    if max_retries < 1:
        raise ValueError("max_retries must be at least 1")

    with open(image_path, "rb") as image_file:
        image_bytes = image_file.read()

    for attempt in range(max_retries):

        try:
            logger.info(
                "Analyzing frame %s using %s",
                image_path,
                MODEL_NAME
            )

            start_time = time.perf_counter()

            response = _get_client().chat(
                model=MODEL_NAME,

                messages=[
                    {
                        "role": "user",
                        "content": SECURITY_PROMPT,
                        "images": [image_bytes]
                    }
                ],

                format=FrameAnalysis.model_json_schema(),

                options={
                    "temperature": OLLAMA_TEMPERATURE,
                    "num_ctx": OLLAMA_NUM_CTX,
                    "num_predict": 2048
                },

                keep_alive=OLLAMA_KEEP_ALIVE,

                stream=False
            )

            response_text = response.message.content

            if not response_text:
                raise ValueError(
                    "Ollama returned an empty response"
                )

            # Validate structured JSON response
            analysis = FrameAnalysis.model_validate_json(
                response_text
            )

            elapsed = time.perf_counter() - start_time

            logger.info(
                "Frame analyzed successfully in %.2f seconds",
                elapsed
            )

            return analysis.model_dump()

        except Exception as error:

            # Retry temporary connection failures,
            # server errors and invalid structured responses.

            should_retry = isinstance(
                error,
                (
                    httpx.TransportError,
                    ConnectionError,
                    TimeoutError,
                    ValidationError
                )
            )

            if isinstance(error, ResponseError):

                should_retry = error.status_code in {
                    429,
                    500,
                    502,
                    503,
                    504
                }

            if isinstance(error, ValueError):
                if "empty response" in str(error).lower():
                    should_retry = True

            if not should_retry:
                logger.error(
                    "Ollama frame analysis failed: %s",
                    error
                )
                raise

            if attempt == max_retries - 1:
                logger.error(
                    "Ollama failed after %s attempts: %s",
                    max_retries,
                    error
                )
                raise

            # Exponential backoff with jitter
            delay = (2 ** attempt) + random.uniform(0, 1)

            logger.warning(
                "Ollama analysis failed. "
                "Retry %s/%s after %.1f seconds. Error: %s",
                attempt + 1,
                max_retries,
                delay,
                error
            )

            time.sleep(delay)

    raise RuntimeError("Ollama frame analysis failed")
