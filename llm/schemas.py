from typing import List

from pydantic import BaseModel, ConfigDict


class ShortMoveExplanation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    explanation: str


class BatchMoveExplanation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: int
    explanation: str


class BatchMoveExplanations(BaseModel):
    model_config = ConfigDict(extra="forbid")

    explanations: List[BatchMoveExplanation]


class KeyMomentExplanation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ply: int
    explanation: str


class BatchKeyMomentExplanations(BaseModel):
    model_config = ConfigDict(extra="forbid")

    explanations: List[KeyMomentExplanation]
