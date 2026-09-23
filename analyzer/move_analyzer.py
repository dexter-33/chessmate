import chess
import chess.engine

from .evaluation import (
    expected_score,
    expected_points,
    expected_score_loss,
    score_to_cp,
    mate_distance
)


# ==================================================
# CONFIGURATION
# ==================================================

STOCKFISH_PATH = "/usr/bin/stockfish"

ANALYSIS_NODES = 100_000
MULTI_PV = 3


# ==================================================
# SCORE FORMATTING
# ==================================================

def format_score(score: chess.engine.Score):
    """
    Convert Stockfish score into a clean dictionary.
    """

    if score.is_mate():

        mate_value = score.mate()

        if mate_value is None:
            return {
                "type": "mate",
                "value": None,
                "display": "Mate"
            }

        if mate_value > 0:
            display = f"Mate in {mate_value}"

        elif mate_value < 0:
            display = (
                f"Getting mated in "
                f"{abs(mate_value)}"
            )

        else:
            display = "Checkmate"

        return {
            "type": "mate",
            "value": mate_value,
            "display": display
        }


    cp = score.score()

    return {
        "type": "cp",
        "value": cp,
        "display": f"{cp / 100:+.2f}"
    }


# ==================================================
# ENGINE ANALYSIS
# ==================================================

def analyze_position(
    board,
    engine,
    multipv=MULTI_PV,
    nodes=ANALYSIS_NODES
):
    """
    Analyze a position using a fixed node budget.
    """

    result = engine.analyse(
        board,
        chess.engine.Limit(
            nodes=nodes
        ),
        multipv=multipv
    )

    if not isinstance(result, list):
        result = [result]

    return result


# ==================================================
# MOVE ANALYZER
# ==================================================

def analyze_move(
    board,
    move,
    engine
):
    """
    Analyze a single played move.
    """

    position_before = board.fen()

    player = board.turn

    player_name = (
        "White"
        if player == chess.WHITE
        else "Black"
    )


    # ==================================================
    # BASIC MOVE INFORMATION
    # ==================================================

    played_move_san = board.san(move)

    played_move_uci = move.uci()

    is_capture = board.is_capture(move)

    is_check = board.gives_check(move)

    is_castling = board.is_castling(move)

    is_promotion = (
        move.promotion is not None
    )


    # ==================================================
    # ANALYSIS BEFORE
    # ==================================================

    analysis_before = analyze_position(
        board,
        engine
    )

    best_info = analysis_before[0]

    best_pv = best_info.get(
        "pv",
        []
    )

    best_move = (
        best_pv[0]
        if best_pv
        else None
    )


    if best_move is not None:

        best_move_san = board.san(
            best_move
        )

        best_move_uci = best_move.uci()

    else:

        best_move_san = None
        best_move_uci = None


    raw_score_before = (
        best_info["score"].pov(
            player
        )
    )

    evaluation_before = (
        format_score(
            raw_score_before
        )
    )


    # ==================================================
    # CANDIDATE MOVES
    # ==================================================

    candidate_moves = []


    for rank, info in enumerate(
        analysis_before,
        start=1
    ):

        pv = info.get(
            "pv",
            []
        )

        if not pv:
            continue

        candidate_move = pv[0]

        candidate_score = (
            info["score"].pov(
                player
            )
        )

        candidate_moves.append({

            "rank": rank,

            "move": board.san(
                candidate_move
            ),

            "uci": candidate_move.uci(),

            "evaluation": (
                format_score(
                    candidate_score
                )
            ),

            "expected_score": (
                expected_score(
                    candidate_score
                )
            ),

            "expected_points": (
                expected_points(
                    candidate_score
                )
            )
        })


    # ==================================================
    # POSITION AFTER
    # ==================================================

    board_after = board.copy()

    board_after.push(move)

    position_after = (
        board_after.fen()
    )


    game_over = (
        board_after.is_game_over()
    )

    is_checkmate = (
        board_after.is_checkmate()
    )

    is_stalemate = (
        board_after.is_stalemate()
    )


    # ==================================================
    # ANALYSIS AFTER
    # ==================================================

    analysis_after = analyze_position(
        board_after,
        engine,
        multipv=1
    )

    after_info = analysis_after[0]

    raw_score_after = (
        after_info["score"].pov(
            player
        )
    )

    evaluation_after = (
        format_score(
            raw_score_after
        )
    )


    # ==================================================
    # PRINCIPAL VARIATION
    # ==================================================

    pv = after_info.get(
        "pv",
        []
    )

    principal_variation = [
        pv_move.uci()
        for pv_move in pv
    ]


    # ==================================================
    # RAW EVALUATION LOSS
    # ==================================================

    before_cp = score_to_cp(
        raw_score_before
    )

    after_cp = score_to_cp(
        raw_score_after
    )

    evaluation_change = None
    evaluation_loss = None


    if (
        before_cp is not None
        and
        after_cp is not None
    ):

        evaluation_change = (
            after_cp - before_cp
        )

        evaluation_loss = max(
            0,
            -evaluation_change
        )


    # ==================================================
    # EXPECTED SCORE
    # ==================================================

    normalized_before = (
        expected_score(
            raw_score_before
        )
    )

    normalized_after = (
        expected_score(
            raw_score_after
        )
    )

    normalized_change = (
        normalized_after
        -
        normalized_before
    )

    normalized_loss = (
        max(
            0.0,
            normalized_before
            -
            normalized_after
        )
    )


    # ==================================================
    # EXPECTED POINTS
    # ==================================================

    expected_before = (
        expected_points(
            raw_score_before
        )
    )

    expected_after = (
        expected_points(
            raw_score_after
        )
    )

    points_loss = (
        expected_score_loss(
            raw_score_before,
            raw_score_after
        )
    )


    # ==================================================
    # RETURN
    # ==================================================

    return {

        "player": player_name,

        "played_move": played_move_san,

        "played_move_uci": played_move_uci,

        "position_before": position_before,

        "position_after": position_after,

        "is_capture": is_capture,

        "is_check": is_check,

        "is_castling": is_castling,

        "is_promotion": is_promotion,

        "game_over": game_over,

        "is_checkmate": is_checkmate,

        "is_stalemate": is_stalemate,

        "best_move": best_move_san,

        "best_move_uci": best_move_uci,

        "evaluation_before": evaluation_before,

        "evaluation_after": evaluation_after,

        "evaluation_change": evaluation_change,

        "evaluation_loss": evaluation_loss,

        "expected_score_before": normalized_before,

        "expected_score_after": normalized_after,

        "expected_score_change": normalized_change,

        "expected_score_loss": normalized_loss,

        "expected_points_before": expected_before,

        "expected_points_after": expected_after,

        "expected_points_loss": points_loss,

        "candidate_moves": candidate_moves,

        "principal_variation": principal_variation
    }
