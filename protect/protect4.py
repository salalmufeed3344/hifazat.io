"""Hifazat Step 6 — hardening against the enhancer-first chain.

Step 4's weak point: GFPGAN on the protected photo recovered identity to
0.47, and swap-from-enhanced-source landed at 0.383 (bar <0.35). GFPGAN is
not differentiable, so protect4 trains against differentiable purification
proxies inside the EOT loop — Gaussian blur and downscale-upscale, the
smoothing operations enhancers/restorers effectively perform — on top of
protect3's warp jitter. Mask is feathered (blurred edges) to remove the
hard rectangle edge noted in Step 3b.
"""
import sys
import cv2
import numpy as np
import torch
import torch.nn.functional as F

sys.path.insert(0, "../harness")
from embed import _get_app  # noqa: E402
from protect import face_box  # noqa: E402
from protect2 import EPS, ALPHA, STEPS, _facenet_embed  # noqa: E402
from protect3 import _theta_from_kps, _arc_embed, rng  # noqa: E402


def _blur(x, k=5):
    kernel = torch.ones(1, 1, k, k, device=x.device) / (k * k)
    return F.conv2d(F.pad(x, (k // 2,) * 4, mode="reflect"),
                    kernel.repeat(3, 1, 1, 1), groups=3)


def _downup(x, scale=0.5):
    h, w = x.shape[-2:]
    return F.interpolate(F.interpolate(x, scale_factor=scale, mode="bilinear",
                                       align_corners=False),
                         size=(h, w), mode="bilinear", align_corners=False)


def _feathered_mask(shape, box):
    m = np.zeros(shape[:2], dtype=np.float32)
    x1, y1, x2, y2 = box
    m[y1:y2, x1:x2] = 1.0
    m = cv2.GaussianBlur(m, (0, 0), sigmaX=max(8.0, (x2 - x1) / 16))
    return torch.from_numpy(m).view(1, 1, *m.shape).repeat(1, 3, 1, 1)


def protect4(in_path, out_path, steps=STEPS):
    img = cv2.imread(in_path)
    if img is None:
        raise ValueError(f"cannot read image: {in_path}")
    faces = _get_app().get(img)
    f = max(faces, key=lambda f: (f.bbox[2] - f.bbox[0]) * (f.bbox[3] - f.bbox[1]))
    kps, box = f.kps.astype(np.float64), face_box(img)
    x = torch.from_numpy(cv2.cvtColor(img, cv2.COLOR_BGR2RGB)).permute(2, 0, 1).float().unsqueeze(0) / 255.0
    mask = _feathered_mask(img.shape, box)
    theta0 = _theta_from_kps(kps, img.shape)
    with torch.no_grad():
        t_arc, t_face = _arc_embed(x, theta0), _facenet_embed(x, box)
    delta = torch.zeros_like(x, requires_grad=True)
    for _ in range(steps):
        adv = (x + delta).clamp(0, 1)
        jit = _theta_from_kps(kps + rng.normal(0, 2.0, kps.shape), img.shape)
        loss = (F.cosine_similarity(_arc_embed(adv, theta0), t_arc).mean()
                + F.cosine_similarity(_arc_embed(adv, jit), t_arc).mean()
                + F.cosine_similarity(_arc_embed(_blur(adv), jit), t_arc).mean()
                + F.cosine_similarity(_arc_embed(_downup(adv), jit), t_arc).mean()
                + F.cosine_similarity(_facenet_embed(adv, box), t_face).mean())
        loss.backward()
        with torch.no_grad():
            delta -= ALPHA * delta.grad.sign() * mask
            delta.clamp_(-EPS, EPS)
            delta.grad.zero_()
    out = ((x + delta.detach()).clamp(0, 1).squeeze(0).permute(1, 2, 0).numpy() * 255).astype(np.uint8)
    cv2.imwrite(out_path, cv2.cvtColor(out, cv2.COLOR_RGB2BGR))
    return float(loss.item())


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit("usage: protect4.py <input> <output>")
    print(f"final EOT ensemble cosine sum vs clean: {protect4(sys.argv[1], sys.argv[2]):.4f}")
