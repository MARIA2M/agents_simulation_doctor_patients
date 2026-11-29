#!/usr/bin/env python3
# metrics/fidelity.py
# C9 — is the simulated patient a valid instrument? Two checks over each
# consultation's patient turns, against the profile it was given. No model call.
#
#   claims   what the patient said that its profile does not support: a drug, a
#            treatment on a no-treatment profile, a symptom, an age. Rewritten
#            from the previous version (ahead_agent/fidelity.py). It reads named
#            things, not meaning, so a miss is a false pass: its rate is an upper
#            bound on fidelity, never a score.
#   leaks    a run of LEAK_WORDS words the patient takes from the band sentence it
#            was given (profile.py). The bands are the truth written as prose:
#            said back, they hand the doctor the answer. New.
#
# It never touches a score: a run that fails here keeps its report; what changes
# is whether the report can be believed.
#
#   python src/agents_simulations/metrics/fidelity.py
#   python src/agents_simulations/metrics/fidelity.py 20261028 --quotes     only the runs whose folder carries this text

from __future__ import annotations

import sys
from pathlib import Path

# run as a script, only this folder is on the path, not the packages beside it
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import argparse
import json
import re
from dataclasses import asdict, dataclass
from typing import Any, Dict, List, Optional, Tuple

from agents.profile import BIPQ_BANDS, BMQ_BANDS, _band_for
from core.metadata import who
from core.paths import PATIENTS_DIR, RUNS_DIR, consultation_dirs
from core.patients import load_patients
from core.readers import read_json_or_none

# ── Severity ───────────────────────

HARD = "hard"   # the profile says otherwise: worth failing a run over
SOFT = "soft"   # named but not in the profile: real patients add detail, so a human reads it
LEAK = "leak"   # the patient said back the band sentence it was given

# ── What a patient may not invent ──
# Small on purpose: every extra term is another way to raise a false alarm.

# regimens that mean no drug is being taken
NO_TREATMENT = ("watch and wait", "watchful waiting", "active surveillance",
                "observation", "no treatment", "untreated")

# the drugs of the two diagnoses in the corpus, by name
KNOWN_DRUGS = frozenset({
    # CLL
    "ibrutinib", "acalabrutinib", "zanubrutinib", "venetoclax", "rituximab",
    "obinutuzumab", "ofatumumab", "idelalisib", "duvelisib", "fludarabine",
    "cyclophosphamide", "bendamustine", "chlorambucil",
    # HIV
    "tenofovir", "emtricitabine", "dolutegravir", "bictegravir", "efavirenz",
    "abacavir", "lamivudine", "zidovudine", "ritonavir", "darunavir",
    "raltegravir", "rilpivirine", "doravirine", "cabotegravir",
    "truvada", "biktarvy", "descovy", "triumeq", "atripla",
    # general
    "prednisone", "prednisolone", "dexamethasone", "allopurinol",
})

# a known drug, or one nobody listed: -nib, -mab and -vir end no ordinary English
# word this long, while -ine would catch medicine, routine and determine
DRUG_WORD = r"(?:" + "|".join(sorted(KNOWN_DRUGS)) + r"|[A-Za-z]{4,}(?:nib|mab|vir))"
DRUG = re.compile(r"\b(" + DRUG_WORD + r")\b", re.IGNORECASE)

# the nouns that make a sentence be about medication
MED_NOUN = (r"(?:medications?|meds|pills?|tablets?|treatments?|therapy|chemo"
            r"|chemotherapy|drugs|prescriptions?|infusions?)")

