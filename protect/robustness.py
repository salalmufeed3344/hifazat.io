"""Step 3 — does the protection survive JPEG / resize / WhatsApp-style transforms?"""
import sys
import cv2
import numpy as np

sys.path.insert(0, "../harness")
from embed import embed, cosine  # noqa: E402


def jpeg(img, q):
    ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, q])
    return cv2.imdecode(buf, cv2.IMREAD_COLOR)


def resize(img, scale):
    h, w = img.shape[:2]
    return cv2.resize(img, (int(w * scale), int(h * scale)), interpolation=cv2.INTER_AREA)


def whatsapp(img):
    h, w = img.shape[:2]
    s = min(1.0, 1600 / max(h, w))
    return jpeg(resize(img, s) if s < 1 else img, 70)


def screenshot(img):
    return jpeg(cv2.GaussianBlur(resize(img, 0.75), (3, 3), 0), 75)


TRANSFORMS = {
    "none": lambda i: i,
    "jpeg95": lambda i: jpeg(i, 95),
    "jpeg85": lambda i: jpeg(i, 85),
    "jpeg75": lambda i: jpeg(i, 75),
    "jpeg65": lambda i: jpeg(i, 65),
    "jpeg50": lambda i: jpeg(i, 50),
    "resize0.75": lambda i: resize(i, 0.75),
    "resize0.5": lambda i: resize(i, 0.5),
    "whatsapp": whatsapp,
    "screenshot": screenshot,
}

if __name__ == "__main__":
    clean_path, prot_path = sys.argv[1], sys.argv[2]
    clean, prot = cv2.imread(clean_path), cv2.imread(prot_path)
    ec = embed(clean_path)
    print(f"{'transform':<12} {'protected':>10} {'clean-ctrl':>11}")
    for name, fn in TRANSFORMS.items():
        cv2.imwrite("/tmp/_t.jpg", fn(prot))
        sp = cosine(ec, embed("/tmp/_t.jpg"))
        cv2.imwrite("/tmp/_t.jpg", fn(clean))
        sc = cosine(ec, embed("/tmp/_t.jpg"))
        print(f"{name:<12} {sp:>10.4f} {sc:>11.4f}")
