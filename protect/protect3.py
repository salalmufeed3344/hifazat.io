"""Hifazat Step 3b — warp-jitter EOT: survive the attacker's re-detection.

Step 3 diagnosis: protect2 fooled ArcFace under the CLEAN warp (-0.73) but not
under the warp from landmarks re-detected on the protected image (0.94) — a
1.8-4.6 px landmark shift destroyed pixel-exact noise. Fix: optimize the
expected cosine over randomly jittered warps (landmark noise), so the
perturbation works for a neighborhood of alignments, not one exact warp.
"""
import sys
import cv2
import numpy as np
import torch
import torch.nn.functional as F
from skimage.transform import SimilarityTransform

sys.path.insert(0, "../harness")
from embed import _get_app  # noqa: E402
from protect import face_box, _facenet  # noqa: E402
from protect2 import _arcface_model, _facenet_embed, TEMPLATE, EPS, ALPHA, STEPS  # noqa: E402

rng = np.random.default_rng(0)


def _theta_from_kps(kps, shape):
    tform = SimilarityTransform()
    tform.estimate(kps.astype(np.float32), TEMPLATE)
    M = np.vstack([tform.params[:2], [0, 0, 1]]).astype(np.float64)
    M_inv = np.linalg.inv(M)
    h, w = shape[:2]
    dst_n = np.array([[-1, -1], [1, -1], [-1, 1]], dtype=np.float64)
    dst_px = (dst_n + 1) / 2 * 112 - 0.5
    src_px = (M_inv @ np.hstack([dst_px, np.ones((3, 1))]).T).T[:, :2]
    src_n = (src_px + 0.5) / np.array([w, h]) * 2 - 1
    A = np.hstack([dst_n, np.ones((3, 1))])
    return torch.from_numpy(np.linalg.solve(A, src_n).T.astype(np.float32)).unsqueeze(0)


def _arc_embed(x, theta):
    grid = F.affine_grid(theta, size=(1, 3, 112, 112), align_corners=False)
    crop = F.grid_sample(x, grid, mode="bilinear", padding_mode="zeros", align_corners=False)
    return _arcface_model()((crop - 0.5) / 0.5)


def protect3(in_path, out_path, steps=STEPS):
    img = cv2.imread(in_path)
    if img is None:
        raise ValueError(f"cannot read image: {in_path}")
    faces = _get_app().get(img)
    f = max(faces, key=lambda f: (f.bbox[2] - f.bbox[0]) * (f.bbox[3] - f.bbox[1]))
    kps, box = f.kps.astype(np.float64), face_box(img)
    x = torch.from_numpy(cv2.cvtColor(img, cv2.COLOR_BGR2RGB)).permute(2, 0, 1).float().unsqueeze(0) / 255.0
    mask = torch.zeros_like(x)
    x1, y1, x2, y2 = box
    mask[:, :, y1:y2, x1:x2] = 1.0
    theta0 = _theta_from_kps(kps, img.shape)
    with torch.no_grad():
        t_arc, t_face = _arc_embed(x, theta0), _facenet_embed(x, box)
    delta = torch.zeros_like(x, requires_grad=True)
    for _ in range(steps):
        adv = (x + delta).clamp(0, 1)
        jittered = kps + rng.normal(0, 2.0, kps.shape)  # ~re-detection landmark noise
        loss = (F.cosine_similarity(_arc_embed(adv, theta0), t_arc).mean()
                + F.cosine_similarity(_arc_embed(adv, _theta_from_kps(jittered, img.shape)), t_arc).mean()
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
        sys.exit("usage: protect3.py <input> <output>")
    print(f"final EOT ensemble cosine sum vs clean: {protect3(sys.argv[1], sys.argv[2]):.4f}")