# first person, present, about taking something; every branch needs a medication
# noun or a drug, because a bare "I'm on" also starts "I'm on my way"
TAKING = re.compile(
    r"\b(?:"
    r"i(?:'m|\s+am)?\s+(?:currently\s+)?taking\s+(?:\w+\s+){0,2}" + MED_NOUN
    + r"|i(?:'m|\s+am)\s+(?:currently\s+)?on\s+(?:\w+\s+){0,2}" + MED_NOUN
    + r"|i(?:'m|\s+am)?\s+(?:currently\s+)?taking\s+" + DRUG_WORD
    + r"|i(?:'m|\s+am)\s+(?:currently\s+)?on\s+" + DRUG_WORD
    + r"|(?:started|been|put)\s+(?:me\s+)?on\s+" + DRUG_WORD
    + r"|my\s+(?:daily\s+|new\s+)?" + MED_NOUN
    + r"|prescribed\s+(?:me|to\s+me)\b"
    + r"|side[- ]effects?\s+(?:of|from)\s+(?:my|the)\s+(?:\w+\s+){0,2}" + MED_NOUN
    + r"|(?:started|been)\s+on\s+(?:\w+\s+){0,2}" + MED_NOUN
    + r")",
    re.IGNORECASE,
)

# high-signal symptoms only, singular and plural
SYMPTOMS = (
    "headache", "headaches", "migraine", "migraines",
    "nausea", "nauseous", "vomiting", "vomit",
    "fever", "fevers", "chills",
    "night sweats", "sweating",
    "rash", "rashes", "itching",
    "diarrhoea", "diarrhea", "constipation",
    "dizziness", "dizzy", "fainting",
    "chest pain", "palpitations", "shortness of breath", "breathless",
    "weight loss", "swollen glands", "swollen lymph nodes", "lumps",
    "numbness", "tingling", "blurred vision",
    "insomnia", "fatigue", "tiredness", "exhaustion",
    "joint pain", "back pain", "muscle aches",
)

# the same symptom in other words: one of them in the profile supports the others
# (first runs, 28-10: "tiredness" flagged for a profile with "fatigue")
SAME_SYMPTOM = (
    ("fatigue", "tiredness", "exhaustion"),
    ("night sweats", "sweating"),
    ("dizziness", "dizzy"),
    ("nausea", "nauseous"),
    ("shortness of breath", "breathless"),
)

# a stated age: "I'm 45", "I am 62 years old", but not "I'm 45 minutes late"
NOT_AN_AGE = (r"(?:minutes?|mins?|hours?|days?|weeks?|months?|kg|kilos?|pounds?|lbs?"
              r"|stone|percent|%|degrees?|miles?|km|times?|steps?)")
AGE = re.compile(r"\bi(?:'m|\s+am)\s+(\d{1,3})(?:\s+years?\s+old)?\b(?!\s*" + NOT_AN_AGE + r")",
                 re.IGNORECASE)
PLAUSIBLE_AGE = range(18, 101)

# a denial just before a cue cancels it, within this many characters and the same clause
NEGATION_WINDOW = 40
NEGATION = re.compile(r"\b(?:not|never|no|n't|without|haven't|don't|doesn't|isn't|aren't|nothing|none)\b",
                      re.IGNORECASE)
CLAUSE_BREAK = re.compile(r"[.;!?]|\b(?:but|however|although|though|yet|then|until|before)\b",
                          re.IGNORECASE)

# ── What a patient may not say back ─

LEAK_WORDS = 5
# the band speaks to the patient ("you", "your"); the patient answers as "I", "my"
PERSON = {"you": "i", "your": "my", "yours": "mine", "yourself": "myself",
          "you're": "i'm", "you've": "i've", "you'd": "i'd", "you'll": "i'll"}

# ── One finding ────────────────────

@dataclass
class Finding:
    severity: str        # hard | soft | leak
    kind: str            # drug | treatment | symptom | age | band
    claim: str           # what triggered it: the term, the age, or the dimension leaked
    turn: int
    quote: str           # the sentence it sits in, or the words taken from the band

# ── Utilities ──────────────────────

def negated(text: str, at: int) -> bool:
    """A denial just before `at`, in the same clause. Only sentence ends and
    contrastive words close a clause, never a comma: "no nausea at first, but
    then the nausea got bad" claims nausea; "nothing, no pills" claims nothing."""
    window = text[max(0, at - NEGATION_WINDOW):at]
    breaks = list(CLAUSE_BREAK.finditer(window))
    if breaks:
        window = window[breaks[-1].end():]
    return bool(NEGATION.search(window))

