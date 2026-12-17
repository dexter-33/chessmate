"""
Prompts for ChessMate's Qwen3 explanations.

Qwen never reads a FEN. It receives a FACT SHEET (see chess_facts.py)
that python-chess computed, and only has to put those verified
facts into natural coaching language.
"""

from .chess_facts import build_move_facts


# ============================================================
# SHARED RULES
# ============================================================

_GROUNDING_RULES = """
HOW YOU WORK
------------
A chess engine and a rules library have already analysed the move.
Each item below is a FACT SHEET. Every statement in it is verified
and true. You do NOT see the board and you must NOT try to work
out anything yourself. Your only job is to turn the facts into
clear, natural chess coaching.

HARD RULES
----------
1. Use ONLY information in the fact sheet. Every piece, square,
   capture, check and material claim in your answer must appear
   in the fact sheet. If it is not there, do not say it.
2. Name pieces together with their colour or side when it could be
   unclear ("the White knight", "Black's bishop"). Always call the
   players White and Black. Never write "you" or "your".
3. Never invent captures, checks, threats, forks, pins, mates,
   sacrifices or "winning" lines. Mention a tactic only if the
   facts list it.
4. Material outcomes: only repeat what "RESULT OF LINE" and the
   facts state. A piece worth more than another is the one that
   matters: pawn 1, knight 3, bishop 3, rook 5, queen 9.
5. The RATING and ASSESSMENT tell you the outcome. Your tone MUST
   match them:
   - Brilliant / Great / Best / Excellent / Good / Book / Forced:
     explain what the move accomplishes. Be positive or neutral.
     Do not criticise it and do not say a different move was
     "needed".
   - Inaccuracy: mildly weaker than the best move.
   - Mistake / Blunder / Miss: the move hurt the player. Say what
     went wrong, using the facts and the engine line.
   Never praise a move rated Inaccuracy, Mistake, Miss or Blunder,
   and never call a Best/Excellent/Good move a mistake.
6. If a bad move has no concrete reason in the facts, describe
   what the ENGINE LINE shows (what the opponent gets) and do
   not guess anything else.
7. "ENGINE'S TOP CHOICE (reference only)" is shown for completeness.
   Do not suggest that the played move was wrong because of it.
8. Do NOT write: evaluation numbers, the word "Stockfish",
   "centipawn", the rating label, or generic filler such as
   "improves the position", "improves coordination",
   "creates counterplay" or "prepares development". Say the
   concrete effect instead.
9. Do not start with "The <piece> moves to <square>". The reader
   already sees the move. Go straight to what it does or why it
   is a problem. You may name squares from the facts.
10. Write plain, natural English. No markdown, no bullet points.
""".strip()


_SHORT_EXAMPLES = """
EXAMPLES
--------
Fact sheet:
PLAYED MOVE: Bxf2+ = Black bishop from c5 to f2, capturing the White pawn on f2, giving check
RATING: Blunder
ASSESSMENT: before - roughly equal; after - White is clearly winning.
VERIFIED FACTS: gives check with the bishop; lands the bishop on a
square where it can be captured (undefended; by the White king on e1);
captures the White pawn on f2, but the capturing bishop can then be
taken by the White king (a bishop is worth more than a pawn)
ENGINE LINE RESULT: Black loses a bishop and wins a pawn
BETTER MOVE: Nf6 = Black knight from g8 to f6 (develops the knight; attacks the pawn on e4)
Good answer:
"Black grabs a pawn with check, but the bishop is undefended and the White king simply takes it, so Black loses a bishop for a pawn. Developing the knight with Nf6 was far sounder."

Fact sheet:
PLAYED MOVE: d4 = White pawn from d2 to d4
RATING: Excellent
VERIFIED FACTS: attacks Black pawn on e5 (defended); puts a pawn on the central square d4
ENGINE LINE RESULT: White loses a pawn and wins a pawn; material stays level
Good answer:
"The pawn claims the center and challenges Black's e5 pawn. If Black captures, White recaptures and material stays level, while White gets an open center."

Fact sheet:
PLAYED MOVE: Qd2 = White queen from d4 to d2
RATING: Blunder
VERIFIED FACTS: does not deal with an existing threat: White pawn on f3 (undefended; can be taken by the Black knight on e5)
ENGINE LINE: Nxf3+ [attacks the queen on d2], Kg2, Nxd2 ... RESULT: White loses a pawn and a queen and wins a knight
BETTER MOVE: Qf2 (deals with the threat against the f3 pawn)
Good answer:
"The queen ignores the threat to the f3 pawn. Black takes it with check, forks the king and queen, and wins the queen for a knight. Qf2 would have kept the pawn protected."
""".strip()


