#!/usr/bin/env python3
# main.py
# One consultation: loads the profile, writes the metadata of the run, lets
# doctor and patient talk until the doctor closes, and saves the transcript.
#
#   python main.py --patients patients/HIV-001.json
#   python main.py --patients patients/HIV-001.json patients/CLL-003.json
#   python main.py --patients patients/ --execution_mode hpc
#   python main.py --patients patients/HIV-001.json --style biopsychosocial

import argparse
import warnings

import langchain  # noqa: F401  re-enables LangChain's warnings on import; the filter has to come after it
warnings.filterwarnings("ignore", message="The default value of `allowed_objects`")

from agents.llm import load_llms
from agents.graph import build_graph
from agents.report import write_doctor_messages, write_report, write_transcript
from agents.state import State

from core import alerts
from core.config import DEFAULT_STYLE, load_config, seeded
from core.patients import load_patients
from core.paths import RUNS_DIR, finished_run, make_subdir
from core.metadata import build_metadata, print_header, write_metadata

from metrics.accuracy import evaluate, print_accuracy, write_accuracy


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="One consultation: doctor and patient until the doctor closes it"
    )
    parser.add_argument(
        "--repeats", 
        metavar="N", 
        type=int, 
        default=1,
        help="Consultations per patient. Default: 1")
    parser.add_argument(
        "--first_repeat",
        metavar="R",
        type=int,
        default=1,
        help="Number of the first repeat, so parallel tasks can split the repeats (seeds follow). Default: 1")
    parser.add_argument(
        "--patients",
        metavar="PATH",
        nargs="+",
        required=True,
        help="One or more patient JSON files, or a folder of them, e.g. patients/HIV-001.json",
    )
    parser.add_argument(
        "--execution_mode",
        metavar="MODE",
        default="local",
        help="Run profile: local (smoke) or hpc (batches). Default: local",
    )
    parser.add_argument(
        "--style",
        metavar="NAME",
        default=DEFAULT_STYLE,
        help=f"Doctor communication style, one of styles/styles.yaml. Default: {DEFAULT_STYLE}",
    )
    # the two design features, one arm each: recorded in metadata.json and in arm()
    parser.add_argument(
        "--coverage_hint",
        choices=("off", "show", "require"),
        default=None,
        help="Override features.coverage_hint of the config",
    )
    parser.add_argument(
        "--working_notes",
        choices=("off", "on", "require"),
        default=None,
        help="Override features.working_notes of the config",
    )
    parser.add_argument(
        "--resume",
        action="store_true",
        help="Skip a repeat that already has a finished run in the runs folder, so a GREASY restart does not run it twice",
    )
    return parser.parse_args()


def main() -> None:

    args = parse_args()

    # Imports 
    config   = load_config(args.execution_mode, args.style)
    features = dict(config.get("features") or {})
    if args.coverage_hint:
        features["coverage_hint"] = args.coverage_hint
    if args.working_notes:
        features["working_notes"] = {"off": False, "on": True, "require": "require"}[args.working_notes]
    config["features"] = features
    patients = load_patients(args.patients)
    client   = load_llms(config["llm"])

    # 
    app = build_graph(config)                   

    for repeat in range(args.first_repeat, args.first_repeat + args.repeats):
        # the seed changes per repeat; metadata records the one used
        run_config = seeded(config, repeat)

        for name, patient in patients.items():

            done = finished_run(RUNS_DIR, f"{name}_r{repeat}") if args.resume else None
            if done:
                print(f"[resume] {done.name} already finished: skipped")
                continue

            # Run dir
            outdir = make_subdir(RUNS_DIR, f"{name}_r{repeat}")

            # Metadata
            meta = build_metadata(
                run_config,
                args.execution_mode,
                name,
                patient,
                repeat,
                outdir
            )
            print_header(meta)

            final = State(**app.invoke(State(run_config, patient)))
            write_transcript(final, outdir)
            write_doctor_messages(final, outdir)
            write_report(final, outdir)
            write_metadata(meta, outdir)

            accuracy = evaluate(final.patient, final.report)
            write_accuracy(accuracy, outdir)
            print_accuracy(accuracy)
            alerts.print_summary(final.events)


if __name__ == "__main__":
    main()



     