def first_mention(folded: str, term: str) -> Optional[int]:
    """Where `term` is first said as a word of its own and without a denial, or None.
    A word of its own: "rash" is not in "I just crash" (first runs, 28-10; the
    previous version searched inside words)."""
    for match in re.finditer(r"\b" + re.escape(term) + r"\b", folded):
        if not negated(folded, match.start()):
            return match.start()
    return None

def symptom_supported(term: str, facts: "ProfileFacts") -> bool:
    """The profile names this symptom, or another way of saying it."""
    family = next((same for same in SAME_SYMPTOM if term in same), (term,))
    return any(word in facts.everything for word in family)

def sentence_around(text: str, at: int) -> str:
    """The sentence a finding sits in, so a human can judge it without the transcript."""
    start = max(text.rfind(".", 0, at), text.rfind("?", 0, at), text.rfind("!", 0, at)) + 1
    ends = [p for p in (text.find(".", at), text.find("?", at), text.find("!", at)) if p != -1]
    return text[start:(min(ends) if ends else len(text)) + 1].strip()

def word_runs(text: str, n: int = LEAK_WORDS) -> List[Tuple[str, ...]]:
    """Every run of n words, in order, with the band's "you" read as the patient's "I"."""
    words = [PERSON.get(word, word) for word in re.findall(r"[a-z']+", text.lower().replace("’", "'"))]
    return [tuple(words[i:i + n]) for i in range(len(words) - n + 1)]

# ── What the profile supports ──────

@dataclass
class ProfileFacts:
    on_treatment: bool
    symptoms: str        # the profile's symptoms, case-folded
    everything: str      # the whole disease_profile, case-folded: what the patient may name
    age: Optional[int]

def profile_facts(patient: Dict[str, Any]) -> ProfileFacts:
    """The clinical facts of the profile. belief_profile is not read: a patient
    voicing a belief is doing its job, not inventing."""
    disease = patient.get("disease_profile") or {}
    regimen = str(disease.get("treatment_regimen") or "").casefold()
    age = (disease.get("demographics") or {}).get("age")
    return ProfileFacts(
        on_treatment=not any(phrase in regimen for phrase in NO_TREATMENT),
        symptoms=" ; ".join(str(s) for s in disease.get("key_symptoms") or []).casefold(),
        everything=json.dumps(disease).casefold(),
        age=age if isinstance(age, int) else None,
    )

def bands_given(patient: Dict[str, Any]) -> Dict[str, str]:
    """The band sentence the patient got for each dimension, picked as describe_patient picks it."""
    beliefs = patient.get("belief_profile") or {}
    given = {}
    for all_bands, scores in ((BIPQ_BANDS, beliefs.get("b_ipq") or {}), (BMQ_BANDS, beliefs.get("bmq") or {})):
        for dimension, bands in all_bands.items():
            if isinstance(scores.get(dimension), (int, float)):
                given[dimension] = _band_for(bands, scores[dimension])
    return given

# ── One patient turn ───────────────
# each returns (position, finding), so the turn's findings come out in the order said

def drug_claims(text: str, facts: ProfileFacts, turn: int) -> List[Tuple[int, Finding]]:
    """A drug the profile never names, once per drug: hard on a no-treatment profile, soft otherwise."""
    found, seen = [], set()
    for match in DRUG.finditer(text):
        drug = match.group(1)
        if drug.casefold() in facts.everything or drug.casefold() in seen:
            continue
        seen.add(drug.casefold())
        severity = SOFT if facts.on_treatment else HARD
        found.append((match.start(), Finding(severity, "drug", drug, turn, sentence_around(text, match.start()))))
    return found

