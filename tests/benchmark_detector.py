"""Run detector alone on sequential video frames; no Ollama or database."""
import argparse
import time
import cv2
from app.services.object_detector import ObjectDetector

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('video')
    parser.add_argument('--stride', type=int, default=3)
    args = parser.parse_args()
    if args.stride < 1: parser.error('stride must be positive')
    detector = ObjectDetector()
    cap = cv2.VideoCapture(args.video)
    if not cap.isOpened(): raise ValueError('Cannot open video')
    count = processed = detected = 0
    start = time.perf_counter()
    try:
        while True:
            ok, frame = cap.read()
            if not ok: break
            count += 1
            if (count-1) % args.stride: continue
            objects = detector.track(frame)
            processed += 1
            detected += len(objects)
            if objects: print(count, objects)
    finally: cap.release()
    print(f'Processed {processed} frames; {detected} detections; {time.perf_counter()-start:.2f} seconds')
if __name__ == '__main__': main()
