# EVALUATION PROTOCOL

Goal: measure accuracy, spoof resistance and speed honestly, with enough
detail that another person could repeat it.

## 1. Participants
- At least 8 to 10 volunteers; more is better.
- Each signs the consent form (`PRIVACY_AND_CONSENT.md`) before any capture.
- Use anonymised ids (P01, P02, ...). Keep the name-to-id table separate and local.

## 2. Capture protocol
Sessions on at least two different days.
- Enrollment session: 5 to 10 frontal and slightly turned images, normal light.
- Test sessions: short clips or about 10 frames per condition below.

Condition matrix (not every combination is needed; cover each factor):
| Factor | Levels |
|---|---|
| Lighting | normal, dim, backlit |
| Distance | 0.5 m, 1 m, 2 m, 3 m |
| Pose (yaw) | frontal, about 20 degrees, about 40 degrees |
| Accessories | none, glasses, cap, mask |
| Expression | neutral, smile |

Data layout:
```
data/eval/P01/session1/normal_1m_frontal/*.jpg
data/eval/metadata.csv   (person, session, light, distance, yaw, accessory, file)
```
Enrollment images are never used as test images.

## 3. Metrics
- Genuine score: similarity of two images of the same person. Impostor score: different people.
- FAR (false accept rate): impostor attempts accepted / impostor attempts.
- FRR (false reject rate): genuine attempts rejected / genuine attempts.
- TAR at fixed FAR = 1 - FRR when FAR is fixed (report at 1e-2, 1e-3 where data allows).
- EER: point where FAR equals FRR (a summary only, not an operating point).
- Rank-1 identification accuracy on the gallery.
- APCER: attack presentations wrongly accepted / attack presentations. BPCER: real presentations wrongly rejected as attacks / real presentations.
- Latency (ms per stage) and FPS on the GTX 1650 and on CPU only.

## 4. Experiments
| Id | Question | Procedure | Output |
|---|---|---|---|
| E1 | Which models are best for us? | Run SCRFD+ArcFace, YuNet+SFace and a lighter pack on the same data | Table: TAR at fixed FAR vs latency |
| E2 | Where should thresholds sit? | Compute genuine and impostor scores, plot ROC/DET | ROC/DET PNG, threshold table, chosen tau for each mode |
| E3 | Does the quality gate help? | Same data with the gate on and off | FRR and rejection rate per condition |
| E4 | Does voting help? | Single frame vs k-of-n | FAR and FRR for each setting |
| E5 | Does liveness work? | Spoof protocol below | APCER and BPCER per attack type |
| E6 | Is it fast enough? | Time each stage over 500 frames | ms per stage, FPS, GPU vs CPU |

## 5. Spoof protocol (E5)
Attacks, using only photos and videos of consenting volunteers:
- Printed photo (A4, glossy and matte)
- Photo shown on a phone screen
- Video replay on a phone
- Video replay on a tablet
Mask attacks are out of scope unless a safe, consented method is available.

For each attack and each volunteer, make at least 10 attempts, varying
distance and angle. Log accepted or rejected, the liveness score and the
final decision. Also run the same number of real presentations to get BPCER.
Report every attack type separately; do not average them away.

## 6. Statistics and honesty
- Always report the number of trials next to every rate.
- Give 95% confidence intervals (Wilson interval for proportions).
- Rule of three: if there are zero errors in n trials, the 95% upper bound on
  the true error rate is about 3/n. With 1,000 impostor trials you cannot
  claim a FAR below about 0.3%.
- Small volunteer counts limit generalization; say so in the report.
- Do not tune thresholds on the same data used to report final results; hold out a test split.

## 7. Reproducibility
- Fixed random seeds, scripts in `frs/eval`, outputs to `results/` as CSV and PNG.
- Record software versions (Python, onnxruntime, insightface, OpenCV) and hardware.
- Summarize every run in `docs/results.md` with the date and the config used.

## 8. Report skeleton
1. Setup (hardware, software, volunteers, conditions)
2. Model comparison (E1)
3. Threshold selection (E2) and ablations (E3, E4)
4. Liveness results (E5) with limits
5. Efficiency (E6)
6. Limitations and future work
