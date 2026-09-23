from .evaluation import (
    expected_score,
)


# ============================================================
# CLASSIFICATION THRESHOLDS
# ============================================================

EXCELLENT_MAX = 2.0
GOOD_MAX = 5.0
INACCURACY_MAX = 10.0
MISTAKE_MAX = 20.0

TECHNICAL_CPL_BACKSTOP = 100
BLUNDER_CPL_BACKSTOP = 400

SECOND_BEST_TOLERANCE_CP = 10

GREAT_MIN_CPL = 250
GREAT_MIN_EXPECTED_LOSS = 5.0
GREAT_SECOND_BEST_GAP = 180


# ============================================================
# BASIC HELPERS
# ============================================================

def expected_loss(move_data):
    """
    Expected-point loss caused by the move.
    """

    value = move_data.get("expected_points_loss", 0.0)

    if value is None:
        return 0.0

    return max(0.0, float(value))


def raw_loss(move_data):
    """
    Raw centipawn loss.

    Mate positions have no normal centipawn value,
    so None is treated as zero here.
    """

    value = move_data.get("cpl_loss")

    if value is None:
        return 0

    return max(0, value)


def is_forced(move_data):
    """
    True when the position had exactly one legal move.
    """

    if move_data.get("forced"):
        return True

    return move_data.get("legal_move_count") == 1


def score_value(score):
    """
    Safely extract centipawn value from a python-chess score.

    Returns None for mate scores.
    """

    if score is None:
        return None

    if score.is_mate():
        return None

    return score.score()


def mate_value(score):
    """
    Safely extract mate value.

    Positive:
        player has a forced mate.

    Negative:
        player is getting mated.
    """

    if score is None:
        return None

    if not score.is_mate():
        return None

    return score.mate()


# ============================================================
# BEST-MOVE DETECTION
# ============================================================

def is_best_move(move_data):
    """
    Determine whether the played move is effectively best.

    Rules:

    1. Played move is the engine's top move.

    2. Played move is second-best but within the configured
       centipawn tolerance.

    3. For mating lines, equal mate distance counts as a tie.
    """

    played = move_data.get("played_move")
    best = move_data.get("best_move")

    if played == best:
        return True

    candidates = move_data.get("candidate_moves") or []

    if len(candidates) < 2:
        return False

    first = candidates[0]
    second = candidates[1]

    if second.get("move") != played:
        return False

    first_score = first.get("evaluation")
    second_score = second.get("evaluation")

    first_cp = None
    second_cp = None

    if isinstance(first_score, dict):
        first_cp = first_score.get("value")

    if isinstance(second_score, dict):
        second_cp = second_score.get("value")

    if first_cp is not None and second_cp is not None:
        return abs(first_cp - second_cp) <= SECOND_BEST_TOLERANCE_CP

    first_mate = None
    second_mate = None

    if isinstance(first_score, dict):
        if first_score.get("type") == "mate":
            first_mate = first_score.get("value")

    if isinstance(second_score, dict):
        if second_score.get("type") == "mate":
            second_mate = second_score.get("value")

    if first_mate is not None and second_mate is not None:
        return abs(first_mate) == abs(second_mate)

    return False


# ============================================================
# VERIFICATION HELPERS
# ============================================================

def has_verification(move_data):
    """
    Determine whether deep verification was performed.

    The current verifier stores verification as a LIST.

    This function intentionally supports both:

        verification = [...]
        verification = {...}

    so the classifier is not tightly coupled to one
    representation.
    """

    verification = move_data.get("verification")

    if verification is None:
        return False

    if isinstance(verification, list):
        return len(verification) > 0

    if isinstance(verification, dict):
        return bool(verification)

    return False


