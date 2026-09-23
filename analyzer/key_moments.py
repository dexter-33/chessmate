import math


DEFAULT_MAX_MOMENTS = 10
DEFAULT_THRESHOLD = 25.0
DEFAULT_MIN_PLY_DISTANCE = 3


CLASSIFICATION_PRIORITY = {
    "Brilliant": 95.0,
    "Great": 86.0,
    "Blunder": 88.0,
    "Miss": 82.0,
    "Mistake": 68.0,
    "Inaccuracy": 35.0,
    "Excellent": 8.0,
    "Good": 5.0,
    "Best": 3.0,
    "Book": 1.0,
    "Forced": 0.0,
}


IMPORTANT_CLASSIFICATIONS = {
    "Brilliant",
    "Great",
    "Blunder",
    "Miss",
}


def _safe_float(value, default=0.0):
    try:
        if value is None:
            return default

        value = float(value)

        if not math.isfinite(value):
            return default

        return value

    except (TypeError, ValueError):
        return default


def _clamp(value, minimum=0.0, maximum=100.0):
    return max(
        minimum,
        min(maximum, _safe_float(value))
    )


def _classification(move):
    return str(
        move.get("classification", "")
    )


def _player(move):
    return str(
        move.get("player", "")
    )


def _get_cp(evaluation):
    if not isinstance(evaluation, dict):
        return None

    if evaluation.get("type") != "cp":
        return None

    value = evaluation.get("value")

    if value is None:
        return None

    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _player_relative_cp_loss(move):
    """
    Convert the White-perspective evaluation loss into
    the perspective of the player who actually moved.

    White:
        positive loss = position became worse for White

    Black:
        negative White eval change = position became worse
        for Black
    """

    before = _get_cp(
        move.get("evaluation_before")
    )

    after = _get_cp(
        move.get("evaluation_after")
    )

    if before is None or after is None:
        return 0.0

    change = after - before

    if _player(move) == "White":
        return max(0.0, -change)

    if _player(move) == "Black":
        return max(0.0, change)

    return max(0.0, abs(change))


def _player_relative_expected_points_loss(move):
    """
    Calculate expected-points loss from the player's perspective.

    The stored expected points are assumed to be from White's
    perspective.

    White:
        before - after

    Black:
        after - before
    """

    before = move.get("expected_points_before")
    after = move.get("expected_points_after")

    if before is None or after is None:
        return 0.0

    before = _safe_float(before)
    after = _safe_float(after)

    if _player(move) == "White":
        return max(0.0, before - after)

    if _player(move) == "Black":
        return max(0.0, after - before)

    return max(
        0.0,
        abs(before - after)
    )


def _evaluation_swing(move):
    """
    Absolute evaluation movement in centipawns.

    This is intentionally independent of player perspective.
    """

    before = _get_cp(
        move.get("evaluation_before")
    )

    after = _get_cp(
        move.get("evaluation_after")
    )

    if before is None or after is None:
        return 0.0

    return abs(after - before)


def _is_mate(evaluation):
    if not isinstance(evaluation, dict):
        return False

    return evaluation.get("type") == "mate"


def _mate_value(evaluation):
    if not _is_mate(evaluation):
        return None

    value = evaluation.get("value")

    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _mate_signal(move):
    """
    Detect meaningful changes involving forced mate.

    This is deliberately strong because mate situations are
    more important than ordinary centipawn movement.
    """

    before = move.get("evaluation_before")
    after = move.get("evaluation_after")

    before_mate = _is_mate(before)
    after_mate = _is_mate(after)

    if before_mate and after_mate:
        before_distance = _mate_value(before)
        after_distance = _mate_value(after)

        if (
            before_distance is not None
            and after_distance is not None
            and before_distance != after_distance
        ):
            return 35.0

        return 0.0

    if before_mate != after_mate:
        return 60.0

    return 0.0


