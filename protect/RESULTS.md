# Step 2 results — 2026-11-20 (v1: FaceNet surrogate)

Setup: PGD 200 steps, eps=8/255, alpha=1/255, face-box masked (+20%), optimized
against FaceNet (InceptionResnetV1/VGGFace2) cosine-to-clean. Measured with the
Step 1 ArcFace harness (buffalo_l). Test face: AI-generated fictional portrait.
Runtime: 15m58s on this CPU.

| Measurement | Value | Meaning |
|---|---|---|
| FaceNet cosine clean-vs-protected | **-0.8958** | surrogate fully fooled |
| **ArcFace cosine clean-vs-protected** | **0.9892** | **target NOT fooled** |
| PSNR | 45.36 dB | invisible |
| SSIM | 0.9998 | invisible |
| Max pixel change | 9/255 | within eps budget (+rounding) |

## Honest verdict: invisible YES, transfer NO

The perturbation is genuinely imperceptible, and it destroys the FaceNet
embedding. It does **not** transfer to ArcFace. Likely causes, in order:
1. **Alignment mismatch** — we optimized on a bbox crop+resize; ArcFace first
   warps the face with a 5-point similarity transform to 112x112. Resampling
   destroys high-frequency PGD noise tuned for a different preprocessing.
2. **Architecture mismatch** — FaceNet (InceptionResnet) vs ArcFace (ResNet50)
   adversarial transfer is weak at eps=8/255.

This matches the research warning (Phantom, CVPR 2026): generic FR
perturbations often fail downstream; identity-direction-aware, preprocessing-
matched attacks are needed.

## Step 2b (next): attack ArcFace directly
- Differentiable ArcFace in PyTorch (insightface arcface_torch weights),
  with the 5-point alignment warp **inside** the optimization loop
  (grid_sample), so the noise is optimized for the exact pixels ArcFace sees.
- Ensemble loss: ArcFace + FaceNet (+ CLIP later, IDGuardian-style).
- Same budget: eps=8/255. Success = ArcFace cosine < 0.35 (different-person
  territory) at PSNR >= 35 dB.

## Step 2b — 2026-11-20 (direct ArcFace attack, warp in loop): SUCCESS

Setup: buffalo_l ArcFace ONNX converted to PyTorch via onnx2torch (parity vs
ONNX runtime: cosine 1.000000). 5-point alignment warp inside the loop via
grid_sample (parity vs harness embed: 0.9999 after pixel-center fix). PGD 200
steps, eps=8/255, ensemble loss = ArcFace cosine + FaceNet cosine, face-masked.
Runtime: 5m57s CPU. Test face: AI-generated fictional portrait.

| Measurement | v1 (FaceNet only) | **Step 2b** |
|---|---|---|
| ArcFace cosine clean-vs-protected | 0.9892 | **-0.2886** |
| PSNR | 45.36 dB | 43.71 dB |
| SSIM | 0.9998 | 0.9997 |
| Max pixel change | 9/255 | 9/255 |

Success bar was ArcFace cosine < 0.35 (different-person territory, Step 1
measured 0.2002) at PSNR >= 35 dB. **Passed with margin** — the protected
photo's identity vector is now *farther* from the clean one than a different
person's is, and the photo looks untouched (verified visually).

Not yet measured (next steps): JPEG/WhatsApp robustness (Step 3), inswapper
swap-output identity (Step 4), enhancer survival, more faces/skin tones,
real photos. One generated face is a proof of mechanism, not a product claim.

## Step 3 — robustness (2026-11-20): protect2 FAILED on a second face; landmark shift diagnosed

protect2 on a new fictional face: PGD reported ensemble cosine sum -1.59, but the
harness (which re-detects landmarks on the protected image, like an attacker)
measured ArcFace cosine **0.9362 — not fooled**. Diagnosis: protected image
embedded with the CLEAN warp = -0.7273 (fooled); with the warp from landmarks
re-detected on the protected image = 0.9361. Landmark shift was only 1.8–4.6 px.
Step 2b's success was partly luck: pixel-exact noise does not survive re-alignment.

## Step 3b — warp-jitter EOT (protect3.py): SUCCESS, survives transforms

Fix: optimize the expected cosine over randomly jittered warps (landmark noise
σ=2 px, fresh every PGD step) plus the clean warp and FaceNet. New fictional
face, ε=8/255, 200 steps, CPU runtime 15m10s.

- ArcFace cosine clean-vs-protected (harness, re-detected): **-0.7188**
- PSNR **39.04 dB**, SSIM **0.9991**, max pixel change 9/255
- Visual: face looks like a normal photo; a faint hard mask rectangle is just
  visible on the flat background (feather the mask later).

Robustness battery (cosine vs clean; clean-control = same transform on the
clean photo, proving the transform itself does not break identity):