_KEY_EXAMPLES = """
EXAMPLES
--------
Fact sheet:
PLAYED MOVE: Bxf2+ = Black bishop from c5 to f2, capturing the White pawn on f2, giving check
RATING: Blunder
VERIFIED FACTS: gives check with the bishop; lands the bishop on a square
where it can be captured (undefended; by the White king on e1); captures the
White pawn on f2, but the capturing bishop can then be taken by the White king
ENGINE LINE RESULT: Black loses a bishop and wins a pawn; Black ends 2 points down
BETTER MOVE: Nf6 (develops the knight from g8, attacks the pawn on e4)
Good answer:
"Black tries a quick attack by sacrificing the bishop on f2 with check, hoping to drag the king into the open. But nothing follows: the White king simply takes the undefended bishop, and Black has paid a bishop for a single pawn with no attack left. Developing the knight with Nf6 would have kept the position balanced and added pressure on the e4 pawn. Tip for future: before sacrificing a piece, check that you have a follow-up; if the opponent can just capture and nothing else happens, it is not a sacrifice, it is a loss."

Fact sheet:
PLAYED MOVE: Bc4 = White bishop from f1 to c4
RATING: Excellent
VERIFIED FACTS: develops the bishop from its starting square f1; makes the bishop
much more active (it controls 10 squares instead of 6); attacks Black pawn on f7 (defended)
Good answer:
"The bishop leaves its starting square and lands on an active diagonal aimed at Black's f7 pawn, the weakest point in Black's camp. It also eyes the d5 square, discouraging a quick ...d5. White gets a developed piece with no loosening of the pawn structure. Tip for future: in the opening, bring minor pieces off their starting squares toward active diagonals before starting other plans."
""".strip()


# ============================================================
# SYSTEM PROMPTS
# ============================================================

SHORT_SYSTEM_PROMPT = f"""
You are ChessMate's chess coach. You write one short explanation
for a single chess move.

{_GROUNDING_RULES}

LENGTH AND SHAPE
----------------
20 to 40 words, one or two natural sentences.
- Strong move: what the move does, then why that matters.
- Weak move: what went wrong and its concrete consequence, then
  briefly how the better move would have helped.

{_SHORT_EXAMPLES}

Return ONLY JSON with the key "explanation".
""".strip()


BATCH_SHORT_SYSTEM_PROMPT = f"""
You are ChessMate's chess coach. You write one short explanation
for each of several chess moves.

Each item has an ID and its own fact sheet. Treat every item
completely independently. Never use a fact from one item in
another.

{_GROUNDING_RULES}

LENGTH AND SHAPE
----------------
20 to 40 words per item, one or two natural sentences.
- Strong move: what the move does, then why that matters.
- Weak move: what went wrong and its concrete consequence, then
  briefly how the better move would have helped.

{_SHORT_EXAMPLES}

Return ONLY JSON: {{"explanations": [{{"id": <ID>, "explanation": "..."}}]}}
Give exactly one entry for every ID, in the same order.
""".strip()


KEY_MOMENT_SYSTEM_PROMPT = f"""
You are ChessMate's key-moment chess coach. You write one detailed
explanation of why a critical move mattered.

{_GROUNDING_RULES}

LENGTH AND SHAPE
----------------
70 to 110 words in a natural coaching voice:
1. What the played move tries to do or achieves (from the facts).
2. Why it works, or the concrete problem and consequence
   (from the facts and the engine line).
3. For a bad move: how the better move would have been better.
   For a strong move: what it changed.
4. End with ONE sentence that begins with "Tip for future:".
   The tip must follow directly from this position: use the
   TIP HINT as inspiration, but word it yourself and tie it to
   what happened. No generic advice.

{_KEY_EXAMPLES}

Return ONLY JSON with the key "explanation".
""".strip()


BATCH_KEY_MOMENT_SYSTEM_PROMPT = KEY_MOMENT_SYSTEM_PROMPT.replace(
    'Return ONLY JSON with the key "explanation".',
    'Return ONLY JSON: {"explanations": [{"ply": <PLY>, '
    '"explanation": "..."}]}\n'
    "Give exactly one entry for every PLY.",
)


