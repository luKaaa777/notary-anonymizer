"""Measures how well names and addresses are found in the fake deeds.

    python -m tests.eval_model gemma3:4b [another-model ...] [-v]
    python -m tests.eval_model none        # the word rules alone, no model
    python -m tests.eval_model qwen3:8b --scans   # only the scanned PDFs

Only for local models: it runs through Ollama on this PC and costs nothing.
"missed" is data that would stay in the file unless the notary spots it on the
review screen. "extra" is a wrong item the notary would have to untick.
"""

import sys
import time

from app.detect.merge import cut, normal
from app.detect.people import detect_people
from app.errors import AppError
from app.handlers import docx_handler, pdf_handler
from app.providers.ollama import OllamaProvider

from .deeds import DEEDS
from .make_fixtures import FIXTURES

BOTH = {"nume": True, "adresa": True}


def is_expected(hit: dict, deed: dict) -> bool:
    """A hit that is one of the expected strings, or part of one."""
    wanted = deed["names"] if hit["type"] == "nume" else deed["addresses"]
    # A PDF line break after a hyphen comes back as "Cluj- Napoca".
    same = lambda text: normal(text).replace("- ", "-")  # noqa: E731
    return any(same(hit["text"]) in same(w) for w in wanted)


def evaluate(model: str, verbose: bool) -> None:
    provider = None if model == "none" else OllamaProvider(model)
    found = total = extra = harmed_total = 0
    seconds_total = 0.0
    print(f"\n== {model}", flush=True)
    for name, deed in DEEDS.items():
        for extension, handler, file in (
            ("docx", docx_handler, FIXTURES / f"{name}.docx"),
            ("pdf", pdf_handler, FIXTURES / f"{name}.pdf"),
            ("scan.pdf", pdf_handler, FIXTURES / f"{name}_scanat.pdf"),
        ):
            if "--scans" in sys.argv and extension != "scan.pdf":
                continue
            text, _ = handler.extract(file.read_bytes())
            started = time.monotonic()
            try:
                hits = detect_people(text, BOTH, provider)
            except AppError as error:
                print(f"{name}.{extension}: {error.key} {error.params}", flush=True)
                continue
            seconds = time.monotonic() - started
            left = normal(cut(text, hits))
            expected = deed["names"] + deed["addresses"]
            missed = [s for s in expected if normal(s) in left]
            wrong = [h for h in hits if not is_expected(h, deed)]
            harmed = [s for s in deed["keep"] if normal(s) in normal(text) and normal(s) not in left]
            found += len(expected) - len(missed)
            total += len(expected)
            extra += len(wrong)
            harmed_total += len(harmed)
            seconds_total += seconds
            print(f"{name}.{extension}: {len(expected) - len(missed)}/{len(expected)} found, "
                  f"{len(wrong)} extra, {seconds:.0f}s", flush=True)
            for label, values in (("missed", missed), ("must keep, but hidden", harmed),
                                  ("extra", [f"{h['type']}: {h['text']}" for h in wrong])):
                for value in values:
                    print(f"    {label}: {value}", flush=True)
            if verbose:
                for hit in hits:
                    print(f"    found {hit['type']}: {hit['text']}", flush=True)
    print(f"TOTAL {model}: {found}/{total} found ({100 * found / total:.0f}%), "
          f"{extra} extra, {harmed_total} must-keep hidden, {seconds_total:.0f}s", flush=True)


if __name__ == "__main__":
    verbose = "-v" in sys.argv
    for model_name in [a for a in sys.argv[1:] if not a.startswith("-")] or ["gemma3:4b"]:
        evaluate(model_name, verbose)
