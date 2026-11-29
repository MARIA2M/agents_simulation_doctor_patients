#!/usr/bin/env python3
# check_runs.py
# What the runs on disk say about the two checks of the dimensions, and about
# what the report had in front of it. Reads only what each run left; calls no model.
#
#   python launchers/check/check_runs.py                    every run
#   python launchers/check/check_runs.py 20261028           only the runs whose folder carries this text
#   python launchers/check/check_runs.py --runs runs/<BATCH>
#
# One block per run, then a summary line per run:
#   1. during the consultation   the doctor decides when to stop
#   2. when it stops             its last, private reply (the closing note)
#   3. after                     the report, and how much of its reasoning was
#                                written before: in the closing note, in the
#                                doctor's thinking, in the working notes

import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]   # launchers/check/ → the project
sys.path.insert(0, str(ROOT / "src" / "agents_simulations"))

from agents.report import gaps, read_report                              # noqa: E402
from core.config import BIPQ_DIMENSIONS, BMQ_SUBSCALES, CAUSES_DIMENSION  # noqa: E402
from core.metadata import who                                            # noqa: E402
from core.paths import RUNS_DIR, consultation_dirs                       # noqa: E402
from core.readers import read_json_or_none                               # noqa: E402

FULL_NOTE = False   # True prints each closing note whole; False, its first lines
REPORT_HEADING = "# Report"   # how REPORT.md starts: the first message of the report step

# ── Words ──────────────────────────

DIMENSION_NAMES = list(BIPQ_DIMENSIONS) + list(BMQ_SUBSCALES) + [CAUSES_DIMENSION]
SCORE_LIKE = re.compile(r"\b\d+(\.\d+)?\s*/\s*(10|5)\b|\bscore", re.IGNORECASE)


def normalised(text):
    return " ".join((text or "").lower().replace("’", "'").split())


def short(text, width=160):
    text = " ".join((text or "").split())
    return text if len(text) <= width else text[:width] + "…"


def named_in(text):
    """Dimensions the text names, whole words only: "concern" is not named by "specific concerns"."""
    text = normalised(text)
    return [name for name in DIMENSION_NAMES
            if re.search(r"\b({}|{})\b".format(name, name.replace("_", " ")), text)]


def word_runs(text, n=5):
    """Every run of n consecutive words: the unit of 'the same wording'."""
    words = re.findall(r"[a-z0-9']+", normalised(text))
    return {tuple(words[i:i + n]) for i in range(len(words) - n + 1)}


def borrowed(reasoning, source, said):
    """Share of the reasoning's own wording that is in `source`. Own wording = the
    runs of 5 words that are not in what was said aloud: quoting the patient is
    allowed, so a run that is in the conversation proves nothing."""
    own = word_runs(reasoning) - word_runs(said)
    if not own or not source:
        return None
    return len(own & word_runs(source)) / len(own)


def percent(share):
    return "  -" if share is None else "{:3.0f}%".format(100 * share)

# ── What the doctor wrote ──────────


def doctor_side(run_dir):
    """The doctor's messages split in three: its turns, the closing note, the report.
    From doctor_messages.json; runs older than it fall back on closing.json."""
    stored = read_json_or_none(run_dir / "doctor_messages.json")
    if stored is None:
        closing = (read_json_or_none(run_dir / "closing.json") or {}).get("reply")
        return None, closing, "closing.json" if closing else None
    messages = stored.get("messages") or []
    starts = [i for i, m in enumerate(messages)
              if m.get("role") == "user" and (m.get("content") or "").startswith(REPORT_HEADING)]
    end = starts[0] if starts else len(messages)
    replies = [m for m in messages[:end] if m.get("role") == "assistant"]
    closing = replies[-1] if replies and not replies[-1].get("tool_calls") else None
    turns = replies[:-1] if closing else replies
    return turns, closing, "doctor_messages.json"


