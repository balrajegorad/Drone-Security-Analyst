
import cv2
import numpy as np


def get_color_mask(hsv, color):
    """
    Create a mask for a particular marker color.
    """

    if color == "green":
        lower = np.array([35, 80, 80])
        upper = np.array([90, 255, 255])
        return cv2.inRange(hsv, lower, upper)

    elif color == "blue":
        lower = np.array([90, 80, 80])
        upper = np.array([135, 255, 255])
        return cv2.inRange(hsv, lower, upper)

    elif color == "red":
        # Red crosses the HSV hue boundary
        lower1 = np.array([0, 100, 100])
        upper1 = np.array([12, 255, 255])

        lower2 = np.array([165, 100, 100])
        upper2 = np.array([180, 255, 255])

        mask1 = cv2.inRange(hsv, lower1, upper1)
        mask2 = cv2.inRange(hsv, lower2, upper2)

        return cv2.bitwise_or(mask1, mask2)


def detect_markers(frame):

    hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)

    results = []

    for color in ["green", "blue"]:

        mask = get_color_mask(hsv, color)

        contours, _ = cv2.findContours(
            mask,
            cv2.RETR_EXTERNAL,
            cv2.CHAIN_APPROX_SIMPLE
        )

        for contour in contours:

            area = cv2.contourArea(contour)

            if area < 100:
                continue

            x, y, w, h = cv2.boundingRect(contour)

            center_x = x + w // 2
            center_y = y + h // 2

            results.append({
                "color": color,
                "center_x": center_x,
                "center_y": center_y,
                "area": float(area)
            })

    return results


def detect_red_anomaly(frame):

    hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)

    mask = get_color_mask(hsv, "red")

    contours, _ = cv2.findContours(
        mask,
        cv2.RETR_EXTERNAL,
        cv2.CHAIN_APPROX_SIMPLE
    )

    for contour in contours:

        area = cv2.contourArea(contour)
        perimeter = cv2.arcLength(contour, True)

        if perimeter == 0:
            continue

        circularity = (
            4 * np.pi * area / (perimeter * perimeter)
        )

        x, y, w, h = cv2.boundingRect(contour)

        aspect_ratio = w / h if h else 0

        print(
            f"Area={area:.1f}, "
            f"Circularity={circularity:.3f}, "
            f"Aspect={aspect_ratio:.2f}"
        )

        if (
            area >= 1000
            and circularity >= 0.70
            and 0.75 <= aspect_ratio <= 1.33
        ):

            return {
                "detected": True,
                "area": float(area),
                "circularity": round(circularity, 3)
            }

    return {"detected": False}