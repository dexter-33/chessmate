from typing import Optional

import ollama

from .prompts import (
    build_short_move_messages,
    build_short_batch_messages,
    build_key_moment_batch_messages,
)

from .schemas import (
    ShortMoveExplanation,
    BatchMoveExplanations,
    BatchKeyMomentExplanations,
)


MODEL_NAME = "qwen3:8b"

DEFAULT_TEMPERATURE = 0.15

DEFAULT_SHORT_MAX_COMPLETION_TOKENS = 100

# 25 moves per request.
DEFAULT_BATCH_MAX_COMPLETION_TOKENS = 1100

# Key moments only need explanation + ply.
DEFAULT_KEY_MOMENT_BATCH_MAX_COMPLETION_TOKENS = 1200

# Much smaller than Ollama's default 40960.
OLLAMA_CONTEXT_SIZE = 5120


class LLMClient:
    """
    Local Ollama client for ChessMate.

    Stockfish:
        - evaluates positions
        - identifies best moves
        - classifies moves
        - detects key moments

    Qwen:
        - explains the chess meaning of those results
    """

    def __init__(
        self,
        model: str = MODEL_NAME,
        host: Optional[str] = None,
    ):
        self.model = model

        if host:
            self.client = ollama.Client(
                host=host
            )
        else:
            self.client = ollama.Client()

    def _chat(
        self,
        messages,
        temperature,
        max_tokens,
        schema=None,
    ):
        kwargs = {
            "model": self.model,
            "messages": messages,
            "think": False,
            "options": {
                "temperature": temperature,
                "num_predict": max_tokens,
                "num_ctx": OLLAMA_CONTEXT_SIZE,
            },
            # Keep Qwen loaded between batches.
            "keep_alive": "15m",
        }

        if schema is not None:
            kwargs["format"] = (
                schema.model_json_schema()
            )

        response = self.client.chat(
            **kwargs
        )

        return response.message.content

    def explain_move_short(
        self,
        move_data
    ):
        messages = (
            build_short_move_messages(
                move_data
            )
        )

        content = self._chat(
            messages,
            temperature=DEFAULT_TEMPERATURE,
            max_tokens=(
                DEFAULT_SHORT_MAX_COMPLETION_TOKENS
            ),
            schema=ShortMoveExplanation,
        )

        return (
            ShortMoveExplanation
            .model_validate_json(content)
        )

    def explain_moves_short_batch(
        self,
        moves
    ):
        if not moves:
            return []

        messages = (
            build_short_batch_messages(
                moves
            )
        )

        content = self._chat(
            messages,
            temperature=DEFAULT_TEMPERATURE,
            max_tokens=(
                DEFAULT_BATCH_MAX_COMPLETION_TOKENS
            ),
            schema=BatchMoveExplanations,
        )

        result = (
            BatchMoveExplanations
            .model_validate_json(content)
        )

        return result.explanations
    def explain_key_moments_batch(
        self,
        key_moments
    ):
        if not key_moments:
            return []
    
        messages = (
            build_key_moment_batch_messages(
                key_moments
            )
        )
    
        content = self._chat(
            messages,
            temperature=DEFAULT_TEMPERATURE,
            max_tokens=(
                DEFAULT_KEY_MOMENT_BATCH_MAX_COMPLETION_TOKENS
            ),
            schema=BatchKeyMomentExplanations,
        )
    
        print("\n========== KEY MOMENT RAW RESPONSE ==========")
        print(content)
        print("=============================================\n")
    
        result = (
            BatchKeyMomentExplanations
            .model_validate_json(content)
        )
    
        return result.explanations