def verification_is_best(move_data):
    """
    Determine whether deep verification confirms that the
    played move is the best move.

    Supports the existing list-based verifier format as well
    as dictionary-based formats.
    """

    verification = move_data.get("verification")

    if not verification:
        return False

    played = move_data.get("played_move")
    played_uci = move_data.get("played_move_uci")

    # --------------------------------------------------------
    # Dictionary representation
    # --------------------------------------------------------

    if isinstance(verification, dict):

        if verification.get("verified_best") is True:
            return True

        if verification.get("best") is True:
            return True

        verified_move = verification.get("move")
        verified_uci = verification.get("uci")

        if verified_move == played:
            return True

        if verified_uci == played_uci:
            return True

        if verification.get("rank") == 1:
            if verified_move == played:
                return True

            if verified_uci == played_uci:
                return True

        return False

    # --------------------------------------------------------
    # List representation
    # --------------------------------------------------------

    if isinstance(verification, list):

        if not verification:
            return False

        # Search for an explicitly verified best result.
        for item in verification:

            if not isinstance(item, dict):
                continue

            if item.get("verified_best") is True:
                return True

            if item.get("best") is True:
                return True

        # Otherwise inspect the top-ranked verification line.
        ranked = [
            item
            for item in verification
            if isinstance(item, dict)
            and item.get("rank") is not None
        ]

        if ranked:

            ranked.sort(
                key=lambda item: item.get("rank", 999)
            )

            top = ranked[0]

            if top.get("rank") == 1:

                if top.get("move") == played:
                    return True

                if top.get("uci") == played_uci:
                    return True

        # Some verifier formats may simply contain the verified
        # move as the first item.
        first = verification[0]

        if isinstance(first, dict):

            if first.get("move") == played:
                return True

            if first.get("uci") == played_uci:
                return True

        return False

    return False


# ============================================================
# NORMAL GRADING
# ============================================================

def base_grade(move_data):
    """
    Grade a move using expected-point loss as the primary
    metric and CPL as a secondary backstop.
    """

    loss = expected_loss(move_data)
    cpl = raw_loss(move_data)

    # --------------------------------------------------------
    # Expected-point classification
    # --------------------------------------------------------

    if loss >= MISTAKE_MAX:
        return "Blunder"

    if loss >= INACCURACY_MAX:
        return "Mistake"

    if loss >= GOOD_MAX:
        return "Inaccuracy"

    if loss > EXCELLENT_MAX:
        return "Good"

    # --------------------------------------------------------
    # CPL backstop
    #
    # Only apply it where expected score hasn't already
    # indicated a serious loss.
    # --------------------------------------------------------

    if loss > 2 and cpl >= TECHNICAL_CPL_BACKSTOP:
        return "Good"

    if loss >= 10 and cpl >= BLUNDER_CPL_BACKSTOP:
        return "Blunder"

    return "Excellent"


# ============================================================
# MATE HANDLING
# ============================================================

def mate_safeguard(move_data):
    """
    Handle situations where ordinary expected-score metrics
    cannot describe the position correctly.

    Returns:
        "Miss"
        "Blunder"
        None
    """

    before = move_data.get("score_before")
    after = move_data.get("score_after")

    if before is None or after is None:
        return None

    before_mate = mate_value(before)
    after_mate = mate_value(after)

    # ========================================================
    # Player had a forced mate
    # ========================================================

    if before_mate is not None and before_mate > 0:

        # Still has a forced mate.
        if after_mate is not None and after_mate > 0:

            before_distance = abs(before_mate)
            after_distance = abs(after_mate)

            # Mate became slower.
            if after_distance > before_distance:
                return "Miss"

            return None

        # Forced mate disappeared.

        after_expected = expected_score(after)

        # Still overwhelmingly winning.
        #
        # This is a missed opportunity rather than an ordinary
        # blunder.
        if after_expected >= 0.90:
            return "Miss"

        # Actually threw away the winning position.
        return "Blunder"

    # ========================================================
    # Player is already getting mated
    # ========================================================

    if before_mate is not None and before_mate < 0:

        # Still getting mated.
        #
        # Don't repeatedly punish the losing player simply
        # because Stockfish changes mate distance.
        if after_mate is not None and after_mate < 0:
            return None

        # Mate disappeared: potentially an escape.
        return None

    # ========================================================
    # Normal position -> losing mate
    # ========================================================

    if after_mate is not None and after_mate < 0:
        return "Blunder"

    return None


# ============================================================
# SACRIFICE DETECTION
# ============================================================

