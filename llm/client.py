import json
import re
from typing import Optional

import ollama

from .chess_facts import validate_explanation
from .prompts import (
    get_facts,
    build_short_move_messages,
    build_short_batch_messages,
    build_key_moment_batch_messages,
    build_key_moment_single_messages,
    build_repair_messages,
)

from .schemas import (
    ShortMoveExplanation,
    BatchMoveExplanation,
    BatchMoveExplanations,
    KeyMomentExplanation,
    BatchKeyMomentExplanations,
)


# ============================================================
# MODEL SETTINGS  (Qwen3 8B, non-thinking mode)
# ============================================================
#
# Qwen's recommended sampling for non-thinking mode is
# temperature 0.7 / top_p 0.8 / top_k 20 / min_p 0. That is tuned
# for open-ended chat. Here every statement must stay faithful to
# a fact sheet, so we keep the same nucleus settings but sample
# much colder. A little randomness (0.2) avoids the dull,
# repetitive phrasing that temperature 0 produces across 130 moves.
#
# Thinking mode is OFF: the facts are pre-computed, so reasoning
# tokens would only add latency, and Qwen3 in thinking mode also
# interacts badly with Ollama's JSON-schema constrained output.

MODEL_NAME = "qwen3:8b"

DEFAULT_TEMPERATURE = 0.2

# Nucleus sampling: ignore the unlikely tail of the distribution.
# This is what stops stray, invented piece/square names.
DEFAULT_TOP_P = 0.8
DEFAULT_TOP_K = 20
DEFAULT_MIN_P = 0.0

# 1.0 = off. Chess text repeats square names on purpose
# ("e5 ... e5"), and a repeat penalty distorts those tokens.
DEFAULT_REPEAT_PENALTY = 1.0

# Fixed seed: the same game gives the same explanations.
DEFAULT_SEED = 42

# The prompt is now a compact fact sheet (about 250 tokens per move)
# plus a ~1200 token system prompt, so 8k is plenty and far smaller
# than Ollama's 40960 default (less VRAM, faster prefill).
OLLAMA_CONTEXT_SIZE = 8192

# JSON overhead + ~45 words (~70 tokens) per short item, with headroom.
SHORT_TOKENS_PER_ITEM = 110
SHORT_TOKEN_OVERHEAD = 64

# ~110 words (~170 tokens) + tip + JSON, with headroom.
KEY_TOKENS_PER_ITEM = 320
KEY_TOKEN_OVERHEAD = 64

# Smaller batches keep an 8B model from mixing up positions.
# (game_analyzer sends 15 at a time; we split them internally.)
SHORT_SUB_BATCH_SIZE = 4

# Key moments are important: one request per moment.
KEY_MOMENT_SUB_BATCH_SIZE = 1

# How often we ask the model to rewrite a rejected answer
# before falling back to the fact-based text.
MAX_REPAIR_ATTEMPTS = 1

# Word limits used by the validator.
SHORT_MIN_WORDS = 8
SHORT_MAX_WORDS = 65
KEY_MIN_WORDS = 40
KEY_MAX_WORDS = 160

THINK_RE = re.compile(r"<think>.*?</think>", re.DOTALL)


def _clean_text(text):
    if text is None:
        return ""

    text = THINK_RE.sub("", str(text))
    text = re.sub(r"\s+", " ", text).strip()
    text = text.strip('"').strip()

    return text


