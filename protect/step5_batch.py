"""Step 5 batch — protect3 + swap test across diverse faces. Appends to results file."""
import subprocess
import sys

import cv2

sys.path.insert(0, "../harness")
from embed import embed, cosine  # noqa: E402
from insightface.model_zoo import get_model  # noqa: E402
from swap_test import largest_face  # noqa: E402
from robustness import jpeg, whatsapp  # noqa: E402

FACES = {
    "pk-man": "/tmp/step5-test/media-generation-s5-pk-man-0-31931efa-544e-4f36-97d4-a512816d3106.webp",
    "pk-woman": "/tmp/step5-test/media-generation-s5-pk-woman-0-58e1afd1-93f0-43ed-ac00-9a94b866e393.webp",
    "bk-man": "/tmp/step5-test/media-generation-s5-bk-man-0-806ca330-ebce-457e-9a26-dd8f0dd3af04.webp",
    "ea-woman": "/tmp/step5-test/media-generation-s5-ea-woman-0-9105d77a-d863-4d51-93fd-d78c91aaa1c0.webp",
}
TARGET = "/tmp/step4-test/media-generation-step4-target-0-8e086a21-0c6a-4402-99e8-aca28a5be478.webp"
OUT = "/tmp/step5-test/results.txt"

swapper = get_model("../models/inswapper_128.onnx", providers=["CPUExecutionProvider"])
target = cv2.imread(TARGET)
tf = largest_face(target)

for name, clean_p in FACES.items():
    prot_p = f"/tmp/step5-test/{name}-protected.png"
    subprocess.run([sys.executable, "protect3.py", clean_p, prot_p], check=True,
                   stdout=subprocess.DEVNULL)
    m = subprocess.run([sys.executable, "measure.py", clean_p, prot_p],
                       capture_output=True, text=True).stdout.strip().replace("\n", " | ")
    ref = embed(clean_p)
    prot = cv2.imread(prot_p)
    cv2.imwrite("/tmp/_t.jpg", jpeg(prot, 50))
    c_j50 = cosine(ref, embed("/tmp/_t.jpg"))
    cv2.imwrite("/tmp/_t.jpg", whatsapp(prot))
    c_wa = cosine(ref, embed("/tmp/_t.jpg"))
    clean = cv2.imread(clean_p)
    sw_c = swapper.get(target.copy(), tf, largest_face(clean), paste_back=True)
    sw_p = swapper.get(target.copy(), tf, largest_face(prot), paste_back=True)
    cv2.imwrite(f"/tmp/step5-test/{name}-swap-clean.png", sw_c)
    cv2.imwrite(f"/tmp/step5-test/{name}-swap-prot.png", sw_p)
    c_sw_c = cosine(ref, embed(f"/tmp/step5-test/{name}-swap-clean.png"))
    c_sw_p = cosine(ref, embed(f"/tmp/step5-test/{name}-swap-prot.png"))
    with open(OUT, "a") as f:
        f.write(f"{name}: {m} | jpeg50 {c_j50:.4f} | whatsapp {c_wa:.4f} | "
                f"swap-clean {c_sw_c:.4f} | swap-prot {c_sw_p:.4f}\n")
    print(f"{name} done", flush=True)
print("ALL DONE")