def sacrifice_candidate(move_data):
    """
    Determine whether a move deserves sacrifice analysis.
    """

    if move_data.get("possible_sacrifice"):
        return True

    material_loss = move_data.get("material_loss", 0)

    if material_loss is None:
        material_loss = 0

    return material_loss >= 2


# ============================================================
# BRILLIANT
# ============================================================

def detect_brilliant(move_data):
    """
    Conservative Brilliant detection.

    Requirements:

        - sacrifice candidate
        - played move is best
        - deep verification exists
        - verification confirms best
        - position wasn't already overwhelmingly won/lost
    """

    if not sacrifice_candidate(move_data):
        return False

    if not is_best_move(move_data):
        return False

    if not has_verification(move_data):
        return False

    if not verification_is_best(move_data):
        return False

    before = move_data.get("score_before")

    if before is None:
        return False

    before_expected = expected_score(before)

    # Don't call routine winning conversions Brilliant.
    if before_expected >= 0.90:
        return False

    # Don't call desperate losing moves Brilliant either.
    if before_expected <= 0.10:
        return False

    return True


# ============================================================
# GREAT
# ============================================================

def detect_great(move_data):
    """
    Conservative Great detection.

    A Great move should represent significant precision,
    not simply being the engine's first choice.
    """

    if not has_verification(move_data):
        return False

    if detect_brilliant(move_data):
        return False

    if not verification_is_best(move_data):
        return False

    loss = expected_loss(move_data)
    cpl = raw_loss(move_data)

    # A move that loses a massive amount should not be Great.
    if loss >= MISTAKE_MAX:
        return False

    # Need meaningful objective significance.
    if (
        loss < GREAT_MIN_EXPECTED_LOSS
        and cpl < GREAT_MIN_CPL
    ):
        return False

    candidates = move_data.get("candidate_moves") or []

    if len(candidates) < 2:
        return False

    first = candidates[0]
    second = candidates[1]

    first_eval = first.get("evaluation")
    second_eval = second.get("evaluation")

    first_cp = None
    second_cp = None

    if isinstance(first_eval, dict):
        first_cp = first_eval.get("value")

    if isinstance(second_eval, dict):
        second_cp = second_eval.get("value")

    # Normal CP comparison.
    if first_cp is not None and second_cp is not None:

        gap = abs(first_cp - second_cp)

        if gap >= GREAT_SECOND_BEST_GAP:
            return True

    # Mating lines need separate handling.
    first_mate = None
    second_mate = None

    if isinstance(first_eval, dict):
        if first_eval.get("type") == "mate":
            first_mate = first_eval.get("value")

    if isinstance(second_eval, dict):
        if second_eval.get("type") == "mate":
            second_mate = second_eval.get("value")

    if first_mate is not None and second_mate is not None:

        # Different mating distances indicate the engine
        # strongly prefers one continuation.
        if abs(first_mate) != abs(second_mate):
            return True

    return False


# ============================================================
# FINAL CLASSIFICATION
# ============================================================

def classify_move(move_data):
    """
    Classify a single move.

    Priority:

        Forced
        Brilliant
        Mate safeguard
        Best
        Great
        Normal grade
    """

    # --------------------------------------------------------
    # Forced
    # --------------------------------------------------------

    if is_forced(move_data):
        return "Forced"

    # --------------------------------------------------------
    # Brilliant
    # --------------------------------------------------------

    if detect_brilliant(move_data):
        return "Brilliant"

    # --------------------------------------------------------
    # Mate-specific classification
    # --------------------------------------------------------

    mate_grade = mate_safeguard(move_data)

    if mate_grade is not None:
        return mate_grade

    # --------------------------------------------------------
    # Best
    # --------------------------------------------------------

    if is_best_move(move_data):
        return "Best"

    # --------------------------------------------------------
    # Great
    # --------------------------------------------------------

    if detect_great(move_data):
        return "Great"

    # --------------------------------------------------------
    # Normal classification
    # --------------------------------------------------------

    return base_grade(move_data)


# ============================================================
# GAME CLASSIFICATION
# ============================================================

def classify_game(move_data_list):
    """
    Classify every move in the game.
    """

    classified = []

    for move_data in move_data_list:

        move_data["classification"] = classify_move(
            move_data
        )

        classified.append(move_data)

    return classified
