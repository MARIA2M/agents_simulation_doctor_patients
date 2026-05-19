# AHEAD Agent — Meta-Evaluation Report

**Run date:** 2026-05-19
**Patients:** 10 (HIV × 5, CLL × 5)
**Models:** doctor/scorer = `llama3.2`, patient = `dolphin-llama3`, embeddings = `nomic-embed-text`

Each patient was interviewed by the doctor LLM across 9 B-IPQ questions and 4 BMQ questions. The scorer LLM extracted a numeric score from each exchange. Those inferred scores were compared against the ground-truth values in the patient's JSON profile. This report aggregates those comparisons across all 10 patients.

---

## B-IPQ Results (scale 0–10)

The B-IPQ has 8 scored numeric dimensions (the 9th, Causes, is qualitative). With 10 patients that gives **80 dimension-observations** in total.

### Aggregate metrics

| Metric | Value | Interpretation |
|---|---|---|
| **Pooled MAE** | 1.762 | On average, the scorer was 1.76 points away from the ground truth on a 0–10 scale — roughly 18% of the full range. This is moderate accuracy. |
| **Pooled Median AE** | 2.000 | The typical error is 2 points. The median being higher than the mean suggests most errors cluster around 2, with some very accurate runs pulling the mean down slightly. |
| **Pooled Bias** | +1.212 | The scorer over-estimates by 1.2 points on average. Every dimension is positive — this is a systematic upward drift, not random noise. |
| **Within ±1** | 39/80 — 48.8% | Just under half of all scored dimensions land within 1 point of ground truth. |
| **Within ±2** | 60/80 — 75.0% | Three-quarters of scores are within 2 points — meaning gross misses (off by 3+) account for 1 in 4 scores. |
| **Mean Pearson r** | 0.688 | Across patients, the scorer's 8-dimensional score vector correlates with ground truth at r ≈ 0.69. This means the system is reasonably good at knowing *which* dimensions are high vs low for a patient, even when the absolute values are off. |

> **MAE vs Pearson r:** These measure different things. MAE captures magnitude of error — how far off is each score. Pearson r captures ordinal structure — does the system rank the dimensions in the right order? A high r with high MAE means the scores are systematically offset (e.g. always over by ~1.2) but the profile shape is correct. A low r means the errors are structurally wrong — the system thinks dimension A is high when it's actually low. At r = 0.688 the system has useful but imperfect structural accuracy.

> **Why bias matters:** A consistent +1.2 bias means the model is not just noisy — it is systematically reading patients as sicker or more distressed than they are. This likely comes from the scorer prompt or the patient LLM's tendency toward expressive language that sounds high-severity even when the underlying ground-truth score is moderate. This is correctable with prompt calibration.

### Per-dimension breakdown

| Dimension | MAE | Bias | Within ±1 | Within ±2 |
|---|---|---|---|---|
| Consequences | 1.90 | +1.70 | 40% | 70% |
| Timeline | 1.40 | +0.00 | 40% | 100% |
| Personal control | 1.50 | +0.90 | 50% | 80% |
| Treatment control | 1.70 | +1.50 | 50% | 80% |
| Identity | 2.10 | +1.70 | 50% | 60% |
| Concern | 1.90 | +1.30 | 60% | 70% |
| Coherence | 1.50 | +1.10 | 50% | 80% |
| Emotional response | 2.10 | +1.50 | 50% | 60% |

**Easiest dimension — Timeline** (MAE 1.40, zero net bias, 100% within ±2): Timeline is binary in character — patients either say "forever" or describe it as manageable. The LLM picks up on these cues reliably, and the scorer does not systematically over- or under-estimate it.

**Hardest dimensions — Identity and Emotional response** (both MAE 2.10, only 60% within ±2): These are the most subjective and emotionally-laden dimensions. The patient LLM tends to produce expressive, distressed-sounding language regardless of the underlying score (because `dolphin-llama3` defaults to emotional responses), and the scorer interprets this as a high score even when the ground-truth profile is mild.

**Consequences and Concern** show the worst bias (+1.70 and +1.30 respectively), meaning the system persistently treats patients as more severely impacted and more worried than the profile actually specifies. These are dimensions where the patient's language is naturally dramatic even at moderate ground-truth values.

---

## BMQ Results (scale 1.0–5.0)

The BMQ has 4 dimensions scored on a 1–5 float scale. With 10 patients that gives **40 dimension-observations**.

> **Important context for interpreting BMQ accuracy:** The ±0.5 threshold on a 1–5 scale is equivalent to ±1 on a 0–10 scale — the same absolute proportional demand. However, because the scorer must output a float (not an integer) and the scale is narrower, it is structurally harder to be precise.

### Aggregate metrics

| Metric | Value | Interpretation |
|---|---|---|
| **Pooled MAE** | 1.347 | Average error of 1.35 on a 4-point range (1–5). Proportionally, this is worse than the B-IPQ result — roughly 34% of the full scale. |
| **Pooled Bias** | +1.157 | The scorer over-estimates by 1.16 points on average. Same systematic direction as B-IPQ. |
| **Within ±0.5** | 6/40 — 15.0% | Only 15% of BMQ scores land within half a point of ground truth. This is poor precision. |
| **Within ±1** | 16/40 — 40.0% | 40% are within 1 full point. Meaningfully worse than the B-IPQ ±1 rate (48.8%), despite the B-IPQ having a stricter absolute threshold on a wider scale. |

### Per-dimension breakdown

| Dimension | MAE | Bias | Within ±0.5 | Within ±1 |
|---|---|---|---|---|
| Specific-Necessity | 0.98 | +0.98 | 40% | 60% |
| Specific-Concerns | 1.51 | +1.51 | 10% | 40% |
| General-Harm | 1.19 | +0.67 | 10% | 40% |
| General-Overuse | 1.71 | +1.47 | 0% | 20% |

