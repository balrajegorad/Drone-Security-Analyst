from app.services.vlm_service import FrameAnalysis


def test_gemini_schema():

    schema = FrameAnalysis.model_json_schema()

    # Check that all expected fields exist
    assert "description" in schema["properties"]
    assert "objects" in schema["properties"]
    assert "activities" in schema["properties"]

    # Check nested object attributes
    object_schema = schema["$defs"]["DetectedObject"]

    assert "attributes" in object_schema["properties"]

    print("Gemini schema generated successfully!")