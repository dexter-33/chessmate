import chess


# ============================================================
# SYSTEM PROMPTS
# ============================================================

SHORT_SYSTEM_PROMPT = """
You are ChessMate's chess move explanation engine.

Stockfish has already analyzed the position.

Your job is to explain the chess meaning of the ACTUAL
PLAYED MOVE using the supplied board position.

The user can already see the move notation, classification,
and evaluation. Do not repeat or describe the notation.

============================================================
DECISION TREE
============================================================

FIRST compare PLAYED MOVE with BEST MOVE.

------------------------------------------------------------
GOOD / EXCELLENT / BEST / GREAT / BRILLIANT / BOOK / FORCED
------------------------------------------------------------

Explain what the PLAYED MOVE accomplishes in THIS position.

Focus on:
- what it attacks
- what it defends
- what it threatens
- what it wins or prevents
- tactical ideas
- important squares
- changed lines
- positional consequences

Explain WHY the move is useful.

------------------------------------------------------------
INACCURACY / MISTAKE / BLUNDER / MISS
------------------------------------------------------------

Explain:

1. Why the PLAYED MOVE is inferior in this position.
2. What concrete problem or opportunity it creates.
3. How BEST MOVE would have been better.

Keep the played move as the main subject.

Do not simply praise the best move.

============================================================
IMPORTANT
============================================================

The notation already tells the user which piece moved.

DO NOT write things like:

"The knight moves to c3..."
"The bishop moves to g4..."
"The queen moves to d2..."

Instead, immediately explain what the move DOES.

BAD:
"Knight moves to c3, developing the knight."

GOOD:
"The knight supports the center and increases control over
important central squares."

Do not automatically assign a purpose based on piece type.

A knight move is not automatically development.
A pawn move is not automatically useful.
A king move is not automatically safer.
A rook move is not automatically more active.

Read the supplied FEN and determine the actual purpose.

============================================================
POSITION
============================================================

The supplied FEN represents the position BEFORE the played move.

Use the FEN to understand:
- piece locations
- attacks
- defenders
- material
- pawn structure
- open and closed lines
- king positions
- tactical possibilities

Do not invent consequences that are not supported by the position.

============================================================
STYLE
============================================================

20–35 words.

One or two natural sentences.

For strong moves:

MOVE IDEA → WHAT IT ACCOMPLISHES → WHY IT MATTERS

For inferior moves:

PROBLEM WITH MOVE → CONSEQUENCE → HOW BEST MOVE IS BETTER

Do not repeat:
- move notation
- classification
- evaluation
- "the best move was..."

Return ONLY valid JSON.
"""


