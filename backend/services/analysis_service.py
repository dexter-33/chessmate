import os
import tempfile
import uuid
from typing import Any, Dict, Literal

from analyzer.game_analyzer import (
    analyze_game,
    _generate_short_explanations,
    _generate_key_moment_explanations,
)

from backend.progress import AnalysisProgress


_ANALYSES: Dict[
    str,
    Dict[str, Any]
] = {}

_PROGRESS: Dict[
    str,
    AnalysisProgress
] = {}


AnalysisType = Literal[
    "moves",
    "key_moments"
]


def create_analysis_job(
    filename: str,
    pgn_content: bytes
) -> str:

    game_id = str(
        uuid.uuid4()
    )

    _PROGRESS[game_id] = (
        AnalysisProgress()
    )

    return game_id


def run_stockfish_analysis(
    game_id: str,
    filename: str,
    pgn_content: bytes
):

    progress = _PROGRESS[
        game_id
    ]

    temp_path = None

    try:

        with tempfile.NamedTemporaryFile(
            mode="wb",
            suffix=".pgn",
            delete=False
        ) as temp_file:

            temp_file.write(
                pgn_content
            )

            temp_path = (
                temp_file.name
            )


        def progress_callback(
            stage,
            current,
            total,
            message
        ):

            progress.update(
                stage,
                current,
                total,
                message
            )


        result = analyze_game(
            temp_path,
            generate_llm_explanations=False,
            progress_callback=progress_callback
        )


        _ANALYSES[
            game_id
        ] = {
            "game_id": game_id,
            "filename": filename,
            "analysis_type": "stockfish",
            **result
        }


        progress.complete(
            "Stockfish analysis complete."
        )

    except Exception as error:

        progress.fail(
            str(error)
        )

        print(
            f"[ChessMate] Analysis failed "
            f"for {game_id}: {error}"
        )

    finally:

        if (
            temp_path is not None
            and os.path.exists(temp_path)
        ):

            os.remove(
                temp_path
            )


def get_progress(
    game_id: str
):

    progress = _PROGRESS.get(
        game_id
    )

    if progress is None:
        return None

    return progress.get()


def get_analysis(
    game_id: str
):

    return _ANALYSES.get(
        game_id
    )


def get_moves(
    game_id: str
):

    analysis = get_analysis(
        game_id
    )

    if analysis is None:
        return None


    return {
        "game_id": game_id,
        "headers": analysis.get(
            "headers",
            {}
        ),
        "total_plies": analysis.get(
            "total_plies",
            0
        ),
        "total_moves": analysis.get(
            "total_moves",
            0
        ),
        "analysis_type": "stockfish",
        "moves": analysis.get(
            "moves",
            []
        )
    }


def get_key_moments(
    game_id: str
):

    analysis = get_analysis(
        game_id
    )

    if analysis is None:
        return None


    return {
        "game_id": game_id,
        "analysis_type": "stockfish",
        "key_moments": analysis.get(
            "key_moments",
            []
        )
    }


def generate_review(
    game_id: str,
    analysis_type: AnalysisType
):

    analysis = get_analysis(
        game_id
    )

    if analysis is None:

        raise ValueError(
            "Game analysis not found."
        )


    from llm.client import (
        LLMClient
    )

    llm_client = LLMClient()


    moves = analysis.get(
        "moves",
        []
    )

    key_moments = analysis.get(
        "key_moments",
        []
    )


    if analysis_type == "moves":

        _generate_short_explanations(
            moves,
            llm_client
        )

    elif analysis_type == "key_moments":

        _generate_key_moment_explanations(
            key_moments,
            moves,
            llm_client
        )

    else:

        raise ValueError(
            "Invalid analysis type."
        )


    analysis[
        "analysis_type"
    ] = analysis_type


    return analysis
