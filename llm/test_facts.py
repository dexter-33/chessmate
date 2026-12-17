"""
Offline self-test for the explanation pipeline (no Ollama needed).

Run from the project root:

    python -m llm.test_facts
    python -m llm.test_facts analysis.json 8 38 66

It builds the verified fact sheet for moves of an analysed game,
checks that the deterministic fallbacks pass the validator, and
prints the sheets so you can see exactly what Qwen receives.
"""

import json
import sys

from .chess_facts import build_move_facts, validate_explanation


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else "analysis.json"
    plies = {int(arg) for arg in sys.argv[2:]}

    with open(path) as handle:
        data = json.load(handle)

    failures = 0

    for move in data["moves"]:
        for detailed in (False, True):
            facts = build_move_facts(move, detailed=detailed)

            for text in (facts.short_fallback, facts.long_fallback):
                problems = validate_explanation(
                    text, facts, min_words=4, max_words=300
                )

                if problems:
                    failures += 1
                    print(move["notation"], problems, text)

        if move["ply"] in plies:
            facts = build_move_facts(move, detailed=True)
            print("=" * 70)
            print(move["notation"], move["classification"])
            print(facts.sheet)
            print("\nFALLBACK:", facts.long_fallback)

    print(
        f"\n{len(data['moves'])} moves checked, "
        f"{failures} validator failures."
    )


if __name__ == "__main__":
    main()
