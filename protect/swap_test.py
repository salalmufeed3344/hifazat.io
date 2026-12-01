"""Hifazat Step 4 — end-to-end honesty test.

Swap with clean vs protected source onto the same target (inswapper), measure
ArcFace cosine of each output vs the clean source. Then GFPGAN-enhance the
protected swap output and the protected photo itself (purification check) and
re-measure. Bar: protected path stays < 0.35 at eps<=8/255.
Enhancer runs gfpgan_1.4.onnx (GFPGAN v1.4 weights, ONNX export) — same model
as the .pth, no basicsr dependency.
"""
import sys
import cv2
import numpy as np
import onnxruntime as ort

sys.path.insert(0, "../harness")
from embed import embed, cosine, _get_app  # noqa: E402
from insightface.model_zoo import get_model  # noqa: E402

MODELS = "../models"
GFPGAN_TEMPLATE = np.array([[192.98138, 239.94708], [318.90277, 240.19366],
                            [256.63416, 314.01935], [201.26117, 371.41043],
                            [313.08905, 371.15118]], dtype=np.float32)


def largest_face(img):
    faces = _get_app().get(img)
    return max(faces, key=lambda f: (f.bbox[2] - f.bbox[0]) * (f.bbox[3] - f.bbox[1]))


def enhance(sess, img):
    """GFPGAN: align face to 512 template, run model, paste back with soft mask."""
    face = largest_face(img)
    M, _ = cv2.estimateAffinePartial2D(face.kps.astype(np.float32), GFPGAN_TEMPLATE, method=cv2.LMEDS)
    aligned = cv2.warpAffine(img, M, (512, 512))
    x = cv2.cvtColor(aligned, cv2.COLOR_BGR2RGB).astype(np.float32) / 255.0
    x = (x - 0.5) / 0.5
    inp = {sess.get_inputs()[0].name: x.transpose(2, 0, 1)[None]}
    y = sess.run(None, inp)[0][0].transpose(1, 2, 0)
    y = np.clip((y + 1) / 2, 0, 1)
    restored = cv2.cvtColor((y * 255).astype(np.uint8), cv2.COLOR_RGB2BGR)
    Minv = cv2.invertAffineTransform(M)
    back = cv2.warpAffine(restored, Minv, (img.shape[1], img.shape[0]))
    mask = cv2.warpAffine(np.full((512, 512), 255, np.uint8), Minv, (img.shape[1], img.shape[0]))
    mask = cv2.GaussianBlur(mask, (0, 0), 8).astype(np.float32)[:, :, None] / 255.0
    return (back * mask + img * (1 - mask)).astype(np.uint8)


def cos_to(img_bgr, ref_emb, tag):
    cv2.imwrite(f"/tmp/step6-test/{tag}.png", img_bgr)
    return cosine(ref_emb, embed(f"/tmp/step6-test/{tag}.png"))


if __name__ == "__main__":
    clean_p, prot_p, target_p = sys.argv[1], sys.argv[2], sys.argv[3]
    providers = ["CPUExecutionProvider"]
    swapper = get_model(f"{MODELS}/inswapper_128.onnx", providers=providers)
    gfpgan = ort.InferenceSession(f"{MODELS}/gfpgan_1.4.onnx", providers=providers)

    clean, prot, target = cv2.imread(clean_p), cv2.imread(prot_p), cv2.imread(target_p)
    ref = embed(clean_p)
    tf = largest_face(target)

    swap_clean = swapper.get(target.copy(), tf, largest_face(clean), paste_back=True)
    swap_prot = swapper.get(target.copy(), tf, largest_face(prot), paste_back=True)

    print(f"protected photo (direct):        {cosine(ref, embed(prot_p)):.4f}")
    print(f"swap from CLEAN source (control): {cos_to(swap_clean, ref, 'swap_clean'):.4f}")
    print(f"swap from PROTECTED source:       {cos_to(swap_prot, ref, 'swap_prot'):.4f}")
    print(f"swap-prot + GFPGAN enhancer:      {cos_to(enhance(gfpgan, swap_prot), ref, 'swap_prot_gfpgan'):.4f}")
    print(f"protected photo + GFPGAN (purify): {cos_to(enhance(gfpgan, prot), ref, 'prot_gfpgan'):.4f}")
