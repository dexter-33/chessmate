from pathlib import Path

from fastapi.staticfiles import StaticFiles

from fastapi import (
    FastAPI,
    File,
    HTTPException,
    UploadFile,
    BackgroundTasks,
)

from fastapi.middleware.cors import (
    CORSMiddleware
)

from .schemas import (
    AnalyzeResponse,
    HealthResponse,
    KeyMomentsResponse,
    MoveAnalysisResponse,
    ProgressResponse,
    ReviewRequest,
    ReviewResponse,
)

from .services.analysis_service import (
    create_analysis_job,
    run_stockfish_analysis,
    get_progress,
    get_analysis,
    get_key_moments,
    get_moves,
    generate_review,
)


app = FastAPI(
    title="ChessMate API",
    description=(
        "Backend API for the "
        "ChessMate AI Chess Reviewer."
    ),
    version="1.0.0",
)


BASE_DIR = Path(__file__).resolve().parent.parent
FRONTEND_DIR = BASE_DIR / "frontend"


# =========================================================
# CORS
# =========================================================

app.add_middleware(
    CORSMiddleware,

    allow_origins=[
        # localhost
        "http://localhost:5500",
        "http://localhost:3000",
        "http://localhost:5173",
        "http://0.0.0.0:5500",

        # 127.0.0.1
        "http://127.0.0.1:5500",
        "http://127.0.0.1:3000",
        "http://127.0.0.1:5173",

        # 127.0.0.0
        "http://127.0.0.0:5500",
        "http://127.0.0.0:3000",
        "http://127.0.0.0:5173",
    ],

    allow_credentials=True,

    allow_methods=["*"],

    allow_headers=["*"],
)


# =========================================================
# HEALTH
# =========================================================

@app.get(
    "/api/health",
    response_model=HealthResponse
)
def health_check():

    return {
        "status": "ok"
    }


# =========================================================
# START STOCKFISH ANALYSIS
# =========================================================

@app.post(
    "/api/games/analyze",
    response_model=AnalyzeResponse
)
async def analyze_game_endpoint(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...)
):

    filename = (
        file.filename
        or "game.pgn"
    )

    if not filename.lower().endswith(
        ".pgn"
    ):

        raise HTTPException(
            status_code=400,
            detail=(
                "Only PGN files "
                "are supported."
            )
        )

    try:

        pgn_content = (
            await file.read()
        )

    except Exception as error:

        raise HTTPException(
            status_code=400,
            detail=(
                "Could not read "
                f"uploaded file: {error}"
            )
        )

    if not pgn_content:

        raise HTTPException(
            status_code=400,
            detail=(
                "The uploaded PGN "
                "file is empty."
            )
        )

    game_id = create_analysis_job(
        filename,
        pgn_content
    )

    background_tasks.add_task(
        run_stockfish_analysis,
        game_id,
        filename,
        pgn_content
    )

    return {
        "game_id": game_id,
        "filename": filename,
        "status": "queued",
        "message": (
            "Stockfish analysis started."
        )
    }


# =========================================================
# PROGRESS
# =========================================================

@app.get(
    "/api/games/{game_id}/progress",
    response_model=ProgressResponse
)
def analysis_progress_endpoint(
    game_id: str
):

    progress = get_progress(
        game_id
    )

    if progress is None:

        raise HTTPException(
            status_code=404,
            detail="Analysis job not found."
        )

    return {
        "game_id": game_id,
        **progress
    }


# =========================================================
# GENERATE USER-SELECTED REVIEW
# =========================================================

@app.post(
    "/api/games/{game_id}/review",
    response_model=ReviewResponse
)
def review_game_endpoint(
    game_id: str,
    request: ReviewRequest
):

    analysis = get_analysis(
        game_id
    )

    if analysis is None:

        raise HTTPException(
            status_code=404,
            detail=(
                "Game analysis not found."
            )
        )

    progress = get_progress(
        game_id
    )

    if (
        progress is not None
        and progress["status"] != "complete"
    ):

        raise HTTPException(
            status_code=409,
            detail=(
                "Stockfish analysis "
                "is not complete yet."
            )
        )

    try:

        generate_review(
            game_id,
            request.analysis_type
        )

    except Exception as error:

        raise HTTPException(
            status_code=500,
            detail=(
                f"Review generation failed: "
                f"{error}"
            )
        )

    return {
        "game_id": game_id,
        "analysis_type": request.analysis_type,
        "message": (
            "Review generation complete."
        )
    }


# =========================================================
# MOVES
# =========================================================

@app.get(
    "/api/games/{game_id}/moves",
    response_model=MoveAnalysisResponse
)
def move_analysis_endpoint(
    game_id: str
):

    result = get_moves(
        game_id
    )

    if result is None:

        raise HTTPException(
            status_code=404,
            detail=(
                "Game analysis not found."
            )
        )

    return result


# =========================================================
# KEY MOMENTS
# =========================================================

@app.get(
    "/api/games/{game_id}/key-moments",
    response_model=KeyMomentsResponse
)
def key_moments_endpoint(
    game_id: str
):

    result = get_key_moments(
        game_id
    )

    if result is None:

        raise HTTPException(
            status_code=404,
            detail=(
                "Game analysis not found."
            )
        )

    return result
# =========================================================
# FRONTEND
# =========================================================

app.mount(
    "/",
    StaticFiles(
        directory=FRONTEND_DIR,
        html=True
    ),
    name="frontend",
)
