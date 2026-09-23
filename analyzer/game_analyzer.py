import json
import time
from typing import Callable, Optional

import chess
import chess.pgn
import chess.engine

from .move_analyzer import (
    analyze_move,
    STOCKFISH_PATH
)

from .move_features import (
    extract_features
)

from .verifier import (
    attach_verification
)

from .move_classifier import (
    classify_game
)

from .key_moments import (
    detect_key_moments
)


SHORT_EXPLANATION_BATCH_SIZE = 15

DEFAULT_OUTPUT_PATH = "analysis.json"


ProgressCallback = Optional[
    Callable[[str, int, int, str], None]
]


def _report_progress(
    callback: ProgressCallback,
    stage: str,
    current: int,
    total: int,
    message: str
):
    """
    Safely report analysis progress.

    callback arguments:
        stage
        current
        total
        message
    """

    if callback is None:
        return

    try:
        callback(
            stage,
            current,
            total,
            message
        )
    except Exception as error:
        # Progress reporting must NEVER
        # break the actual chess analysis.
        print(
            f"[Progress warning] {error}"
        )


def _generate_short_explanations(
    moves,
    llm_client,
    batch_size=SHORT_EXPLANATION_BATCH_SIZE
):
    """
    Generate short explanations for EVERY move.

    Moves are processed in batches.

    Internal batch IDs exist only inside the
    LLM request and are never written into the
    actual move dictionaries.
    """

    total_moves = len(moves)

    print(
        f"\nGenerating short explanations "
        f"for {total_moves} moves..."
    )

    total_start = time.perf_counter()

    for start in range(
        0,
        total_moves,
        batch_size
    ):

        batch = moves[
            start:start + batch_size
        ]

        first_ply = batch[0]["ply"]
        last_ply = batch[-1]["ply"]

        print(
            f"  Sending batch "
            f"{first_ply}-{last_ply}..."
        )

        batch_start = time.perf_counter()

        try:

            explanations = (
                llm_client
                .explain_moves_short_batch(
                    batch
                )
            )

            explanation_map = {
                item.id: item.explanation
                for item in explanations
            }

            for local_id, move in enumerate(
                batch,
                start=1
            ):

                move[
                    "llm_short_explanation"
                ] = explanation_map.get(
                    local_id
                )

            missing = [
                move["ply"]
                for move in batch
                if not move.get(
                    "llm_short_explanation"
                )
            ]

            elapsed = (
                time.perf_counter()
                - batch_start
            )

            if missing:

                print(
                    f"  WARNING: Missing "
                    f"explanations for plies "
                    f"{missing}"
                )

            else:

                print(
                    f"  ✓ Generated "
                    f"{len(batch)} explanations "
                    f"in {elapsed:.1f}s"
                )

        except Exception as error:

            elapsed = (
                time.perf_counter()
                - batch_start
            )

            print(
                f"  [LLM BATCH ERROR] "
                f"plies {first_ply}-{last_ply} "
                f"after {elapsed:.1f}s: "
                f"{error}"
            )

            for move in batch:

                move[
                    "llm_short_explanation"
                ] = None

    total_elapsed = (
        time.perf_counter()
        - total_start
    )

    print(
        f"Short explanation generation "
        f"finished in {total_elapsed:.1f}s"
    )