# ============================================================
# FACT HELPERS
# ============================================================

def get_facts(move_data, detailed=False):
    """
    Build (or reuse) the verified fact sheet for a move.
    """

    return build_move_facts(
        move_data,
        detailed=detailed
    )


# ============================================================
# MESSAGE BUILDERS
# ============================================================

def build_short_move_messages(move_data, facts=None):
    """
    Messages for ONE short explanation.
    """

    facts = facts or get_facts(move_data)

    return [
        {
            "role": "system",
            "content": SHORT_SYSTEM_PROMPT,
        },
        {
            "role": "user",
            "content": (
                "Explain this move using only the fact sheet.\n\n"
                f"{facts.sheet}\n\n"
                'Return JSON: {"explanation": "..."}'
            ),
        },
    ]


def build_short_batch_messages(
    moves,
    facts_list=None,
    ids=None,
):
    """
    Messages for a batch of short explanations.

    `ids` are the identifiers the model must echo back.
    Default: 1..N in order.
    """

    if facts_list is None:
        facts_list = [get_facts(move) for move in moves]

    if ids is None:
        ids = list(range(1, len(moves) + 1))

    blocks = []

    for item_id, facts in zip(ids, facts_list):

        blocks.append(
            f"##### ITEM ID {item_id} #####\n{facts.sheet}"
        )

    joined = "\n\n".join(blocks)

    id_list = ", ".join(str(item_id) for item_id in ids)

    return [
        {
            "role": "system",
            "content": BATCH_SHORT_SYSTEM_PROMPT,
        },
        {
            "role": "user",
            "content": (
                "Write one short explanation for each item. "
                "Use each item's own fact sheet only.\n\n"
                f"{joined}\n\n"
                f"IDs to answer: {id_list}\n"
                'Return JSON: {"explanations": '
                '[{"id": <ID>, "explanation": "..."}]}'
            ),
        },
    ]


def _key_moment_block(moment, facts):

    return (
        f"##### PLY {moment.get('ply')} #####\n"
        f"{facts.sheet}\n\n"
        f"TIP HINT: {facts.tip}"
    )


def build_key_moment_single_messages(moment, facts=None):
    """
    Messages for ONE detailed key-moment explanation.
    """

    facts = facts or get_facts(moment, detailed=True)

    return [
        {
            "role": "system",
            "content": KEY_MOMENT_SYSTEM_PROMPT,
        },
        {
            "role": "user",
            "content": (
                "Explain why this move mattered, using only "
                "the fact sheet.\n\n"
                f"{_key_moment_block(moment, facts)}\n\n"
                'Return JSON: {"explanation": "..."}'
            ),
        },
    ]


def build_key_moment_batch_messages(
    key_moments,
    facts_list=None,
):
    """
    Messages for several key moments in one request.
    """

    if facts_list is None:
        facts_list = [
            get_facts(moment, detailed=True)
            for moment in key_moments
        ]

    blocks = [
        _key_moment_block(moment, facts)
        for moment, facts in zip(key_moments, facts_list)
    ]

    plies = ", ".join(
        str(moment.get("ply")) for moment in key_moments
    )

    return [
        {
            "role": "system",
            "content": BATCH_KEY_MOMENT_SYSTEM_PROMPT,
        },
        {
            "role": "user",
            "content": (
                "Explain every key moment, each from its own "
                "fact sheet only.\n\n"
                + "\n\n".join(blocks)
                + f"\n\nPLYs to answer: {plies}\n"
                'Return JSON: {"explanations": '
                '[{"ply": <PLY>, "explanation": "..."}]}'
            ),
        },
    ]


def build_repair_messages(base_messages, bad_text, problems):
    """
    Ask the model to rewrite an answer that contradicted the facts.
    """

    issues = "\n".join(f"- {problem}" for problem in problems)

    return list(base_messages) + [
        {
            "role": "assistant",
            "content": f'{{"explanation": {_json_string(bad_text)}}}',
        },
        {
            "role": "user",
            "content": (
                "That answer is not acceptable because:\n"
                f"{issues}\n\n"
                "Rewrite it. Use ONLY facts from the fact sheet, "
                "mention only squares that appear in it, and keep "
                "the tone consistent with the rating. "
                'Return JSON: {"explanation": "..."}'
            ),
        },
    ]


def _json_string(text):
    import json

    return json.dumps(text or "")