**Best dimension — Specific-Necessity** (MAE 0.98, 60% within ±1): Patients tend to speak clearly about whether they feel their medication is necessary. The signal is strong and the scorer recovers it reasonably well.

**Worst dimension — General-Overuse** (MAE 1.71, 0% within ±0.5, 20% within ±1): This asks about attitudes toward prescribing in general — an abstract, societal-level belief. The patient LLM does not tend to surface this spontaneously, and when the doctor asks, the response is vague. The scorer then defaults to a high-concern interpretation. Ground-truth values for this dimension are often moderate (2–3), while the scorer outputs 4–5.

**Specific-Concerns** has the highest bias of any dimension (+1.51): Patients talk about medication concerns in emotionally vivid language, which the scorer reads as high severity regardless of the actual ground truth.

---

## Disease-Group Comparison

| Disease | MAE | Bias | Within ±1 | Mean Pearson r |
|---|---|---|---|---|
| HIV | 1.900 | +1.350 | 45% | 0.553 |
| CLL | 1.625 | +1.075 | 52% | 0.822 |

CLL patients score consistently better on every metric, most strikingly on Pearson r (0.822 vs 0.553). This suggests the system recovers the relative structure of CLL patients' belief profiles more faithfully.

**Likely explanation:** CLL patients in this cohort tend to have more differentiated belief profiles — some dimensions high, others low — which gives the scorer more to work with. HIV patients in this cohort are skewed toward globally positive beliefs (well-controlled disease, high treatment confidence), making the score vectors more uniform and harder to rank correctly. When most scores are 7–9, a slight misjudgement inverts the ordering, collapsing Pearson r.

The lower HIV bias (+1.35 vs +1.08) follows the same pattern: moderate-scoring CLL profiles give more room for the scorer to land at different points; HIV profiles scored near the top of the scale have less headroom to be over-estimated.

---

## Per-Patient Summary

| Patient | MAE | Bias | Within ±1 | Pearson r | BMQ MAE |
|---|---|---|---|---|---|
| CLL-001 | 1.375 | +1.125 | 4/8 | 0.808 | 1.725 |
| CLL-002 | 0.750 | −0.250 | 7/8 | 0.934 | 1.500 |
| CLL-003 | 2.500 | +2.250 | 2/8 | 0.889 | 2.125 |
| CLL-004 | 1.750 | +0.500 | 4/8 | 0.861 | 0.775 |
| CLL-005 | 1.750 | +1.750 | 4/8 | 0.619 | 1.650 |
| HIV-001 | 2.250 | +2.000 | 4/8 | 0.556 | 1.050 |
| HIV-002 | 1.250 | +1.000 | 5/8 | 0.794 | 1.350 |
| HIV-003 | 1.500 | −0.250 | 4/8 | 0.586 | 1.000 |
| HIV-004 | 1.750 | +1.250 | 4/8 | 0.831 | 1.050 |
| HIV-005 | 2.750 | +2.750 | 1/8 | 0.000 | 1.250 |

### Notable patients

**CLL-002 — best run** (MAE 0.75, 7/8 within ±1, r = 0.934): Near-perfect structural recovery with low absolute error. Negative bias (−0.25) — one of only two patients where the scorer slightly under-estimated. This patient's profile likely has a well-differentiated set of belief scores that the patient LLM expressed naturally and the scorer parsed cleanly.

**HIV-005 — worst run** (MAE 2.75, 1/8 within ±1, r = 0.000): Pearson r of 0.000 means the inferred score vector has zero linear correlation with ground truth — the scorer effectively produced random-relative scores. Worth inspecting `transcript_HIV-005.json` to understand what went wrong: the patient LLM may have produced highly repetitive responses (visible in the output: several patient turns appear duplicated), which would scramble the scorer's ability to differentiate across questions.

**CLL-003 — worst CLL run** (MAE 2.50, bias +2.25, only 2/8 within ±1): Despite an excellent Pearson r (0.889 — structural ordering is correct), the absolute error is high. This is a profile where the scorer consistently over-estimates by ~2.25 points. The relative ranking is right but the calibration is off.

---

## Summary of Key Findings

### What works
- The system reliably recovers the **relative ordering** of belief dimensions (mean r = 0.688). It knows which dimensions a patient scores high vs low, even when the absolute values drift.
- **Timeline** is scored most accurately — close to zero net bias, all scores within ±2.
- **CLL structural accuracy** is strong (mean r = 0.822), suggesting the system handles complex, differentiated profiles well.

### What needs improvement

1. **Systematic positive bias (+1.2 B-IPQ, +1.2 BMQ)** is the single biggest issue. The scorer is not anchored to the patient's literal words — it interprets expressive language as high severity even when the profile is moderate. Fix: add explicit calibration instruction to the scorer prompt ("score based only on what the patient directly stated, not implied distress").

2. **BMQ precision is poor** (15% within ±0.5). The 1–5 float scale with abstract questions (especially General-Overuse) is harder for the system to pin. Fix: add few-shot examples to the BMQ scorer prompt showing what a 2.0 vs a 4.0 sounds like in natural language.

3. **HIV-005 response duplication** caused a complete scoring failure. The patient LLM occasionally enters a repetitive loop; the scorer cannot differentiate between questions when the responses are nearly identical. Fix: add a deduplication or repetition-detection check in the patient node, or increase temperature variation between turns.

4. **Identity and Emotional response** are consistently the hardest dimensions (both MAE 2.10). These are inherently subjective, and the patient LLM's natural expressiveness creates upward noise. Fix: consider anchoring the patient LLM more tightly to the numeric scale in its system prompt for these dimensions.
