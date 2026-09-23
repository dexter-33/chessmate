import chess

from .move_analyzer import analyze_position


# ==================================================
# CONFIGURATION
# ==================================================

VERIFICATION_NODES = 600_000
VERIFICATION_MULTIPV = 2


# ==================================================
# SAFE NUMERIC HELPERS
# ==================================================

def safe_number(value, default=0.0):
    """
    Convert None/non-numeric values into a safe number.
    """

    if value is None:
        return default

    return value


# ==================================================
# CRITICAL MOVE DETECTION
# ==================================================

def is_critical_move(move):
    """
    Determine whether a move deserves deeper analysis.

    A move is considered critical when it has a
    significant expected-score loss, significant
    centipawn loss, tactical characteristics, or
    a mate transition.
    """

    expected_loss = safe_number(
        move.get(
            "expected_points_loss"
        )
    )

    raw_loss = safe_number(
        move.get(
            "evaluation_loss"
        )
    )

    is_capture = move.get(
        "is_capture",
        False
    )

    is_check = move.get(
        "is_check",
        False
    )

    is_promotion = move.get(
        "is_promotion",
        False
    )

    before = move.get(
        "evaluation_before",
        {}
    )

    after = move.get(
        "evaluation_after",
        {}
    )

    before_type = before.get(
        "type"
    )

    after_type = after.get(
        "type"
    )


    # --------------------------------------------------
    # Large expected-score loss
    # --------------------------------------------------

    if expected_loss >= 5:
        return True


    # --------------------------------------------------
    # Significant raw CPL
    # --------------------------------------------------

    if raw_loss >= 150:
        return True


    # --------------------------------------------------
    # Tactical move
    # --------------------------------------------------

    if (
        is_capture
        or
        is_check
        or
        is_promotion
    ):
        return True


    # --------------------------------------------------
    # Mate transition
    # --------------------------------------------------

    if before_type != after_type:
        return True


    # --------------------------------------------------
    # Mate distance changes
    # --------------------------------------------------

    if (
        before_type == "mate"
        and
        after_type == "mate"
    ):

        before_mate = before.get(
            "value"
        )

        after_mate = after.get(
            "value"
        )

        if (
            before_mate is not None
            and
            after_mate is not None
            and
            before_mate != after_mate
        ):
            return True


    return False


# ==================================================
# VERIFY MOVE
# ==================================================

def verify_move(
    board_after,
    engine
):
    """
    Deeply analyze the position after a move.
    """

    return analyze_position(
        board_after,
        engine,
        multipv=VERIFICATION_MULTIPV,
        nodes=VERIFICATION_NODES
    )


# ==================================================
# ATTACH VERIFICATION
# ==================================================

def attach_verification(
    move,
    board_after,
    engine
):
    """
    Add deep MultiPV analysis when necessary.
    """

    if not is_critical_move(
        move
    ):

        move["verified"] = False

        move["verification"] = []

        return move


    analysis = verify_move(
        board_after,
        engine
    )

    move["verified"] = True

    move["verification"] = []

    player = (
        chess.WHITE
        if move["player"] == "White"
        else chess.BLACK
    )


    for rank, info in enumerate(
        analysis,
        start=1
    ):

        pv = info.get(
            "pv",
            []
        )

        score = info["score"].pov(
            player
        )


        # --------------------------------------------------
        # Store clean score information
        # --------------------------------------------------

        if score.is_mate():

            mate_value = score.mate()

            score_data = {

                "type": "mate",

                "value": mate_value,

                "display": (
                    f"Mate in {mate_value}"
                    if mate_value is not None
                    and mate_value > 0

                    else
                    f"Getting mated in "
                    f"{abs(mate_value)}"
                    if mate_value is not None
                    and mate_value < 0

                    else
                    "Mate"
                )
            }

        else:

            cp = score.score()

            score_data = {

                "type": "cp",

                "value": cp,

                "display": (
                    f"{cp / 100:+.2f}"
                    if cp is not None
                    else "Unknown"
                )
            }


        move["verification"].append({

            "rank": rank,

            "score": score_data,

            "pv": [
                item.uci()
                for item in pv
            ]
        })


    return move
