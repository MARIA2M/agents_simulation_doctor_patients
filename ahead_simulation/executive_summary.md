Executive Summary
Purpose

We investigated whether a synthetic doctor agent, conducting a naturalistic clinical consultation with a synthetic patient, could accurately infer the patient's underlying beliefs about their illness and treatment -- without administering any formal questionnaire. The patient's true beliefs were defined by a pre-assigned ground-truth profile (questionnaire scores), allowing us to measure the doctor's inference accuracy against a known standard.
What was done

We designed and executed 10 simulated medical consultations between two AI agents:

    A patient agent that role-played a person with a chronic illness (5 with Chronic Lymphocytic Leukemia, 5 with HIV), expressing pre-assigned beliefs about the illness and its treatment through natural dialogue.
    A doctor agent that conducted an empathic clinical interview, then produced a structured report including its best estimate of the patient's belief profile.

Each patient was given a ground-truth profile specifying scores on the Brief Illness Perception Questionnaire (B-IPQ) (8 dimensions, 0-10 scale) and the Beliefs about Medicines Questionnaire (BMQ) (4 sub-scales, 1.0-5.0 scale). The patient was instructed to express these beliefs through natural speech -- mentioning fatigue, worry, trust in medication, confusion, or minimisation as appropriate -- but never to state questionnaire answers directly.

The doctor, unaware of the actual scores, inferred a full profile for each patient based solely on the conversation, and provided a rationale for each inferred score.
Key Findings
1. The doctor captures the direction of patient beliefs well

The correlation between ground truth and inferred scores was strong:
Instrument 	Pearson r 	Data points
B-IPQ (illness perceptions) 	0.78 	72
BMQ (medication beliefs) 	0.70 	36

This means the doctor reliably distinguishes patients who perceive their illness as severe, chronic, and uncontrollable from those who see it as manageable and well-understood. When a patient truly scores high on consequences or concern, the doctor almost always detects it.
2. The doctor systematically overestimates severity

Despite good directional accuracy, the doctor consistently overestimated how negatively patients perceived their illness:

    Mean bias on the B-IPQ: +1.14 points on a 0-10 scale
    Overestimated in 44 out of 52 non-exact predictions (85%)
    The bias was strongest for Consequences (+1.89), Personal Control (+1.67), and Identity/symptoms (+1.67)

When a patient mentioned any distress, the doctor interpreted it as indicating a more severe belief than was actually the case. A patient who said "I get tired sometimes" might be at a true consequences score of 4, but the doctor would infer 7 or 8.
3. Treatment beliefs are inferred with different accuracy depending on specificity
Belief type 	MAE 	Bias 	Assessment
Specific Necessity ("I need this drug") 	0.53 	+0.44 	Good
Specific Concerns ("This drug worries me") 	0.60 	+0.22 	Good
General Harm ("Medicines are harmful") 	0.89 	-0.69 	Moderate
General Overuse ("Doctors over-prescribe") 	1.03 	-1.03 	Weak

Beliefs about the specific prescribed medication were well-inferred because patients discuss them directly. General attitudes toward medicines and the medical system were systematically underestimated -- the doctor assumed patients trusted the medical system more than they actually did.
4. Some patients are much harder to read than others
Difficulty 	Patients 	B-IPQ MAE 	Why
Easy 	HIV-003, CLL-001, CLL-003, HIV-001 	0.75-0.88 	Clear, extreme, or well-articulated profiles
Moderate 	CLL-002, HIV-002 	1.12-1.75 	Mixed signals or complex coping
Hard 	CLL-005, HIV-005, HIV-004 	2.00-2.38 	Ambiguous mid-range profiles or emotional flooding

The hardest patient to assess was HIV-004 (diagnosed 6 weeks ago, in acute emotional crisis). The patient's intense anxiety overflowed into every dimension: the doctor inferred consequences of 9 (ground truth: 5), identity of 7 (ground truth: 4), and personal control of 7 (ground truth: 3). Strong emotion contaminates inference on adjacent dimensions.

The second hardest was HIV-005 (a home health aide who took "drug holidays" and minimized her illness). Her true concern was 3 out of 10; the doctor inferred 7. Her true necessity belief was 2.8; the doctor inferred 4.5. Patients who normalise or minimise their illness are misread as more concerned than they are -- but not because they are hiding concern. They genuinely are less concerned, and the doctor's clinical instinct assumes the opposite.
5. One simulation failed entirely

For CLL-004 -- the most clinically complex patient (advanced CLL, second-line treatment, multiple comorbidities, age 71) -- the doctor responded to the patient's pressing clinical questions with a detailed care plan but did not produce the required structured report. This represents a task-priority failure: under high clinical complexity, the assessment protocol was abandoned in favour of immediate care.
Overall Accuracy Summary
Metric 	B-IPQ (0-10) 	BMQ (1.0-5.0)
Mean Absolute Error 	1.42 	0.76
Median Absolute Error 	1.0 	0.50
Pearson r 	0.78 	0.70
Exact matches 	28% 	6%
Within tolerance 	79% within 2 pts 	75% within 1.0
Mean bias 	+1.14 (overestimate) 	-0.26 (slight underestimate)
Reports produced 	9 / 10 	9 / 10
Implications

    Naturalistic clinical conversation can reveal patient beliefs. A correlation of 0.78 on illness perceptions obtained purely from dialogue -- without any questionnaire -- suggests that much of the information captured by formal instruments is also present in how patients talk about their condition.

    Clinicians (and their AI counterparts) tend to err on the side of concern. The +1.14 overestimation bias is likely adaptive in practice (catching problems early) but introduces systematic error in assessment. Calibrating the doctor agent to interpret patient statements more conservatively would improve accuracy.

    General medication attitudes are invisible in standard consultations. A patient's private belief that "medicines are over-prescribed" may never surface unless the clinician specifically asks. Adding one or two targeted questions about general medication attitudes could significantly improve BMQ inference.

    Acute emotion distorts inference. Patients in crisis should be reassessed after the acute phase, as initial inferences may be contaminated by emotional flooding across all dimensions.

    The assessment protocol must be structurally enforced. The CLL-004 failure shows that complex clinical scenarios can cause the assessment task to be dropped. Report generation should be implemented as a mandatory final step, not a voluntary one.

Next Steps

    Calibration: Provide the doctor agent with feedback on its overestimation bias using the ground-truth comparisons from this study.
    Extended probing: Add explicit prompts for causal beliefs, general medication attitudes, and implicit belief indicators.
    Protocol hardening: Make report generation a non-negotiable final step, triggered regardless of clinical complexity.
    Scale up: Expand to additional disease types (diabetes, chronic pain, cardiovascular disease) and larger sample sizes.
    Human benchmarking: Compare synthetic doctor inferences against those made by real clinicians reading the same transcripts, to establish whether the observed biases are agent-specific or reflect general clinical cognition.