def _tactical_signal(move):
    signal = 0.0

    if move.get("is_check"):
        signal += 8.0

    if move.get("is_capture"):
        signal += 8.0

    if move.get("is_promotion"):
        signal += 35.0

    if move.get("is_castling"):
        signal += 3.0

    return _clamp(
        signal,
        0.0,
        40.0
    )


def _verification_signal(move):
    verification = move.get("verification")

    if not verification:
        return 0.0

    if isinstance(verification, dict):
        items = [verification]
    elif isinstance(verification, list):
        items = verification
    else:
        return 0.0

    signal = 0.0

    for item in items:

        if not isinstance(item, dict):
            continue

        # Deep verification / tactical confirmation
        if item.get("verified"):
            signal += 10.0

        if item.get("is_sacrifice"):
            signal += 20.0

        if item.get("is_brilliant"):
            signal += 30.0

        if item.get("is_forced"):
            signal += 8.0

    return _clamp(
        signal,
        0.0,
        40.0
    )


def _expected_points_score(move):
    """
    Expected-points loss is the main normalized signal.

    0 points lost  -> 0
    20+ points lost -> 50
    """

    loss = _player_relative_expected_points_loss(
        move
    )

    return _clamp(
        loss * 2.5,
        0.0,
        50.0
    )


def _cpl_score(move):
    """
    CPL acts as a backstop rather than the primary metric.

    This prevents enormous raw CPL values in already-winning
    or already-losing positions from completely dominating.
    """

    loss = _player_relative_cp_loss(
        move
    )

    if loss <= 0:
        return 0.0

    # 100 CPL -> ~15
    # 300 CPL -> ~30
    # 600 CPL -> ~45
    score = 50.0 * (
        1.0 - math.exp(-loss / 600.0)
    )

    return _clamp(
        score,
        0.0,
        50.0
    )


def _swing_score(move):
    """
    Large evaluation swings are useful for identifying turning
    points even when normalized expected-points data saturates.
    """

    swing = _evaluation_swing(
        move
    )

    if swing <= 0:
        return 0.0

    # 100 cp  -> ~8
    # 300 cp  -> ~20
    # 600 cp  -> ~32
    # 1000 cp -> ~43
    score = 50.0 * (
        1.0 - math.exp(-swing / 1000.0)
    )

    return _clamp(
        score,
        0.0,
        50.0
    )


def _trajectory_signal(move, all_moves=None):
    """
    Look for moves that significantly change the evaluation
    relative to the surrounding game trajectory.

    This is intentionally a secondary contextual signal.
    """

    if not all_moves:
        return 0.0

    ply = move.get("ply")

    if ply is None:
        return 0.0

    try:
        ply = int(ply)
    except (TypeError, ValueError):
        return 0.0

    previous = None
    following = None

    for candidate in all_moves:

        candidate_ply = candidate.get("ply")

        try:
            candidate_ply = int(candidate_ply)
        except (TypeError, ValueError):
            continue

        if candidate_ply == ply - 1:
            previous = candidate

        elif candidate_ply == ply + 1:
            following = candidate

    signal = 0.0

    if previous:
        previous_swing = _evaluation_swing(
            previous
        )

        if previous_swing > 300:
            signal += 5.0

    if following:
        following_swing = _evaluation_swing(
            following
        )

        if following_swing > 300:
            signal += 5.0

    return _clamp(
        signal,
        0.0,
        10.0
    )


def _moment_type(move):
    classification = _classification(
        move
    )

    if move.get("is_checkmate"):
        return "checkmate"

    if move.get("is_promotion"):
        return "promotion"

    if _mate_signal(move) >= 50:
        return "mating_change"

    if classification == "Brilliant":
        return "brilliant"

    if classification == "Great":
        return "great"

    if classification == "Blunder":
        return "blunder"

    if classification == "Miss":
        return "miss"

    if classification == "Mistake":
        return "mistake"

    if classification == "Inaccuracy":
        return "inaccuracy"

    if move.get("is_capture"):
        return "capture"

    if move.get("is_check"):
        return "check"

    return "position_change"


