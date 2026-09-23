from typing import Any, Dict, List, Literal

from pydantic import BaseModel, ConfigDict


class AnalyzeResponse(BaseModel):

    model_config = ConfigDict(
        extra="forbid"
    )

    game_id: str

    filename: str

    status: Literal[
        "queued"
    ]

    message: str


class ProgressResponse(BaseModel):

    model_config = ConfigDict(
        extra="forbid"
    )

    game_id: str

    status: str

    stage: str

    current: int

    total: int

    percent: int

    message: str

    error: str | None = None


class ReviewRequest(BaseModel):

    model_config = ConfigDict(
        extra="forbid"
    )

    analysis_type: Literal[
        "moves",
        "key_moments"
    ]


class ReviewResponse(BaseModel):

    model_config = ConfigDict(
        extra="forbid"
    )

    game_id: str

    analysis_type: Literal[
        "moves",
        "key_moments"
    ]

    message: str


class MoveAnalysisResponse(BaseModel):

    model_config = ConfigDict(
        extra="forbid"
    )

    game_id: str

    headers: Dict[str, Any]

    total_plies: int

    total_moves: int

    analysis_type: str

    moves: List[Dict[str, Any]]


class KeyMomentsResponse(BaseModel):

    model_config = ConfigDict(
        extra="forbid"
    )

    game_id: str

    analysis_type: str

    key_moments: List[Dict[str, Any]]


class HealthResponse(BaseModel):

    model_config = ConfigDict(
        extra="forbid"
    )

    status: str
