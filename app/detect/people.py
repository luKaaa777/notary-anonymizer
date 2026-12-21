"""Names and addresses: what the wording rules and the model find, in one list."""

from . import llm, wording


def detect_people(text: str, switches: dict[str, bool], provider) -> list[dict]:
    """Rule hits first, then the model's. `provider` None means rules only."""
    hits = wording.detect(text, switches)
    if provider is not None:
        hits += llm.detect(text, switches, provider)
    return hits