def _reason(move):
    classification = _classification(
        move
    )

    if move.get("is_checkmate"):
        return "Checkmate"

    if move.get("is_promotion"):
        return "Important promotion"

    if _mate_signal(move) >= 50:
        return "Major mating change"

    if classification == "Brilliant":
        return "Brilliant tactical or strategic move"

    if classification == "Great":
        return "Important precise move"

    if classification == "Blunder":
        return "Major evaluation swing"

    if classification == "Miss":
        return "Missed important opportunity"

    if classification == "Mistake":
        return "Significant evaluation swing"

    if classification == "Inaccuracy":
        return "Important position change"

    if move.get("is_capture"):
        return "Important material exchange"

    if move.get("is_check"):
        return "Important tactical moment"

    return "Important position change"


def score_key_moment(move, all_moves=None):
    """
    Calculate an internal importance score.

    The score is only used to select moments. It is not intended
    to be shown to the user as a rating.
    """

    classification = _classification(
        move
    )

    classification_score = CLASSIFICATION_PRIORITY.get(
        classification,
        0.0
    )

    expected_score = _expected_points_score(
        move
    )

    cpl_score = _cpl_score(
        move
    )

    swing_score = _swing_score(
        move
    )

    tactical_score = _tactical_signal(
        move
    )

    verification_score = _verification_signal(
        move
    )

    mate_score = _mate_signal(
        move
    )

    trajectory_score = _trajectory_signal(
        move,
        all_moves
    )

    # ---------------------------------------------------------
    # BASE SCORE
    # ---------------------------------------------------------

    score = (
        classification_score * 0.30
        + expected_score * 0.25
        + cpl_score * 0.10
        + swing_score * 0.15
        + tactical_score * 0.05
        + verification_score * 0.05
        + mate_score * 0.10
        + trajectory_score * 0.05
    )

    # ---------------------------------------------------------
    # IMPORTANT CLASSIFICATION FLOOR
    # ---------------------------------------------------------

    # A genuine Blunder / Miss / Great / Brilliant should not
    # disappear simply because one numerical signal is weak.

    if classification == "Blunder":
        score = max(
            score,
            65.0
        )

    elif classification == "Miss":
        score = max(
            score,
            62.0
        )

    elif classification == "Great":
        score = max(
            score,
            60.0
        )

    elif classification == "Brilliant":
        score = max(
            score,
            70.0
        )

    # ---------------------------------------------------------
    # SPECIAL MOMENTS
    # ---------------------------------------------------------

    if move.get("is_checkmate"):
        score = max(
            score,
            100.0
        )

    elif move.get("is_promotion"):
        score = max(
            score,
            75.0
        )

    elif _mate_signal(move) >= 50:
        score = max(
            score,
            70.0
        )

    return round(
        _clamp(score),
        1
    )


def _too_close(move_a, move_b, minimum_distance):
    ply_a = move_a.get("ply")
    ply_b = move_b.get("ply")

    if ply_a is None or ply_b is None:
        return False

    try:
        ply_a = int(ply_a)
        ply_b = int(ply_b)
    except (TypeError, ValueError):
        return False

    return abs(
        ply_a - ply_b
    ) < minimum_distance


def _is_must_include(move):
    classification = _classification(
        move
    )

    return (
        classification in IMPORTANT_CLASSIFICATIONS
        or move.get("is_checkmate")
        or move.get("is_promotion")
        or _mate_signal(move) >= 50
    )