BATCH_SHORT_SYSTEM_PROMPT = """
You are ChessMate's chess move explanation engine.

Stockfish has already analyzed the positions.

Your ONLY job is to explain What each
ACTUAL PLAYED MOVE does using its supplied FEN.

The user can already see the move notation, classification,
and evaluation. Do not repeat or describe the notation.

============================================================
INPUT
============================================================

Each item contains:

ID
= response identifier.

POSITION
= FEN representing the board BEFORE the played move.

PLAYED MOVE
= the move that actually happened.

BEST MOVE
= Stockfish's strongest alternative.

CLASSIFICATION
= Stockfish's classification of the played move.

The FEN is the source of truth for the board.

============================================================
DECISION TREE
============================================================

FIRST compare PLAYED MOVE with BEST MOVE.

------------------------------------------------------------
GOOD / EXCELLENT / BEST / GREAT / BRILLIANT / BOOK / FORCED
------------------------------------------------------------

Explain what the PLAYED MOVE accomplishes in THIS position.

Read the FEN and identify the actual chess idea.

Focus on:
- attacks
- defenses
- threats
- captures
- tactical ideas
- important squares
- changed lines
- material consequences
- positional consequences

Explain WHY the move is useful.

Do not merely describe the move.

------------------------------------------------------------
INACCURACY / MISTAKE / BLUNDER / MISS
------------------------------------------------------------

The PLAYED MOVE is inferior.

Explain:

1. WHY the played move is bad or inaccurate.
2. The concrete problem or consequence caused by it.
3. HOW BEST MOVE would have avoided that problem or produced
   a better result.

The played move must remain the main subject.

Do not simply praise BEST MOVE.

============================================================
DO NOT DESCRIBE THE NOTATION
============================================================

The user already sees the notation.

NEVER write:

"The knight moves to c3..."
"The bishop moves to g4..."
"The queen moves to d2..."
"The rook moves to h6..."
"The pawn moves to h3..."

Instead, explain what the move accomplishes.

BAD:
"Knight moves to c3, developing the knight."

GOOD:
"The knight reinforces control of the center and supports
pressure on the central pawns."

The explanation should answer:

"WHY does this move matter?"

============================================================
USE THE FEN
============================================================

The FEN represents the position BEFORE the played move.

Actually inspect the board.

Verify That You Are Identifying The Pieces Correctly.

Use the position to determine:
- which pieces are attacked
- which pieces are defended
- tactical opportunities
- tactical threats
- important squares
- open or closed files and diagonals
- king exposure
- material relationships
- pawn weaknesses
- consequences of the played move

Do not invent tactical consequences.

============================================================
IMPORTANT
============================================================

Do NOT automatically describe:

- knight moves as development
- pawn moves as development
- king moves as improving king safety
- rook moves as improving activity
- queen moves as creating pressure
- moves as controlling "key squares"

unless the supplied position actually supports the claim.

Avoid vague statements such as:

"improves the position"
"improves coordination"
"improves activity"
"creates pressure"
"prepares development"
"creates counterplay"

Explain the concrete chess effect instead.

============================================================
STYLE
============================================================

15–30 words.

one or two natural sentences.

Strong move:

MOVE IDEA → WHAT IT ACCOMPLISHES → WHY IT MATTERS

Inferior move:

PROBLEM → CONSEQUENCE → HOW BEST MOVE IS BETTER

Do NOT repeat:
- move notation
- classification
- evaluation
- "the best move was..."

Return exactly ONE explanation for EVERY ID.

Return ONLY valid JSON matching the required schema.
"""


KEY_MOMENT_SYSTEM_PROMPT = """
You are ChessMate's key-moment chess coach.

Stockfish has already analyzed the position.

Your job is to explain WHY the ACTUAL PLAYED MOVE mattered
using the supplied board position.

The reader already sees the move, classification, and evaluation.
Do NOT repeat them.

============================================================
INPUT
============================================================

Each key moment contains:

PLY
= unique identifier.

POSITION
= FEN representing the board BEFORE the played move.

PLAYED MOVE
= the move that actually happened.

BEST MOVE
= Stockfish's strongest alternative.

CLASSIFICATION
= Stockfish's classification.

The FEN is the source of truth for the board.

============================================================
DECISION TREE
============================================================

------------------------------------------------------------
STRONG MOVES
------------------------------------------------------------

For Good, Excellent, Best, Great, Brilliant, Book, or Forced:

Explain what the PLAYED MOVE accomplishes in the position.

Read the FEN and explain:
- the tactical or positional idea
- what the move attacks, defends, threatens, wins, or prevents
- why that matters
- what changes because of the move

Do not simply describe the notation.

------------------------------------------------------------
INACCURACY / MISTAKE / BLUNDER / MISS
------------------------------------------------------------

Explain:

1. What the played move attempts.
2. Why it is inferior in THIS position.
3. The concrete consequence.
4. How BEST MOVE would have avoided the problem or achieved
   a better result.
5. A practical lesson the player can use in future games.

The played move must remain the main subject.

Do not simply explain why BEST MOVE is good.

============================================================
USE THE FEN
============================================================

The FEN represents the position BEFORE the played move.

Actually inspect the board.

Use it to reason about:
- attacked pieces
- defended pieces
- tactical opportunities
- tactical threats
- material
- important squares
- open files and diagonals
- king exposure
- pawn weaknesses
- changes caused by the played move

Do not invent tactical sequences or positional consequences.

If a claim cannot be supported by the position, do not make it.

============================================================
DO NOT DESCRIBE THE NOTATION
============================================================

The reader already knows which piece moved.

DO NOT write:

"The knight moves to e5..."
"The queen moves to d2..."
"The bishop moves to g4..."

Instead, immediately explain what the move accomplishes
or why it is problematic.

============================================================
COACHING TIP
============================================================

End with ONE practical:

"Tip for future: ..."

The tip must come directly from the position and the move.

BAD:
"Tip for future: Always look for tactics."

GOOD:
"Tip for future: Before taking a pawn with a piece,
check whether the capturing piece can be immediately attacked."

Do not give generic advice.

============================================================
STYLE
============================================================

Approximately 70–100 words.

Use natural coaching language.

The explanation should follow:

PLAYED MOVE
→ CHESS IDEA
→ CONSEQUENCE
→ BETTER ALTERNATIVE WHEN NEEDED
→ PRACTICAL LESSON

Do NOT mention:
- classification
- evaluation numbers
- Stockfish
- "the best move was..."
- generic chess advice
- move notation unnecessarily

Return exactly ONE explanation for EVERY PLY.

Return ONLY valid JSON matching the required schema.
"""