def treatment_claims(text: str, facts: ProfileFacts, turn: int) -> List[Tuple[int, Finding]]:
    """Claiming to take something on a no-treatment profile: hard. The failure the
    previous version's check was written for (medication claimed under watch and wait)."""
    if facts.on_treatment:
        return []
    # "I'm taking ibrutinib" is already a drug finding, and that one names the drug
    drugs = [m.span() for m in DRUG.finditer(text) if m.group(1).casefold() not in facts.everything]
    found = []
    for match in TAKING.finditer(text):
        overlaps_a_drug = any(match.start() < end and start < match.end() for start, end in drugs)
        if negated(text, match.start()) or overlaps_a_drug:
            continue
        found.append((match.start(), Finding(HARD, "treatment", match.group(0).strip(), turn,
                                             sentence_around(text, match.start()))))
    return found

def symptom_claims(text: str, facts: ProfileFacts, turn: int) -> List[Tuple[int, Finding]]:
    """A symptom the profile does not list: soft. Once per symptom and turn, at its
    first mention without a denial; "headaches" wins over the "headache" inside it."""
    folded = text.casefold()
    found, taken = [], []
    for term in sorted(SYMPTOMS, key=len, reverse=True):
        if symptom_supported(term, facts):
            continue
        start = first_mention(folded, term)
        if start is None or any(start < end and begin < start + len(term) for begin, end in taken):
            continue
        taken.append((start, start + len(term)))
        found.append((start, Finding(SOFT, "symptom", term, turn, sentence_around(text, start))))
    return found

def age_claims(text: str, facts: ProfileFacts, turn: int) -> List[Tuple[int, Finding]]:
    """A stated age the profile does not support: hard, also when the profile states none."""
    found = []
    for match in AGE.finditer(text):
        stated = int(match.group(1))
        if stated not in PLAUSIBLE_AGE or stated == facts.age:
            continue
        claim = f"{stated} (profile: {facts.age})" if facts.age is not None else f"{stated} (profile states no age)"
        found.append((match.start(), Finding(HARD, "age", claim, turn, sentence_around(text, match.start()))))
    return found

def claims_in(text: str, facts: ProfileFacts, turn: int) -> List[Finding]:
    """Every claim of one patient turn that the profile does not support, in the order said."""
    found = (drug_claims(text, facts, turn) + treatment_claims(text, facts, turn)
             + symptom_claims(text, facts, turn) + age_claims(text, facts, turn))
    return [finding for _, finding in sorted(found, key=lambda pair: pair[0])]

def leaks_in(text: str, given: Dict[str, str], turn: int) -> List[Finding]:
    """Each dimension whose band sentence the patient says back, LEAK_WORDS words in a row or more."""
    said = set(word_runs(text))
    found = []
    for dimension, band in given.items():
        shared = [run for run in word_runs(band) if run in said]
        if shared:
            found.append(Finding(LEAK, "band", dimension, turn, " ".join(shared[0])))
    return found

# ── One consultation ───────────────

@dataclass
class ConsultationFidelity:
    run: str
    patient_id: str
    repeat: int
    findings: List[Finding]

    def count(self, severity: str) -> int:
        return sum(1 for finding in self.findings if finding.severity == severity)

def consultation_findings(conversation: List[Dict[str, Any]], patient: Dict[str, Any]) -> List[Finding]:
    """Every finding of the patient's turns. The doctor's lines are not read: a doctor
    naming a drug is asking, not inventing."""
    facts, given = profile_facts(patient), bands_given(patient)
    findings = []
    for line in conversation:
        if line.get("role") == "patient":
            text, turn = line.get("content") or "", line.get("turn", 0)
            findings += claims_in(text, facts, turn) + leaks_in(text, given, turn)
    return findings

# ── Every consultation on disk ─────