def _select_moments(
    candidates,
    max_moments,
    min_ply_distance
):
    """
    Select important moments while preserving chronological
    output.

    Important moments get priority over ordinary high-scoring
    contextual moments.

    The returned objects are the ORIGINAL move dictionaries,
    with key-moment metadata attached.
    """

    if not candidates:
        return []

    # ---------------------------------------------------------
    # SORT BY INTERNAL IMPORTANCE
    # ---------------------------------------------------------

    ranked = sorted(
        candidates,
        key=lambda move: (
            _safe_float(
                move.get("key_moment_score")
            ),
            _safe_float(
                move.get("ply")
            )
        ),
        reverse=True
    )

    must_include = [
        move
        for move in ranked
        if _is_must_include(move)
    ]

    optional = [
        move
        for move in ranked
        if not _is_must_include(move)
    ]

    selected = []

    # ---------------------------------------------------------
    # FIRST: IMPORTANT CLASSIFICATIONS / SPECIAL MOMENTS
    # ---------------------------------------------------------

    for candidate in must_include:

        if len(selected) >= max_moments:
            break

        if any(
            _too_close(
                candidate,
                existing,
                min_ply_distance
            )
            for existing in selected
        ):
            continue

        selected.append(candidate)

    # ---------------------------------------------------------
    # SECOND: FILL REMAINING SLOTS BY SCORE
    # ---------------------------------------------------------

    for candidate in optional:

        if len(selected) >= max_moments:
            break

        if any(
            _too_close(
                candidate,
                existing,
                min_ply_distance
            )
            for existing in selected
        ):
            continue

        selected.append(candidate)

    # ---------------------------------------------------------
    # CHRONOLOGICAL OUTPUT
    # ---------------------------------------------------------

    selected.sort(
        key=lambda move: _safe_float(
            move.get("ply")
        )
    )

    return selected


def detect_key_moments(
    moves,
    max_moments=DEFAULT_MAX_MOMENTS,
    threshold=DEFAULT_THRESHOLD,
    min_ply_distance=DEFAULT_MIN_PLY_DISTANCE
):
    """
    Detect meaningful key moments from the complete classified
    move list.

    IMPORTANT:
        Each returned key moment is the complete original move
        dictionary, not a reduced copy.

    This means all Stockfish information remains available to
    the LLM and frontend.
    """

    if not moves:
        return []

    candidates = []

    # ---------------------------------------------------------
    # SCORE EVERY MOVE
    # ---------------------------------------------------------

    for move in moves:

        score = score_key_moment(
            move,
            moves
        )

        # -----------------------------------------------------
        # ATTACH METADATA DIRECTLY TO THE ORIGINAL MOVE
        # -----------------------------------------------------

        move["key_moment_score"] = score

        move["key_moment_importance"] = (
            "critical"
            if score >= 85
            else "major"
            if score >= 60
            else "moderate"
            if score >= 40
            else "minor"
        )

        move["key_moment_type"] = _moment_type(
            move
        )

        move["key_moment_reason"] = _reason(
            move
        )

        classification = _classification(
            move
        )

        important = (
            classification in IMPORTANT_CLASSIFICATIONS
            or move.get("is_checkmate")
            or move.get("is_promotion")
            or _mate_signal(move) >= 50
        )

        if (
            important
            or score >= threshold
        ):
            candidates.append(move)

    # ---------------------------------------------------------
    # SELECT FINAL MOMENTS
    # ---------------------------------------------------------

    return _select_moments(
        candidates,
        max_moments=max_moments,
        min_ply_distance=min_ply_distance
    )


def attach_key_moment_scores(moves):
    """
    Attach key-moment scores and metadata to every move.

    Useful for debugging or frontend inspection.
    """

    if not moves:
        return []

    for move in moves:

        score = score_key_moment(
            move,
            moves
        )

        move["key_moment_score"] = score

        move["key_moment_importance"] = (
            "critical"
            if score >= 85
            else "major"
            if score >= 60
            else "moderate"
            if score >= 40
            else "minor"
        )

        move["key_moment_type"] = _moment_type(
            move
        )

        move["key_moment_reason"] = _reason(
            move
        )

    return moves
