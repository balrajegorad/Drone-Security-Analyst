from app.services.vlm_service import analyze_frame

image_path = (
    "data/frames/"
    "92a1b105-8c4e-4384-9609-415c5e6a7240/"
    "frame_0001.jpg"
)

print("Analyzing frame with Gemini...")

result = analyze_frame(image_path)

print("\nFrame Description:")
print(result["description"])

print("\nDetected Objects:")

for obj in result["objects"]:
    print("Object:", obj["object_type"])
    print("Attributes:", obj["attributes"])

print("\nActivities:")
print(result["activities"])

print("\nSecurity Observation:")
print(result["security_observation"])