| transform   | protected | clean-ctrl |
|-------------|-----------|------------|
| none        | -0.6557   | 0.9960     |
| jpeg95      | -0.6524   | 0.9950     |
| jpeg85      | -0.6104   | 0.9906     |
| jpeg75      | -0.5680   | 0.9936     |
| jpeg65      | -0.5700   | 0.9887     |
| jpeg50      | -0.5036   | 0.9841     |
| resize0.75  | -0.6168   | 0.9937     |
| resize0.5   | -0.5684   | 0.9882     |
| whatsapp    | -0.5929   | 0.9863     |
| screenshot  | -0.3639   | 0.9837     |

Every transform keeps identity broken (bar: <0.35; different-person baseline
~0.20). Weakest: screenshot simulation (-0.36), still broken.

Not yet measured: inswapper end-to-end swap (Step 4), GFPGAN enhancer pass,
diffusion purification, other faces/skin tones, real photos, human visibility.

## Step 4 — inswapper end-to-end + GFPGAN enhancer (2026-12-01): swap PASSES, enhancer chain is the weak point

Fresh fictional source face, protect3 (cosine -0.6868, PSNR 38.87 dB). inswapper_128
swap onto a different target face; GFPGAN v1.4 (ONNX) as enhancer. ArcFace cosine
of every output vs the clean source (bar <0.35; different-person ~0.20):

| path                                              | cosine  | verdict |
|---------------------------------------------------|---------|---------|
| swap from CLEAN source (control)                  | 0.8830  | swap works |
| swap from PROTECTED source                        | -0.5783 | PASS — output is not the person |
| protected swap output + GFPGAN                    | -0.3695 | PASS — still broken |
| GFPGAN directly on protected photo (purification) | 0.4735  | FAIL bar — partial identity recovery |
| swap from GFPGAN-enhanced protected source        | 0.3828  | FAIL bar — narrowly above 0.35 |

Honest reading: the protection defeats the swap itself, even when the swap
output is enhanced. The weak point is an attacker who enhances/restores the
protected photo BEFORE swapping: GFPGAN heals part of the perturbation
(0.47 on the photo), and the full enhance-then-swap chain lands at 0.38 —
above different-person territory but far below a convincing match (control
0.88). The kill rule ("similarity returns to clean levels after enhancer")
is NOT triggered — nothing returned to ~0.9 — but the <0.35 success bar
failed on both enhancer-first rows. Next hardening option if pursued:
purification-in-the-loop EOT (train against an enhancer proxy during PGD).

Not yet measured: diffusion purification (stronger than GFPGAN), other
swappers/editors, real photos, more faces/skin tones, human visibility check.
Models are local only (models/, gitignored): inswapper + GFPGAN weights are
non-commercial research licences — fine for this test, blocker for a product.

## Step 5 — breadth across faces (2026-12-01): 4/4 PASS

protect3 + inswapper on four new fictional faces (same target as Step 4).
Cosines vs clean source; bar <0.35; PSNR ~39 dB on all (invisible range).

| face     | direct | jpeg50 | whatsapp | swap-clean | swap-prot |
|----------|--------|--------|----------|------------|-----------|
| pk-man   | -0.612 | -0.351 | -0.322   | 0.887      | -0.530    |
| pk-woman | -0.650 | -0.400 | -0.535   | 0.863      | -0.559    |
| bk-man   |  0.046 | -0.080 |  0.038   | 0.901      | -0.020    |
| ea-woman | -0.796 | -0.730 | -0.742   | 0.859      | -0.655    |

All protected swaps land in different-person territory; all controls swap
normally (0.86–0.90). Weakest direct embedding break is bk-man (0.046, still
under the bar; its swap output is essentially unrelated at -0.020).

Visibility pack: side-by-side clean|protected pairs saved locally
(hifazat-test-proof/step5-*-pair.png) for a human check — the human study
itself (5–10 people, can-you-spot-it) is still to run with Salal.
Still open: GFPGAN-first chain (Step 4 weak point), diffusion purification,
real photos, mask feathering.

## Step 6 — purification hardening (protect4.py, 2026-12-01): enhancer chain FIXED, visibility REGRESSED

protect4 = protect3 + differentiable purification proxies in the EOT loop
(Gaussian blur, downscale-upscale) + feathered mask. New fictional face,
200 steps, CPU 19m55s. Step 4 comparison numbers in brackets.

| path                                     | cosine        | verdict |
|------------------------------------------|---------------|---------|
| protected photo (direct)                 | -0.779        | PASS    |
| GFPGAN on protected photo                | 0.274 [0.474] | PASS — now under bar |
| swap from protected source               | -0.606 [-0.578]| PASS   |
| swap from GFPGAN-enhanced source         | 0.180 [0.383] | PASS — different-person territory |

The Step 4 kill-chain is closed: an attacker who enhances first no longer
gets identity back at ε≤8/255.

Cost, honestly: PSNR dropped to **35.49 dB** (protect3: ~39) and visual
inspection of the protected image shows mottled/blocky texture on the face
and faint colour patches on the flat background — the purification-robust
noise is lower-frequency and more visible. protect4 does NOT meet the
"eyes can't catch it" bar as cleanly as protect3. It is a robustness
variant, not yet the default. Tuning path (Step 6b, not done): tighter
landmark-hull mask instead of the feathered box, lower weight on the
purification views, re-check visibility vs the enhancer numbers.
