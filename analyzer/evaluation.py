import math

# Controls how quickly centipawn evaluations approach 0/1.
# 600 means:
#   +600 cp -> ~0.881 expected score
#   +1200 cp -> ~0.982
#   -600 cp -> ~0.119
NORMALIZATION_SCALE = 600


def score_to_cp(score):
    """
    Return centipawn score.

    Returns None for mate scores.
    """
    if score is None or score.is_mate():
        return None

    return score.score()


def expected_score(score):
    """
    Convert a Stockfish score into a normalized expected score [0, 1].

    IMPORTANT:
    This is expected score, not literal win probability.

    1.0 = completely winning
    0.5 = approximately equal
    0.0 = completely losing

    Mate scores are handled explicitly.
    """

    if score is None:
        return 0.5

    if score.is_mate():
        mate_value = score.mate()

        # A finite positive mate means the side whose POV we are
        # evaluating is delivering mate.
        if mate_value is not None:
            if mate_value > 0:
                return 1.0

            if mate_value < 0:
                return 0.0

        # This case is mainly for unusual/terminal representations.
        return 0.5

    cp = score.score()

    if cp is None:
        return 0.5

    value = 0.5 + 0.5 * math.tanh(cp / NORMALIZATION_SCALE)

    return max(0.0, min(1.0, value))


def expected_points(score):
    """
    Expected score expressed on a 0-100 scale.
    """
    return expected_score(score) * 100.0


def expected_score_loss(before, after):
    """
    Expected-point loss caused by a move.

    Positive = player lost something.
    Zero = no measurable loss.
    """

    before_points = expected_points(before)
    after_points = expected_points(after)

    return max(0.0, before_points - after_points)


def mate_distance(score):
    """
    Return absolute mate distance.

    Example:
        Mate in 5        -> 5
        Getting mated 5  -> 5
        Normal evaluation -> None
    """

    if score is None or not score.is_mate():
        return None

    value = score.mate()

    if value is None:
        return None

    return abs(value)


def is_winning_mate(score):
    """
    True if the side being evaluated has a forced mate.
    """

    if score is None or not score.is_mate():
        return False

    value = score.mate()

    return value is not None and value > 0


def is_losing_mate(score):
    """
    True if the side being evaluated is getting mated.
    """

    if score is None or not score.is_mate():
        return False

    value = score.mate()

    return value is not None and value < 0


def mate_status(score):
    """
    Return a simple mate state:

        "winning_mate"
        "losing_mate"
        None
    """

    if is_winning_mate(score):
        return "winning_mate"

    if is_losing_mate(score):
        return "losing_mate"

    return None


def mate_distance_change(before, after):
    """
    Measure how the mating situation changed.

    Positive value:
        mating distance became worse.

    Negative value:
        mating distance improved.

    Zero:
        same mate distance.

    None:
        not comparable.
    """

    before_distance = mate_distance(before)
    after_distance = mate_distance(after)

    if before_distance is None or after_distance is None:
        return None

    return after_distance - before_distance