def closing_kind(reply, stop_reason):
    """What the last reply was, by the first rule that holds."""
    if stop_reason == "turn_cap":
        return "turn_cap"
    if reply is None:
        return "none"
    text = (reply.get("content") or "").strip()
    if not text:
        return "empty"
    if "hand_off_to_patient" in text or text.startswith("{"):
        return "unparsed_call"
    # the last line, not the whole text: a summary can quote the patient's own questions
    if text.splitlines()[-1].strip().endswith("?"):
        return "question"
    return "text"

# ── One run ────────────────────────


def check_run(run_dir):
    meta = read_json_or_none(run_dir / "metadata.json") or {}
    transcript = read_json_or_none(run_dir / "transcript.json") or {}
    patient, repeat = who(meta, run_dir.name)
    report, stored = read_report(run_dir, patient)
    events = Counter(event.get("event") for event in transcript.get("events") or [])
    conversation = transcript.get("conversation") or []
    turns, closing, source = doctor_side(run_dir)

    print("\n══ {} ══".format(run_dir.name))
    models = (meta.get("llm") or {}).get("models") or {}
    print("  estilo {} · médico {} · paciente {}".format(
        (meta.get("style") or {}).get("name"), models.get("doctor"), models.get("patient")))
    features = meta.get("features")
    print("  features: {}".format(features if features is not None else "no registrados (run anterior)"))

    # ── 1. During the consultation ──
    print("\n  1. DURANTE — el médico decide cuándo parar (DOCTOR_v2 §6)")
    print("     paró: {} tras {} turnos".format(transcript.get("stop_reason"), transcript.get("turns")))
    for role, label in (("doctor", "último turno del médico  "), ("patient", "último turno del paciente")):
        lines = [line for line in conversation if line.get("role") == role]
        if lines:
            print("     {}: [turno {}] {}".format(label, lines[-1]["turn"], short(lines[-1]["content"])))
    if turns is None:
        print("     lo que pensó y escribió aparte: no guardado (run anterior a doctor_messages.json)")
    else:
        thought = [t for t in turns if t.get("thinking")]
        private = [t for t in turns if (t.get("content") or "").strip()]
        print("     pensó en {} de {} turnos ({} caracteres) · texto privado en {} turnos".format(
            len(thought), len(turns), sum(len(t["thinking"]) for t in thought), len(private)))

    # ── 2. When it stops ──
    print("\n  2. AL PARAR — su último mensaje, que el paciente no ve")
    note = (closing or {}).get("content") or ""
    if source is None:
        print("     no guardado (run hecho antes de doctor_messages.json, sin closing.json)")
    else:
        print("     tipo: {} · {} caracteres · leído de {}".format(
            closing_kind(closing, transcript.get("stop_reason")), len(note), source))
        named = named_in(note)
        print("     dimensiones que nombra: {} de {} {}".format(len(named), len(DIMENSION_NAMES), named or ""))
        print("     ¿pone puntuaciones?    : {}".format("sí" if SCORE_LIKE.search(note) else "no"))
        lines = note.strip().splitlines()
        shown = lines if FULL_NOTE else lines[:3]
        for line in shown:
            print("     │ {}".format(line))
        if len(lines) > len(shown):
            print("     │ … {} líneas más (FULL_NOTE = True para verla entera)".format(len(lines) - len(shown)))

    # ── 3. After: the report ──
    print("\n  3. DESPUÉS — el informe")
    print("     leído: {} · intentos: {}".format(stored.get("parsed"), stored.get("attempts")))
    for event in transcript.get("events") or []:
        if event.get("event", "").startswith("report_"):
            detail = {k: v for k, v in event.items() if k not in ("event", "level")}
            print("     aviso {}: {}".format(event["event"], detail))
    report_calls = [call for call in transcript.get("usage") or [] if call.get("role") == "report"]
    for n, call in enumerate(report_calls, start=1):
        print("     intento {}: recibió {} tokens, escribió {}, terminó '{}'".format(
            n, call.get("prompt_eval_count"), call.get("eval_count"), call.get("done_reason")))
    if report is None:
        print("     sin informe que revisar")
        return transcript, stored, None

    dimensions = {**report.bipq, **report.bmq}
    declared_na = [n for n, d in dimensions.items() if d.score is None and d.reasoning]
    holes = gaps(report)
    no_quote = [n for n, d in dimensions.items() if d.score is not None and not d.evidence]
    print("     NA declarados (null con razonamiento): {} {}".format(len(declared_na), declared_na or ""))
    print("     huecos (sin razonamiento)            : {} {}".format(len(holes), holes or ""))
    print("     puntuaciones sin ninguna cita        : {} {}".format(len(no_quote), no_quote or ""))

    # how much of each reasoning is the doctor's own earlier wording, not the patient's
    said = " ".join(line.get("content") or "" for line in conversation)
    closing_text = " ".join(filter(None, ((closing or {}).get("content"), (closing or {}).get("thinking"))))
    thinking_text = " ".join(t.get("thinking") or "" for t in turns or [])
    notes = transcript.get("working_notes") or []
    print("     redacción propia del razonamiento que ya estaba escrita en… (- = no hay de dónde copiar)")
    print("       {:<20} {:>5} {:>5}  {:>6} {:>7} {:>6}".format(
        "dimensión", "punt.", "citas", "cierre", "pensado", "notas"))
    shares = []
    for name, d in dimensions.items():
        score = "null" if d.score is None else "{:g}".format(d.score)
        own_notes = " ".join(n.get("observation") or "" for n in notes if n.get("dimension") == name)
        row = (borrowed(d.reasoning, closing_text, said),
               borrowed(d.reasoning, thinking_text, said),
               borrowed(d.reasoning, own_notes, said))
        shares.append(row)
        print("       {:<20} {:>5} {:>5}  {:>6} {:>7} {:>6}".format(
            name, score, len(d.evidence), *(percent(s) for s in row)))
    print("     cierre = nota del cierre y lo que pensó al escribirla · pensado = lo que pensó en sus turnos"
          " · notas = notas de trabajo ({} en el transcript)".format(len(notes)))

    # by event and role: an empty reply of the patient is the instrument, of the doctor the application
    other = Counter("{} ({})".format(e.get("event"), e.get("role", "-")) for e in transcript.get("events") or []
                    if not e.get("event", "").startswith("report_"))
    print("\n  otros avisos: {}".format(dict(other) or "ninguno"))
    return transcript, stored, (declared_na, holes, no_quote, shares)

