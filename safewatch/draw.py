import cv2

INK = (30, 28, 26)
WHITE = (255, 255, 255)
RED = (48, 48, 214)
YELLOW = (0, 196, 245)


def sizes(frame):
    """Text and line size that suit the width of the picture."""
    return max(0.45, frame.shape[1] / 1900), max(1, round(frame.shape[1] / 640))


def label(img, x, y, text, colour, scale):
    (w, h), _ = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, scale, 1)
    x = max(0, min(int(x), img.shape[1] - w - 8))
    y = max(0, min(int(y), img.shape[0] - h - 8))
    cv2.rectangle(img, (x, y), (x + w + 8, y + h + 8), colour, -1)
    cv2.putText(img, text, (x + 4, y + h + 3), cv2.FONT_HERSHEY_SIMPLEX, scale,
                INK if sum(colour) > 420 else WHITE, 1, cv2.LINE_AA)


def box(img, corners, text, colour, scale, thick, at_bottom=False):
    x1, y1, x2, y2 = map(int, corners)
    cv2.rectangle(img, (x1, y1), (x2, y2), colour, thick)
    height = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, scale, 1)[0][1] + 8
    label(img, x1, y2 - height if at_bottom else y1 - height, text, colour, scale)