class LLMClient:
    """
    Local Ollama client for ChessMate.

    Stockfish:
        - evaluates positions
        - identifies best moves
        - classifies moves
        - detects key moments

    python-chess (llm/chess_facts.py):
        - turns every move into a verified FACT SHEET

    Qwen:
        - writes natural coaching text from those facts only

    Safety net:
        every answer is validated against the facts. A wrong
        answer is rewritten once; if it is still wrong, a
        deterministic fact-based explanation is used, so the
        user never sees an incorrect explanation.
    """

    def __init__(
        self,
        model: str = MODEL_NAME,
        host: Optional[str] = None,
    ):
        self.model = model

        if host:
            self.client = ollama.Client(host=host)
        else:
            self.client = ollama.Client()

        self.stats = {
            "llm_ok": 0,
            "repaired": 0,
            "fallback": 0,
        }

    # --------------------------------------------------------
    # LOW LEVEL CHAT
    # --------------------------------------------------------

    def _chat(
        self,
        messages,
        max_tokens,
        schema=None,
        temperature=DEFAULT_TEMPERATURE,
    ):
        options = {
            "temperature": temperature,
            "top_p": DEFAULT_TOP_P,
            "top_k": DEFAULT_TOP_K,
            "min_p": DEFAULT_MIN_P,
            "repeat_penalty": DEFAULT_REPEAT_PENALTY,
            "seed": DEFAULT_SEED,
            "num_predict": max_tokens,
            "num_ctx": OLLAMA_CONTEXT_SIZE,
        }

        kwargs = {
            "model": self.model,
            "messages": messages,
            "options": options,
            # Keep Qwen loaded between requests.
            "keep_alive": "15m",
        }

        if schema is not None:
            kwargs["format"] = schema.model_json_schema()

        try:
            response = self.client.chat(think=False, **kwargs)

        except TypeError:
            # Older ollama-python without the `think` argument:
            # use Qwen3's soft switch instead.
            patched = [dict(m) for m in messages]
            patched[-1]["content"] += "\n/no_think"
            kwargs["messages"] = patched

            response = self.client.chat(**kwargs)

        content = response.message.content

        done_reason = getattr(response, "done_reason", None)

        if done_reason == "length":
            raise ValueError(
                "LLM output was cut off (num_predict too small)"
            )

        return content

    @staticmethod
    def _parse(model_class, content):
        """Parse JSON output, tolerating stray text around it."""

        content = THINK_RE.sub("", content or "").strip()

        try:
            return model_class.model_validate_json(content)

        except Exception:
            start = content.find("{")
            end = content.rfind("}")

            if start == -1 or end <= start:
                raise

            return model_class.model_validate_json(
                content[start:end + 1]
            )

    # --------------------------------------------------------
    # SINGLE ITEM (with validation, repair and fallback)
    # --------------------------------------------------------

    def _single(
        self,
        messages,
        facts,
        detailed,
        first_text=None,
    ):
        """
        Produce one validated explanation for one move.

        Order of attempts:
            1. `first_text` if supplied (from a batch response)
            2. a fresh single request
            3. one repair request per MAX_REPAIR_ATTEMPTS
            4. fact-based fallback
        """

        min_words = KEY_MIN_WORDS if detailed else SHORT_MIN_WORDS
        max_words = KEY_MAX_WORDS if detailed else SHORT_MAX_WORDS

        max_tokens = (
            KEY_TOKENS_PER_ITEM + KEY_TOKEN_OVERHEAD
            if detailed
            else SHORT_TOKENS_PER_ITEM + SHORT_TOKEN_OVERHEAD
        )

        def check(text):
            text = _clean_text(text)

            if detailed and text and "tip for future" not in text.lower():
                text = f"{text} {facts.tip}"

            return text, validate_explanation(
                text,
                facts,
                min_words=min_words,
                max_words=max_words,
            )

        text = None
        problems = ["no attempt"]

        attempts = 0

        if first_text is not None:
            text, problems = check(first_text)

        else:

            try:
                content = self._chat(
                    messages,
                    max_tokens=max_tokens,
                    schema=ShortMoveExplanation,
                )

                parsed = self._parse(ShortMoveExplanation, content)

                text, problems = check(parsed.explanation)

            except Exception as error:
                print(f"  [LLM] request failed: {error}")
                text, problems = None, ["request failed"]

        if not problems:
            self.stats["llm_ok"] += 1
            return text

        while attempts < MAX_REPAIR_ATTEMPTS:

            attempts += 1

            print(
                f"  [LLM] ply {facts.ply}: rewriting "
                f"({'; '.join(problems)})"
            )

            try:
                content = self._chat(
                    build_repair_messages(
                        messages,
                        text or "",
                        problems,
                    ),
                    max_tokens=max_tokens,
                    schema=ShortMoveExplanation,
                    temperature=0.1,
                )

                parsed = self._parse(ShortMoveExplanation, content)

                text, problems = check(parsed.explanation)

            except Exception as error:
                print(f"  [LLM] repair failed: {error}")
                continue

            if not problems:
                self.stats["repaired"] += 1
                return text

        print(
            f"  [LLM] ply {facts.ply}: using fact-based "
            f"explanation ({'; '.join(problems)})"
        )

        self.stats["fallback"] += 1

        return (
            facts.long_fallback
            if detailed
            else facts.short_fallback
        )

    # --------------------------------------------------------
    # SHORT EXPLANATIONS
    # --------------------------------------------------------

    def explain_move_short(self, move_data):
        facts = get_facts(move_data)

        messages = build_short_move_messages(move_data, facts)

        text = self._single(messages, facts, detailed=False)

        return ShortMoveExplanation(explanation=text)

    def _short_sub_batch(self, moves, facts_list):
        """
        Explain up to SHORT_SUB_BATCH_SIZE moves with one request.

        Returns a list of validated texts (same order as `moves`).
        """

        ids = list(range(1, len(moves) + 1))

        messages = build_short_batch_messages(
            moves,
            facts_list,
            ids,
        )

        texts = {}

        try:
            content = self._chat(
                messages,
                max_tokens=(
                    SHORT_TOKENS_PER_ITEM * len(moves)
                    + SHORT_TOKEN_OVERHEAD
                ),
                schema=BatchMoveExplanations,
            )

            parsed = self._parse(BatchMoveExplanations, content)

            for item in parsed.explanations:
                texts.setdefault(item.id, item.explanation)

        except Exception as error:
            print(f"  [LLM] batch request failed: {error}")

        results = []

        for local_id, move, facts in zip(ids, moves, facts_list):

            first = texts.get(local_id)

            cleaned = _clean_text(first) if first else None

            if cleaned and not validate_explanation(
                cleaned,
                facts,
                min_words=SHORT_MIN_WORDS,
                max_words=SHORT_MAX_WORDS,
            ):
                self.stats["llm_ok"] += 1
                results.append(cleaned)
                continue

            # Wrong or missing: handle this move on its own.
            messages_single = build_short_move_messages(move, facts)

            if cleaned:
                results.append(
                    self._single(
                        messages_single,
                        facts,
                        detailed=False,
                        first_text=cleaned,
                    )
                )
            else:
                results.append(
                    self._single(
                        messages_single,
                        facts,
                        detailed=False,
                    )
                )

        return results

    def explain_moves_short_batch(self, moves):
        if not moves:
            return []

        facts_list = [get_facts(move) for move in moves]

        output = []

        for start in range(0, len(moves), SHORT_SUB_BATCH_SIZE):

            chunk = moves[start:start + SHORT_SUB_BATCH_SIZE]
            chunk_facts = facts_list[start:start + SHORT_SUB_BATCH_SIZE]

            texts = self._short_sub_batch(chunk, chunk_facts)

            for offset, text in enumerate(texts):
                output.append(
                    BatchMoveExplanation(
                        id=start + offset + 1,
                        explanation=text,
                    )
                )

        print(
            f"  [LLM] batch done: {self.stats['llm_ok']} ok, "
            f"{self.stats['repaired']} rewritten, "
            f"{self.stats['fallback']} fact-based fallbacks "
            f"(running totals)"
        )

        return output

    # --------------------------------------------------------
    # KEY MOMENTS
    # --------------------------------------------------------

    def explain_key_moments_batch(self, key_moments):
        if not key_moments:
            return []

        results = []

        for start in range(
            0,
            len(key_moments),
            KEY_MOMENT_SUB_BATCH_SIZE,
        ):

            chunk = key_moments[start:start + KEY_MOMENT_SUB_BATCH_SIZE]

            if len(chunk) == 1:

                moment = chunk[0]

                facts = get_facts(moment, detailed=True)

                text = self._single(
                    build_key_moment_single_messages(moment, facts),
                    facts,
                    detailed=True,
                )

                results.append(
                    KeyMomentExplanation(
                        ply=moment["ply"],
                        explanation=text,
                    )
                )

                continue

            # Multi-moment requests (only if the batch size is raised).
            facts_list = [
                get_facts(moment, detailed=True)
                for moment in chunk
            ]

            texts = {}

            try:
                content = self._chat(
                    build_key_moment_batch_messages(chunk, facts_list),
                    max_tokens=(
                        KEY_TOKENS_PER_ITEM * len(chunk)
                        + KEY_TOKEN_OVERHEAD
                    ),
                    schema=BatchKeyMomentExplanations,
                )

                parsed = self._parse(
                    BatchKeyMomentExplanations,
                    content,
                )

                for item in parsed.explanations:
                    texts.setdefault(item.ply, item.explanation)

            except Exception as error:
                print(f"  [LLM] key-moment batch failed: {error}")

            for moment, facts in zip(chunk, facts_list):

                text = self._single(
                    build_key_moment_single_messages(moment, facts),
                    facts,
                    detailed=True,
                    first_text=texts.get(moment["ply"]),
                )

                results.append(
                    KeyMomentExplanation(
                        ply=moment["ply"],
                        explanation=text,
                    )
                )

        return results