def _generate_key_moment_explanations(
    key_moments,
    moves,
    llm_client
):
    """
    Generate detailed explanations for ALL
    key moments using ONE request.

    The LLM returns:
        ply
        explanation

    The explanation is attached to:
        - key_moments
        - corresponding move
    """

    if not key_moments:
        return

    print(
        "\nGenerating detailed explanations "
        "for key moments..."
    )

    start_time = time.perf_counter()

    try:

        explanations = (
            llm_client
            .explain_key_moments_batch(
                key_moments
            )
        )

        explanation_map = {
            item.ply: item.explanation
            for item in explanations
        }

        for moment in key_moments:

            ply = moment["ply"]

            moment[
                "llm_explanation"
            ] = explanation_map.get(
                ply
            )

        move_map = {
            move["ply"]: move
            for move in moves
        }

        for ply, explanation in (
            explanation_map.items()
        ):

            move = move_map.get(ply)

            if move is not None:

                move[
                    "llm_explanation"
                ] = explanation

        missing = [
            moment["ply"]
            for moment in key_moments
            if not moment.get(
                "llm_explanation"
            )
        ]

        elapsed = (
            time.perf_counter()
            - start_time
        )

        if missing:

            print(
                f"  WARNING: Missing detailed "
                f"explanations for plies "
                f"{missing}"
            )

        else:

            print(
                f"  ✓ Generated detailed "
                f"explanations for "
                f"{len(key_moments)} key moments "
                f"in {elapsed:.1f}s"
            )

    except Exception as error:

        elapsed = (
            time.perf_counter()
            - start_time
        )

        print(
            f"  [LLM KEY MOMENT BATCH ERROR] "
            f"after {elapsed:.1f}s: "
            f"{error}"
        )

        for moment in key_moments:

            moment[
                "llm_explanation"
            ] = None

        move_map = {
            move["ply"]: move
            for move in moves
        }

        for moment in key_moments:

            move = move_map.get(
                moment["ply"]
            )

            if move is not None:

                move[
                    "llm_explanation"
                ] = None


def analyze_game(
    pgn_path,
    generate_llm_explanations=False,
    progress_callback: ProgressCallback = None
):
    """
    Analyze a complete chess game.

    Stockfish always runs first.

    Pipeline:

        PGN
         ↓
        Stockfish
         ↓
        Features + verification
         ↓
        Move classification
         ↓
        Key moment detection
         ↓
        Optional LLM explanations

    The LLM stage is optional and is now
    separated from the normal Stockfish
    analysis used by the web application.
    """

    _report_progress(
        progress_callback,
        "pgn",
        0,
        1,
        "Reading PGN..."
    )

    with open(
        pgn_path,
        "r"
    ) as file:

        game = chess.pgn.read_game(
            file
        )

    if game is None:

        raise ValueError(
            "Could not read PGN file."
        )

    total_plies = sum(
        1
        for _ in game.mainline_moves()
    )

    _report_progress(
        progress_callback,
        "pgn",
        1,
        1,
        "PGN loaded successfully."
    )

    board = game.board()

    engine = (
        chess.engine
        .SimpleEngine
        .popen_uci(
            STOCKFISH_PATH
        )
    )

    analyzed_moves = []

    try:

        _report_progress(
            progress_callback,
            "stockfish",
            0,
            total_plies,
            "Stockfish initialized."
        )

        # =================================================
        # STOCKFISH MAIN PASS
        # =================================================

        for ply, move in enumerate(
            game.mainline_moves(),
            start=1
        ):

            player = board.turn

            move_number = (
                board.fullmove_number
            )

            turn = (
                "White"
                if player == chess.WHITE
                else "Black"
            )

            san = board.san(
                move
            )

            fen_before = board.fen()

            _report_progress(
                progress_callback,
                "stockfish",
                ply,
                total_plies,
                (
                    f"Analyzing move "
                    f"{ply} / {total_plies} "
                    f"with Stockfish..."
                )
            )

            result = analyze_move(
                board,
                move,
                engine
            )

            board_after = board.copy()

            board_after.push(
                move
            )

            features = extract_features(
                board,
                board_after,
                move,
                result
            )

            result.update(
                features
            )

            result["ply"] = ply

            result["fen_before"] = (
                fen_before
            )

            result["move_number"] = (
                move_number
            )

            result["turn"] = turn

            result["notation"] = (
                f"{move_number}. {san}"
                if player == chess.WHITE
                else f"{move_number}... {san}"
            )

            analyzed_moves.append(
                result
            )

            board.push(
                move
            )


        # =================================================
        # VERIFICATION PASS
        # =================================================

        _report_progress(
            progress_callback,
            "verification",
            0,
            total_plies,
            "Checking critical positions..."
        )

        board = game.board()

        for index, (
            move_data,
            move
        ) in enumerate(
            zip(
                analyzed_moves,
                game.mainline_moves()
            ),
            start=1
        ):

            board_after = board.copy()

            board_after.push(
                move
            )

            attach_verification(
                move_data,
                board_after,
                engine
            )

            board.push(
                move
            )

            _report_progress(
                progress_callback,
                "verification",
                index,
                total_plies,
                (
                    f"Checking position "
                    f"{index} / {total_plies}..."
                )
            )

    finally:

        engine.quit()


    # =====================================================
    # CLASSIFICATION
    # =====================================================

    _report_progress(
        progress_callback,
        "classification",
        0,
        1,
        "Classifying moves..."
    )

    classified_moves = classify_game(
        analyzed_moves
    )

    _report_progress(
        progress_callback,
        "classification",
        1,
        1,
        "Move classification complete."
    )


    # =====================================================
    # KEY MOMENTS
    # =====================================================

    _report_progress(
        progress_callback,
        "key_moments",
        0,
        1,
        "Detecting key moments..."
    )

    key_moments = detect_key_moments(
        classified_moves
    )

    _report_progress(
        progress_callback,
        "key_moments",
        1,
        1,
        (
            f"Detected "
            f"{len(key_moments)} key moments."
        )
    )


    # =====================================================
    # OPTIONAL LLM
    # =====================================================

    if generate_llm_explanations:

        from llm.client import (
            LLMClient
        )

        llm_client = LLMClient()

        _generate_short_explanations(
            classified_moves,
            llm_client
        )

        _generate_key_moment_explanations(
            key_moments,
            classified_moves,
            llm_client
        )


    _report_progress(
        progress_callback,
        "complete",
        1,
        1,
        "Stockfish analysis complete."
    )


    return {
        "headers": dict(
            game.headers
        ),

        "total_plies": len(
            classified_moves
        ),

        "total_moves": (
            len(classified_moves) + 1
        ) // 2,

        "moves": classified_moves,

        "key_moments": key_moments
    }


