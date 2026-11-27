
import cv2

from app.services.opencv_anomaly_detector import (
    detect_markers,
    detect_red_anomaly
)


def analyze_video(video_path, interval=2):

    cap = cv2.VideoCapture(video_path)

    if not cap.isOpened():
        raise ValueError("Unable to open video")

    fps = cap.get(cv2.CAP_PROP_FPS)

    if fps <= 0:
        raise ValueError("Invalid video FPS")

    frame_interval = int(fps * interval)

    frame_number = 0
    sample_number = 0

    results = []

    while True:

        success, frame = cap.read()

        if not success:
            break

        frame_number += 1

        # if frame_number % frame_interval != 0:
        #     continue

        # sample_number += 1

        # timestamp = frame_number / fps
        # Sample frames at 0, 2, 4, 6 ... seconds
        if (frame_number - 1) % frame_interval != 0:
            continue

        sample_number += 1

        timestamp = (frame_number - 1) / fps

        # Detect green and blue markers
        markers = detect_markers(frame)

        # Detect red anomaly indicator
        anomaly = detect_red_anomaly(frame)

        result = {
            "sample_number": sample_number,
            "timestamp": round(timestamp, 2),
            "markers": markers,
            "anomaly": anomaly
        }

        results.append(result)

        print(result)

    cap.release()

    return results


if __name__ == "__main__":

    results = analyze_video(
        "data/videos/sample2.mp4",
        interval=2
    )

    print("\nVideo analysis completed.")
    print("Total sampled frames:", len(results))
    print(
        "Anomaly frames:",
        sum(r["anomaly"]["detected"] for r in results)
    )