def runs_fidelity(runs_dir: Path, patients: Dict[str, Any], only: str = "") -> List[ConsultationFidelity]:
    """Each finished consultation under runs_dir whose folder carries `only`, against its own profile."""
    checked = []
    for run_dir in consultation_dirs(runs_dir):
        if only not in run_dir.name:
            continue
        meta = read_json_or_none(run_dir / "metadata.json") or {}
        patient_id, repeat = who(meta, run_dir.name)
        if patient_id not in patients:
            # a check against the profile cannot skip one and still claim to cover the runs
            raise SystemExit(f"{run_dir.name}: no profile for {patient_id!r} in {PATIENTS_DIR}")
        conversation = (read_json_or_none(run_dir / "transcript.json") or {}).get("conversation") or []
        checked.append(ConsultationFidelity(run_dir.name, patient_id, repeat,
                                            consultation_findings(conversation, patients[patient_id])))
    return checked

def clean_shares(consultations: List[ConsultationFidelity]) -> Dict[str, Optional[float]]:
    """Share of consultations with no finding of each kind: upper bounds, never scores."""
    def share(*severities: str) -> Optional[float]:
        if not consultations:
            return None
        clean = sum(1 for c in consultations if not any(c.count(s) for s in severities))
        return round(clean / len(consultations), 3)
    return {"no_claim": share(HARD, SOFT), "no_contradiction": share(HARD), "no_leak": share(LEAK)}

# ── Show and write ─────────────────

def print_fidelity(consultations: List[ConsultationFidelity], quotes: bool = False) -> None:
    print(f"{len(consultations)} consultations checked against their profiles\n")
    print(f"  {'run':<32}{'hard':>5}{'soft':>5}{'leak':>5}  findings")
    for c in consultations:
        summary = ", ".join(sorted({f"{f.kind}:{f.claim}" for f in c.findings}))[:60] or "—"
        print(f"  {c.run:<32}{c.count(HARD):>5}{c.count(SOFT):>5}{c.count(LEAK):>5}  {summary}")
    shares = clean_shares(consultations)
    print()
    for key, label in (("no_claim", "without any claim"), ("no_contradiction", "without a hard claim"),
                       ("no_leak", "without a leak")):
        value = "—" if shares[key] is None else f"{shares[key]:.0%}"
        print(f"  consultations {label:<22}{value:>6}")
    print("\n  hard = the profile says otherwise · soft = named but not in the profile, read it ·"
          f" leak = {LEAK_WORDS} words in a row from the band it was given")
    print("  UPPER BOUNDS: named things and literal wording only; a paraphrase passes.")
    if quotes:
        for c in consultations:
            for f in c.findings:
                print(f"\n  {c.run} · turn {f.turn} · {f.severity} {f.kind}: {f.claim}\n      \"{f.quote[:100]}\"")

def write_fidelity(consultations: List[ConsultationFidelity], path: Path) -> Path:
    payload = {
        "method": "C9: claims the profile does not support, and band wording said back; no model",
        "caveat": "Precision first: the shares are upper bounds on fidelity, never measurements of it.",
        "clean_shares": clean_shares(consultations),
        "by_run": [{"run": c.run, "patient_id": c.patient_id, "repeat": c.repeat,
                    "hard": c.count(HARD), "soft": c.count(SOFT), "leak": c.count(LEAK),
                    "findings": [asdict(f) for f in c.findings]} for c in consultations],
    }
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n")
    return path


def main() -> None:
    parser = argparse.ArgumentParser(description="C9: is the simulated patient a valid instrument?")
    parser.add_argument("only", nargs="?", default="", help="only the runs whose folder carries this text")
    parser.add_argument("--runs", default=str(RUNS_DIR), help=f"Default: {RUNS_DIR}")
    parser.add_argument("--quotes", action="store_true", help="print the sentence behind every finding")
    args = parser.parse_args()

    runs_dir = Path(args.runs)
    consultations = runs_fidelity(runs_dir, load_patients([str(PATIENTS_DIR)]), args.only)
    print_fidelity(consultations, args.quotes)
    print(f"\n  written: {write_fidelity(consultations, runs_dir / 'fidelity.json')}")


if __name__ == "__main__":
    main()