def save_analysis_json(
    result,
    output_path=DEFAULT_OUTPUT_PATH
):
    """
    Save the complete ChessMate analysis
    to JSON.
    """

    with open(
        output_path,
        "w"
    ) as file:

        json.dump(
            result,
            file,
            indent=2,
            ensure_ascii=False
        )

    print(
        f"\nAnalysis JSON saved to:"
        f"\n{output_path}"
    )


def print_game_analysis(
    result
):
    """
    Print a readable summary of the analysis.
    """

    headers = result[
        "headers"
    ]

    print("\nGAME")
    print("----")

    print(
        f"{headers.get('White', '?')} "
        f"vs "
        f"{headers.get('Black', '?')}"
    )

    print(
        "Result:",
        headers.get(
            "Result",
            "?"
        )
    )

    print(
        "Moves:",
        result[
            "total_moves"
        ]
    )

    print(
        "\nMOVE ANALYSIS"
    )

    print(
        "-------------"
    )

    for move in result[
        "moves"
    ]:

        print(
            f"{move['notation']:<10} "
            f"{move['classification']:<10} "
            f"{move['evaluation_before']['display']} "
            f"-> "
            f"{move['evaluation_after']['display']}"
        )

        explanation = move.get(
            "llm_short_explanation"
        )

        if explanation:

            print(
                "  AI:",
                explanation
            )

    print(
        "\nKEY MOMENTS"
    )

    print(
        "-----------"
    )

    if not result[
        "key_moments"
    ]:

        print(
            "No key moments detected."
        )

        return

    for index, moment in enumerate(
        result["key_moments"],
        start=1
    ):

        print(
            f"\n{index}. "
            f"{moment['notation']}"
        )

        print(
            "Classification:",
            moment[
                "classification"
            ]
        )

        print(
            "Best move:",
            moment[
                "best_move"
            ]
        )

        print(
            "Evaluation:",
            moment[
                "evaluation_before"
            ]["display"],
            "->",
            moment[
                "evaluation_after"
            ]["display"]
        )

        print(
            "Importance:",
            moment.get(
                "key_moment_importance",
                "unknown"
            )
        )

        print(
            "Type:",
            moment.get(
                "key_moment_type",
                "unknown"
            )
        )

        print(
            "Reason:",
            moment.get(
                "key_moment_reason",
                "unknown"
            )
        )

        detailed = moment.get(
            "llm_explanation"
        )

        if detailed:

            print(
                "\n  EXPLANATION:"
            )

            print(
                "  ",
                detailed
            )


if __name__ == "__main__":

    PGN_PATH = "games/test.pgn"

    result = analyze_game(
        PGN_PATH,
        generate_llm_explanations=True
    )

    save_analysis_json(
        result,
        "analysis.json"
    )

    print_game_analysis(
        result
    )