# ── Every run ──────────────────────


def median_share(shares, column):
    values = sorted(row[column] for row in shares if row[column] is not None)
    return percent(values[len(values) // 2]) if values else "  -"


def check(runs_dir, only=""):
    runs = [d for d in consultation_dirs(runs_dir) if only in d.name]
    print("{} runs{} en {}".format(len(runs), " con '{}'".format(only) if only else "", runs_dir))
    rows = [(run.name, check_run(run)) for run in runs]

    print("\n{}\n  RESUMEN\n{}".format("═" * 92, "═" * 92))
    print("  {:<30} {:<9} {:>6} {:>8} {:>3} {:>6} {:>8} {:>7} {:>8} {:>6}".format(
        "run", "paró", "turnos", "intentos", "NA", "huecos", "sin cita", "cierre", "pensado", "notas"))
    for name, (transcript, stored, counts) in rows:
        if counts:
            na, holes, no_quote = (len(x) for x in counts[:3])
            typical = [median_share(counts[3], column) for column in (0, 1, 2)]
        else:
            na, holes, no_quote, typical = "-", "-", "-", ["-", "-", "-"]
        print("  {:<30} {:<9} {:>6} {:>8} {:>3} {:>6} {:>8} {:>7} {:>8} {:>6}".format(
            name, str(transcript.get("stop_reason")), str(transcript.get("turns")),
            str(stored.get("attempts")), na, holes, no_quote, *typical))
    print("  cierre / pensado / notas: mediana entre dimensiones de la redacción propia ya escrita antes")


if __name__ == "__main__":
    # python launchers/check/check_runs.py [text] [--runs DIR]: the folder of a batch, runs/ by default
    args = sys.argv[1:]
    runs_dir = RUNS_DIR
    if "--runs" in args:
        at = args.index("--runs")
        runs_dir, args = Path(args[at + 1]), args[:at] + args[at + 2:]
    check(runs_dir, args[0] if args else "")