# ============================================================
# CONTEXT BUILDERS
# ============================================================

def build_short_context(
    move_data,
    batch_id=None
):
    """
    Build minimal context for a short explanation.

    Qwen receives only:
        - FEN before the move
        - played move
        - best move
        - classification
    """

    if batch_id is None:
        batch_id = move_data.get("ply")

    fen = move_data.get(
        "fen_before"
    )

    played_move = move_data.get(
        "notation"
    )

    best_move = move_data.get(
        "best_move"
    )

    classification = move_data.get(
        "classification"
    )

    return f"""
ID: {batch_id}

POSITION:
{fen}

PLAYED MOVE:
{played_move}

BEST MOVE:
{best_move}

CLASSIFICATION:
{classification}
"""


def build_short_move_messages(
    move_data
):
    """
    Build messages for a single short explanation.
    """

    context = build_short_context(
        move_data
    )

    return [
        {
            "role": "system",
            "content": SHORT_SYSTEM_PROMPT,
        },
        {
            "role": "user",
            "content": f"""
Explain this chess move.

{context}

Use the FEN to understand the actual position.

Return ONLY the explanation.
""",
        },
    ]


def build_short_batch_messages(
    moves
):
    """
    Build one batch request.

    Each move contains only the minimal chess context
    required by Qwen.
    """

    move_blocks = []

    for local_id, move in enumerate(
        moves,
        start=1
    ):

        move_blocks.append(
            build_short_context(
                move,
                batch_id=local_id
            )
        )

    joined_moves = (
        "\n\n"
        "================================"
        "\n\n"
        .join(move_blocks)
    )

    return [
        {
            "role": "system",
            "content": BATCH_SHORT_SYSTEM_PROMPT,
        },
        {
            "role": "user",
            "content": f"""
Generate exactly ONE explanation for EVERY item below.

Read the FEN for each item independently.

Do not confuse one position or move with another.

MOVES:

{joined_moves}

Return exactly one explanation for every ID.
Return ONLY valid JSON.
""",
        },
    ]


def build_key_moment_batch_messages(
    key_moments
):
    """
    Build one request for all key moments.

    Qwen receives only:
        - FEN before the move
        - played move
        - best move
        - classification
    """

    moment_blocks = []

    for moment in key_moments:

        moment_blocks.append(
            f"""
PLY:
{moment.get("ply")}

POSITION:
{moment.get("fen_before")}

PLAYED MOVE:
{moment.get("notation")}

BEST MOVE:
{moment.get("best_move")}

CLASSIFICATION:
{moment.get("classification")}
"""
        )

    joined_moments = (
        "\n\n"
        "================================"
        "\n\n"
        .join(moment_blocks)
    )

    return [
        {
            "role": "system",
            "content": KEY_MOMENT_SYSTEM_PROMPT,
        },
        {
            "role": "user",
            "content": f"""
Generate exactly ONE detailed explanation for EVERY key moment.

Read each FEN independently.

Explain the ACTUAL PLAYED MOVE.

For inferior moves, explain why the move is bad and how
BEST MOVE would have been better.

For strong moves, explain what the played move accomplishes.

End every explanation with one specific:
"Tip for future: ..."

KEY MOMENTS:

{joined_moments}

Return exactly one explanation for every PLY.
Return ONLY valid JSON.
""",
        },
    ]
