"""Step 6 eval — full chain on a protect4 output, same rows as Step 4."""
import sys
import cv2
import onnxruntime as ort

sys.path.insert(0, "../harness")
from embed import embed, cosine  # noqa: E402
from insightface.model_zoo import get_model  # noqa: E402
from swap_test import largest_face, enhance, cos_to  # noqa: E402

if __name__ == "__main__":
    clean_p, prot_p, target_p = sys.argv[1], sys.argv[2], sys.argv[3]
    swapper = get_model("../models/inswapper_128.onnx", providers=["CPUExecutionProvider"])
    gfpgan = ort.InferenceSession("../models/gfpgan_1.4.onnx", providers=["CPUExecutionProvider"])
    clean, prot, target = cv2.imread(clean_p), cv2.imread(prot_p), cv2.imread(target_p)
    ref, tf = embed(clean_p), largest_face(target)
    print(f"protected photo (direct):          {cosine(ref, embed(prot_p)):.4f}")
    print(f"GFPGAN on protected photo:         {cos_to(enhance(gfpgan, prot), ref, 's6_prot_gfpgan'):.4f}")
    sw = swapper.get(target.copy(), tf, largest_face(prot), paste_back=True)
    print(f"swap from PROTECTED source:        {cos_to(sw, ref, 's6_swap_prot'):.4f}")
    enh_prot = cv2.imread("/tmp/step6-test/s6_prot_gfpgan.png")
    sw2 = swapper.get(target.copy(), tf, largest_face(enh_prot), paste_back=True)
    print(f"swap from GFPGAN-enhanced source:  {cos_to(sw2, ref, 's6_swap_enh'):.4f}")
