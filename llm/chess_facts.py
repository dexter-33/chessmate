"""
Verified chess facts for ChessMate's LLM explanations.

WHY THIS FILE EXISTS
--------------------
A local 8B model cannot reliably read a FEN string. Given only a FEN
it confuses pieces, invents captures and misjudges outcomes.

So we never ask Qwen to "look at the board". Instead python-chess
(which is always right) computes a FACT SHEET for every move:

    * which piece moved, from where, to where, what it captured
    * checks / checkmate / castling / promotion
    * which pieces are attacked / hanging before and after the move
    * what the engine's best reply and line actually do (material)
    * a plain-words assessment of the position before / after
    * what the engine's preferred alternative does

Qwen only has to turn those verified facts into natural coaching text.

After generation, `validate_explanation` checks the text against the
same facts (invented squares, wrong piece on a square, fake checkmate,
praise for a blunder ...). If the text can't be repaired, the caller
falls back to `fallback_short` / `fallback_long`, which are built
purely from facts and therefore can never be wrong.
"""

import re
from dataclasses import dataclass, field
from typing import List, Optional, Set

import chess


# ============================================================
# CONSTANTS
# ============================================================

PIECE_NAMES = {
    chess.PAWN: "pawn",
    chess.KNIGHT: "knight",
    chess.BISHOP: "bishop",
    chess.ROOK: "rook",
    chess.QUEEN: "queen",
    chess.KING: "king",
}

PIECE_VALUES = {
    chess.PAWN: 1,
    chess.KNIGHT: 3,
    chess.BISHOP: 3,
    chess.ROOK: 5,
    chess.QUEEN: 9,
    chess.KING: 0,
}

SIDE = {chess.WHITE: "White", chess.BLACK: "Black"}

POSITIVE_CLASSES = {
    "Brilliant", "Great", "Best", "Excellent",
    "Good", "Book", "Forced",
}

NEGATIVE_CLASSES = {
    "Inaccuracy", "Mistake", "Miss", "Blunder",
}

CLASSIFICATION_MEANING = {
    "Brilliant": "an excellent, hard-to-find move (often a sound sacrifice)",
    "Great": "a very precise move that keeps or wins an advantage",
    "Best": "the engine's top choice",
    "Excellent": "almost as good as the best move",
    "Good": "a reasonable move, slightly weaker than the best",
    "Book": "a standard opening move",
    "Forced": "the only legal move",
    "Inaccuracy": "slightly weaker than the best move",
    "Mistake": "clearly worse than the best move",
    "Miss": "missed a much stronger opportunity (e.g. a forced mate or big gain)",
    "Blunder": "a serious error that throws away a lot",
}

HOME_SQUARES = {
    chess.WHITE: {
        chess.KNIGHT: {chess.B1, chess.G1},
        chess.BISHOP: {chess.C1, chess.F1},
    },
    chess.BLACK: {
        chess.KNIGHT: {chess.B8, chess.G8},
        chess.BISHOP: {chess.C8, chess.F8},
    },
}

CENTER_SQUARES = {chess.D4, chess.E4, chess.D5, chess.E5}

SQUARE_RE = re.compile(r"[a-h][1-8](?![0-9a-z])")


# ============================================================
# DATA CLASS
# ============================================================

@dataclass
class MoveFacts:
    """Everything the LLM and the validator need for one move."""

    ply: object = None
    san: str = ""
    classification: str = ""
    player: str = ""

    # Text given to the LLM.
    sheet: str = ""

    # Positions that actually occur in the facts (validator).
    boards: List[chess.Board] = field(default_factory=list)

    # Squares that appear anywhere in the sheet (validator).
    allowed_squares: Set[str] = field(default_factory=set)

    # Move properties (validator).
    is_check: bool = False
    is_checkmate: bool = False
    is_castling: bool = False
    is_promotion: bool = False
    mate_in_facts: bool = False
    check_in_facts: bool = False
    castling_in_facts: bool = False
    promotion_in_facts: bool = False

    # Deterministic, always-correct text.
    short_fallback: str = ""
    long_fallback: str = ""

    # Fact-based coaching tip (always relevant to the move).
    tip: str = ""

    # True when board facts could not be built.
    degraded: bool = False


# ============================================================
# LOW LEVEL HELPERS
# ============================================================

def _piece_label(piece):
    return f"{SIDE[piece.color]} {PIECE_NAMES[piece.piece_type]}"


def _piece_at_label(board, square):
    piece = board.piece_at(square)

    if piece is None:
        return chess.square_name(square)

    return (
        f"{_piece_label(piece)} on "
        f"{chess.square_name(square)}"
    )


def _material(board, color):
    total = 0

    for piece_type, value in PIECE_VALUES.items():
        total += (
            len(board.pieces(piece_type, color)) * value
        )

    return total


def _effective_attackers(board, color, square):
    """
    Pieces of `color` that can really capture on `square`
    (ignores pieces that are absolutely pinned away from it,
    and kings that would capture into a defended square).
    """

    result = []

    target = board.piece_at(square)
    target_color = (
        target.color if target is not None else not color
    )

    for attacker_square in board.attackers(color, square):

        if square not in board.pin(color, attacker_square):
            continue

        attacker = board.piece_at(attacker_square)

        if attacker is None:
            continue

        if attacker.piece_type == chess.KING:

            if target is not None and target_color != color:

                defenders = board.attackers(
                    target_color,
                    square
                )

                if len(defenders) > 0:
                    continue

        result.append(attacker_square)

    return result


def _en_prise(board, color):
    """
    Non-king pieces of `color` that the opponent can win:
    attacked and (undefended OR attacked by a cheaper piece).

    Returns {square: {"reason": str, "attacker": square}}
    """

    opponent = not color
    found = {}

    for square, piece in board.piece_map().items():

        if piece.color != color:
            continue

        if piece.piece_type == chess.KING:
            continue

        attackers = _effective_attackers(
            board,
            opponent,
            square
        )

        if not attackers:
            continue

        def attacker_value(sq):
            attacker = board.piece_at(sq)

            if attacker.piece_type == chess.KING:
                return 100

            return PIECE_VALUES[attacker.piece_type]

        cheapest = min(attackers, key=attacker_value)

        defenders = _effective_attackers(
            board,
            color,
            square
        )

        value = PIECE_VALUES[piece.piece_type]

        if not defenders:
            reason = "undefended"

        elif attacker_value(cheapest) < value:
            reason = "attacked by a cheaper piece"

        else:
            continue

        found[square] = {
            "reason": reason,
            "attacker": cheapest,
        }

    return found


def _describe_en_prise(board, square, info):
    attacker = board.piece_at(info["attacker"])

    return (
        f"{_piece_at_label(board, square)} "
        f"({info['reason']}; "
        f"can be taken by the {_piece_label(attacker)} "
        f"on {chess.square_name(info['attacker'])})"
    )


def describe_move(board, move):
    """
    Plain-words, always-correct description of a move.
    `board` is the position BEFORE the move.
    """

    piece = board.piece_at(move.from_square)

    if piece is None:
        return move.uci()

    side = SIDE[piece.color]
    name = PIECE_NAMES[piece.piece_type]

    from_name = chess.square_name(move.from_square)
    to_name = chess.square_name(move.to_square)

    if board.is_castling(move):

        if board.is_kingside_castling(move):
            text = f"{side} castles kingside"
        else:
            text = f"{side} castles queenside"

    else:

        text = (
            f"{side} {name} from {from_name} to {to_name}"
        )

        if board.is_en_passant(move):

            text += (
                ", capturing a pawn en passant"
            )

        elif board.is_capture(move):

            victim = board.piece_at(move.to_square)

            if victim is not None:
                text += (
                    f", capturing the "
                    f"{_piece_label(victim)} on {to_name}"
                )

        if move.promotion:
            text += (
                f", promoting to a "
                f"{PIECE_NAMES[move.promotion]}"
            )

    after = board.copy()
    after.push(move)

    if after.is_checkmate():
        text += ", delivering checkmate"

    elif after.is_check():
        text += ", giving check"

    return text


def _eval_words(evaluation, mover):
    """Mover-perspective evaluation in plain words."""

    side = SIDE[mover]
    other = SIDE[not mover]

    if not isinstance(evaluation, dict):
        return "unknown"

    if evaluation.get("type") == "mate":

        value = evaluation.get("value")

        if value is None:
            return "unclear"

        if value > 0:
            return f"{side} has a forced checkmate in {value}"

        if value < 0:
            return (
                f"{side} is getting checkmated "
                f"in {abs(value)}"
            )

        return "checkmate"

    cp = evaluation.get("value")

    if cp is None:
        return "unclear"

    if cp >= 600:
        return f"{side} is completely winning"

    if cp >= 300:
        return f"{side} is clearly winning"

    if cp >= 120:
        return f"{side} is clearly better"

    if cp >= 40:
        return f"{side} is slightly better"

    if cp > -40:
        return "the position is roughly equal"

    if cp > -120:
        return f"{other} is slightly better"

    if cp > -300:
        return f"{other} is clearly better"

    if cp > -600:
        return f"{other} is clearly winning"

    return f"{other} is completely winning"


def _eval_cp(evaluation):
    if not isinstance(evaluation, dict):
        return None

    if evaluation.get("type") != "cp":
        return None

    return evaluation.get("value")


# ============================================================
# FACT GATHERING
# ============================================================

def _moved_piece_facts(board, move, after):
    """Facts about the moved piece and its immediate effect."""

    positives = []
    negatives = []
    neutral = []

    mover = board.turn
    opponent = not mover

    piece = board.piece_at(move.from_square)

    if piece is None:
        return positives, negatives, neutral

    name = PIECE_NAMES[piece.piece_type]
    to_name = chess.square_name(move.to_square)
    from_name = chess.square_name(move.from_square)

    # ----- castling ---------------------------------------
    if board.is_castling(move):

        wing = (
            "kingside"
            if board.is_kingside_castling(move)
            else "queenside"
        )

        positives.append(
            f"castles {wing}: the king goes to safety "
            f"and the rook comes into play"
        )

    # ----- captures ---------------------------------------
    if board.is_capture(move):

        if board.is_en_passant(move):
            victim_type = chess.PAWN
            victim_text = "a pawn (en passant)"
        else:
            victim = board.piece_at(move.to_square)
            victim_type = victim.piece_type
            victim_text = (
                f"the {_piece_label(victim)} on {to_name}"
            )

        victim_value = PIECE_VALUES[victim_type]
        mover_value = PIECE_VALUES[piece.piece_type]

        recapturers = _effective_attackers(
            after,
            opponent,
            move.to_square
        )

        defenders = _effective_attackers(
            after,
            mover,
            move.to_square
        )

        def _val(sq):
            p_ = after.piece_at(sq)
            return (
                100 if p_.piece_type == chess.KING
                else PIECE_VALUES[p_.piece_type]
            )

        if not recapturers:
            positives.append(
                f"captures {victim_text} and the "
                f"capturing {name} cannot be recaptured"
            )

        else:

            cheapest = min(_val(sq) for sq in recapturers)

            recapturer = after.piece_at(
                min(recapturers, key=_val)
            )

            loses_piece = (
                victim_value < mover_value
                and (not defenders or cheapest < mover_value)
            )

            if loses_piece:
                negatives.append(
                    f"captures {victim_text}, but the "
                    f"capturing {name} can then be taken by "
                    f"the {_piece_label(recapturer)} "
                    f"(a {name} is worth more than a "
                    f"{PIECE_NAMES[victim_type]})"
                )

            elif victim_value >= mover_value:
                positives.append(
                    f"captures {victim_text}; the {name} "
                    f"can be recaptured, so it is a trade "
                    f"of equal or better value"
                )

            else:
                positives.append(
                    f"captures {victim_text} (the {name} "
                    f"is defended, so a trade may follow)"
                )

    # ----- promotion --------------------------------------
    if move.promotion:
        positives.append(
            f"promotes the pawn to a "
            f"{PIECE_NAMES[move.promotion]}"
        )

    # ----- check / mate -----------------------------------
    if after.is_checkmate():
        positives.append("delivers checkmate")

    elif after.is_check():

        checkers = [
            chess.square_name(sq)
            for sq in after.checkers()
        ]

        if (
            len(checkers) == 1
            and checkers[0] == to_name
        ):
            positives.append(
                f"gives check with the {name}"
            )
        else:
            positives.append(
                "gives check (discovered by "
                "moving a piece out of the way)"
            )

    # Checkmate ends the game: nothing else is worth saying.
    if after.is_checkmate():
        return positives, negatives, neutral

    # ----- escaping check ---------------------------------
    if board.is_check():

        if piece.piece_type == chess.KING:
            neutral.append("gets the king out of check")

        elif board.is_capture(move):
            neutral.append(
                "deals with the check on the king by capturing "
                "the checking piece"
            )

        else:
            neutral.append("blocks the check on the king")

    # ----- own pieces: threats before / after -------------
    own_before = _en_prise(board, mover)
    own_after = _en_prise(after, mover)

    saved = []

    for square, info in own_before.items():

        if square == move.from_square:

            if move.to_square not in own_after:
                saved.append(
                    _piece_at_label(board, square)
                    + " (moved away to safety)"
                )

            continue

        if square not in own_after:
            saved.append(
                _piece_at_label(board, square)
            )

    if saved:
        positives.append(
            "deals with an existing threat against "
            + "; ".join(saved)
        )

    ignored = [
        _describe_en_prise(after, sq, info)
        for sq, info in own_after.items()
        if sq in own_before
        and sq != move.from_square
    ]

    if ignored:
        negatives.append(
            "does not deal with an existing threat: "
            + "; ".join(ignored)
        )

    newly_hanging = [
        _describe_en_prise(after, sq, info)
        for sq, info in own_after.items()
        if sq not in own_before
        and sq != move.to_square
    ]

    if newly_hanging:
        negatives.append(
            "leaves a piece en prise: "
            + "; ".join(newly_hanging)
        )

    if move.to_square in own_after:

        info = own_after[move.to_square]

        text = (
            f"lands the {name} on a square where it "
            f"can be captured ({info['reason']}; by the "
            f"{_piece_label(after.piece_at(info['attacker']))} "
            f"on {chess.square_name(info['attacker'])})"
        )

        if board.is_capture(move):
            neutral.append(text)
        else:
            negatives.append(text)

    # ----- enemy pieces: threats created ------------------
    enemy_before = _en_prise(board, opponent)
    enemy_after = _en_prise(after, opponent)

    new_threats = []

    for square, info in enemy_after.items():

        if square in enemy_before:
            continue

        attacker = after.piece_at(info["attacker"])

        new_threats.append(
            f"{_piece_at_label(after, square)} "
            f"({info['reason']}) is now attacked by the "
            f"{_piece_label(attacker)} on "
            f"{chess.square_name(info['attacker'])}"
        )

    if new_threats:

        text = "creates a threat: " + "; ".join(new_threats)

        if (
            len(new_threats) >= 2
            and all(
                info["attacker"] == move.to_square
                for sq, info in enemy_after.items()
                if sq not in enemy_before
            )
        ):
            text = (
                f"forks two pieces with the {name}: "
                + "; ".join(new_threats)
            )

        positives.append(text)

    # ----- new pins ---------------------------------------
    pins = []

    for square, victim in after.piece_map().items():

        if victim.color != opponent:
            continue

        if victim.piece_type == chess.KING:
            continue

        if (
            after.is_pinned(opponent, square)
            and not board.is_pinned(opponent, square)
        ):
            pins.append(
                f"pins the {_piece_at_label(after, square)} "
                f"against its king"
            )

    if pins:
        positives.append("; ".join(pins))

    # ----- what the moved piece now eyes ------------------
    if (
        piece.piece_type != chess.KING
        and not after.is_checkmate()
    ):

        old_attacks = board.attacks(move.from_square)
        new_attacks = after.attacks(move.to_square)

        eyed = []

        for sq in new_attacks:

            target = after.piece_at(sq)

            if (
                target is None
                or target.color != opponent
                or target.piece_type == chess.KING
                or sq in old_attacks
                or sq in enemy_after
            ):
                continue

            eyed.append(
                (PIECE_VALUES[target.piece_type], sq)
            )

        eyed.sort(reverse=True)

        if eyed:
            positives.append(
                "attacks "
                + ", ".join(
                    _piece_at_label(after, sq)
                    + " (defended)"
                    for _, sq in eyed[:3]
                )
            )

        new_center = [
            chess.square_name(sq)
            for sq in CENTER_SQUARES
            if sq in new_attacks
            and sq not in old_attacks
            and not (
                after.piece_at(sq) is not None
                and after.piece_at(sq).color == opponent
            )
        ]

        if new_center:
            positives.append(
                f"controls the central "
                f"square(s) {', '.join(sorted(new_center))}"
            )

    return positives, negatives, neutral


def _positional_facts(board, move, after, phase, ply):
    """Strategic facts that are cheap to verify."""

    positives = []
    negatives = []

    mover = board.turn
    piece = board.piece_at(move.from_square)

    if piece is None:
        return positives, negatives

    name = PIECE_NAMES[piece.piece_type]
    from_name = chess.square_name(move.from_square)
    to_name = chess.square_name(move.to_square)

    if after.is_checkmate():
        return positives, negatives

    early = phase == "opening" or (ply or 99) <= 24

    # ----- development ------------------------------------
    homes = HOME_SQUARES[mover].get(piece.piece_type, set())

    if (
        piece.piece_type in (chess.KNIGHT, chess.BISHOP)
        and move.from_square in homes
        and not board.is_capture(move)
        and early
    ):
        positives.append(
            f"develops the {name} from its starting "
            f"square {from_name}"
        )

    # ----- early queen ------------------------------------
    if piece.piece_type == chess.QUEEN and early:

        undeveloped = 0

        for piece_type in (chess.KNIGHT, chess.BISHOP):
            for square in HOME_SQUARES[mover][piece_type]:

                p = board.piece_at(square)

                if (
                    p is not None
                    and p.color == mover
                    and p.piece_type == piece_type
                ):
                    undeveloped += 1

        if undeveloped >= 2 and not board.is_capture(move):
            negatives.append(
                f"moves the queen early while {undeveloped} "
                f"minor pieces are still on their starting "
                f"squares"
            )

    # ----- centre pawns -----------------------------------
    if (
        piece.piece_type == chess.PAWN
        and move.to_square in CENTER_SQUARES
        and not board.is_capture(move)
    ):
        positives.append(
            f"puts a pawn on the central square {to_name}"
        )

    # ----- king move losing castling rights ---------------
    if (
        piece.piece_type == chess.KING
        and not board.is_castling(move)
        and board.has_castling_rights(mover)
        and not after.has_castling_rights(mover)
    ):
        negatives.append(
            f"moves the king, so {SIDE[mover]} can no "
            f"longer castle"
        )

    # ----- rook moves that lose castling rights -----------
    elif (
        piece.piece_type == chess.ROOK
        and board.has_castling_rights(mover)
        and not after.has_castling_rights(mover)
    ):
        negatives.append(
            f"gives up some castling rights by moving the rook"
        )

    # ----- pawns in front of a castled king ---------------
    if (
        piece.piece_type == chess.PAWN
        and not board.is_capture(move)
        and not board.has_castling_rights(mover)
    ):

        king_square = board.king(mover)
        back_rank = 0 if mover == chess.WHITE else 7

        if (
            king_square is not None
            and chess.square_rank(king_square) == back_rank
            and chess.square_file(king_square) in (0, 1, 6, 7)
            and abs(
                chess.square_file(king_square)
                - chess.square_file(move.from_square)
            ) <= 1
            and chess.square_rank(move.from_square)
            == (1 if mover == chess.WHITE else 6)
        ):
            negatives.append(
                f"removes part of the pawn cover in front of "
                f"the king by moving the pawn from {from_name}"
            )

    # ----- rook on open / half-open file ------------------
    if piece.piece_type == chess.ROOK and not board.is_capture(move):

        file_index = chess.square_file(move.to_square)

        own_pawns = [
            sq for sq in after.pieces(chess.PAWN, mover)
            if chess.square_file(sq) == file_index
        ]

        enemy_pawns = [
            sq for sq in after.pieces(chess.PAWN, not mover)
            if chess.square_file(sq) == file_index
        ]

        file_name = chess.FILE_NAMES[file_index]

        if not own_pawns and not enemy_pawns:
            positives.append(
                f"places the rook on the open {file_name}-file"
            )

        elif not own_pawns:
            positives.append(
                f"places the rook on the half-open "
                f"{file_name}-file (no own pawn on it)"
            )

    # ----- doubled pawns ----------------------------------
    if piece.piece_type == chess.PAWN and board.is_capture(move):

        file_index = chess.square_file(move.to_square)

        count = sum(
            1
            for sq in after.pieces(chess.PAWN, mover)
            if chess.square_file(sq) == file_index
        )

        if count >= 2:
            negatives.append(
                f"creates doubled pawns on the "
                f"{chess.FILE_NAMES[file_index]}-file"
            )

    # ----- retreat ----------------------------------------
    if (
        piece.piece_type
        in (chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN)
        and not board.is_capture(move)
    ):

        from_rank = chess.square_rank(move.from_square)
        to_rank = chess.square_rank(move.to_square)

        backwards = (
            to_rank < from_rank
            if mover == chess.WHITE
            else to_rank > from_rank
        )

        if backwards:

            before_mobility = len(
                board.attacks(move.from_square)
            )

            after_mobility = len(
                after.attacks(move.to_square)
            )

            positives_or_neutral = (
                f"retreats the {name} (it controls "
                f"{after_mobility} squares instead of "
                f"{before_mobility})"
            )

            if after_mobility < before_mobility:
                negatives.append(positives_or_neutral)

    # ----- activity ---------------------------------------
    if (
        piece.piece_type
        in (chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN)
        and not board.is_capture(move)
    ):

        before_mobility = len(board.attacks(move.from_square))
        after_mobility = len(after.attacks(move.to_square))

        if after_mobility >= before_mobility + 4:
            positives.append(
                f"makes the {name} much more active "
                f"(it controls {after_mobility} squares "
                f"instead of {before_mobility})"
            )

        elif after_mobility + 4 <= before_mobility:
            negatives.append(
                f"makes the {name} much less active "
                f"(it controls {after_mobility} squares "
                f"instead of {before_mobility})"
            )

    return positives, negatives


def _list_pieces(names):
    counts = {}

    for name in names:
        counts[name] = counts.get(name, 0) + 1

    parts = []

    for name, count in counts.items():
        parts.append(
            f"a {name}" if count == 1 else f"{count} {name}s"
        )

    return " and ".join(parts)


def _line_facts(board, move, pv_uci, mover, min_len=5, max_len=8):
    """
    Describe the engine line that starts with the played move.

    Returns (lines, summary, phrase, delta, boards).
    """

    lines = []
    boards = []

    line_board = board.copy()

    base_balance = (
        _material(line_board, mover)
        - _material(line_board, not mover)
    )

    losses = {chess.WHITE: [], chess.BLACK: []}

    moves = [move]

    for uci in pv_uci or []:
        moves.append(chess.Move.from_uci(uci))

    for index, line_move in enumerate(moves[:max_len]):

        if line_move not in line_board.legal_moves:
            break

        before_line = line_board.copy()

        description = describe_move(
            line_board,
            line_move
        )

        san = line_board.san(line_move)

        victim = None

        if line_board.is_en_passant(line_move):
            victim = (not line_board.turn, chess.PAWN)

        elif line_board.is_capture(line_move):
            target = line_board.piece_at(line_move.to_square)

            if target is not None:
                victim = (target.color, target.piece_type)

        if victim is not None:
            losses[victim[0]].append(PIECE_NAMES[victim[1]])

        line_board.push(line_move)
        boards.append(line_board.copy())

        # Tactical consequences of this line move.
        if index >= 1:

            try:
                pos, _, _ = _moved_piece_facts(
                    before_line,
                    line_move,
                    line_board
                )
            except Exception:
                pos = []

            tactics = [
                item for item in pos
                if item.startswith(("creates a threat", "forks"))
                or item.startswith("pins ")
            ]

            if tactics:
                description += " [" + tactics[0] + "]"

        lines.append(
            f"{index + 1}. {san} - {description}"
        )

        if index + 1 >= min_len and victim is None:
            break

    final_balance = (
        _material(line_board, mover)
        - _material(line_board, not mover)
    )

    delta = final_balance - base_balance

    lost = losses[mover]
    won = losses[not mover]

    if lost and won:
        phrase = (
            f"{SIDE[mover]} loses {_list_pieces(lost)} and "
            f"wins {_list_pieces(won)}"
        )

    elif lost:
        phrase = (
            f"{SIDE[mover]} loses {_list_pieces(lost)} "
            f"without winning anything back"
        )

    elif won:
        phrase = (
            f"{SIDE[mover]} wins {_list_pieces(won)} "
            f"without losing anything"
        )

    else:
        phrase = "no pieces are captured"

    if delta > 0:
        net = (
            f"{SIDE[mover]} ends {delta} point(s) of "
            f"material up"
        )

    elif delta < 0:
        net = (
            f"{SIDE[mover]} ends {abs(delta)} point(s) of "
            f"material down"
        )

    else:
        net = "material stays level"

    summary = f"{phrase}; {net}"

    return lines, summary, phrase, delta, boards


# ============================================================
# MAIN ENTRY POINT
# ============================================================

def _phase(board, ply):
    """Rough phase; the stored game_phase ignores the ply."""

    queens = len(board.pieces(chess.QUEEN, chess.WHITE)) + len(
        board.pieces(chess.QUEEN, chess.BLACK)
    )

    total = _material(board, chess.WHITE) + _material(
        board, chess.BLACK
    )

    if (ply or 99) <= 20 and total >= 60:
        return "opening"

    non_pawn = 0

    for color in (chess.WHITE, chess.BLACK):
        for piece_type in (
            chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN
        ):
            non_pawn += (
                len(board.pieces(piece_type, color))
                * PIECE_VALUES[piece_type]
            )

    if queens == 0 and non_pawn <= 20:
        return "endgame"

    if non_pawn <= 12:
        return "endgame"

    return "middlegame"


def _parse_san_from_notation(notation):
    if not notation:
        return ""

    return re.sub(
        r"^\s*\d+\.(\.\.)?\s*",
        "",
        str(notation)
    ).strip()


def build_move_facts(move_data, detailed=False):
    """
    Build a MoveFacts object from one move dictionary
    (as produced by game_analyzer.py).
    """

    facts = MoveFacts()

    facts.ply = move_data.get("ply")
    facts.classification = str(
        move_data.get("classification") or ""
    )
    facts.player = str(move_data.get("player") or "")

    san = (
        move_data.get("played_move")
        or _parse_san_from_notation(
            move_data.get("notation")
        )
    )

    facts.san = san or ""

    fen = (
        move_data.get("fen_before")
        or move_data.get("position_before")
    )

    try:

        board = chess.Board(fen)

        uci = move_data.get("played_move_uci")

        if uci:
            move = chess.Move.from_uci(uci)
        else:
            move = board.parse_san(san)

        if move not in board.legal_moves:
            raise ValueError("illegal move for supplied FEN")

    except Exception:

        facts.degraded = True

        facts.sheet = (
            f"PLAYED MOVE: {facts.san}\n"
            f"CLASSIFICATION: {facts.classification}\n"
            f"(Board facts are unavailable. Say only "
            f"something general and do not mention any "
            f"square.)"
        )

        facts.short_fallback = _generic_short(facts)
        facts.long_fallback = _generic_short(facts)

        return facts

    mover = board.turn
    opponent = not mover

    facts.player = SIDE[mover]

    after = board.copy()
    after.push(move)

    facts.boards = [board, after]

    facts.is_check = board.gives_check(move)
    facts.is_checkmate = after.is_checkmate()
    facts.is_castling = board.is_castling(move)
    facts.is_promotion = move.promotion is not None

    facts.san = board.san(move)

    ply = move_data.get("ply")
    phase = _phase(board, ply)

    # ----- gather facts about the played move ------------
    positives, negatives, neutral = _moved_piece_facts(
        board,
        move,
        after
    )

    pos2, neg2 = _positional_facts(
        board,
        move,
        after,
        phase,
        ply
    )

    positives += pos2
    negatives += neg2

    minor = ("attacks ", "controls ")

    positives = (
        [p for p in positives if not p.startswith(minor)]
        + [p for p in positives if p.startswith(minor)]
    )

    # ----- engine line -----------------------------------
    pv = move_data.get("principal_variation") or []

    try:
        line, line_summary, line_phrase, delta, line_boards = (
            _line_facts(board, move, pv, mover)
        )
    except Exception:
        line, line_summary, line_phrase, delta, line_boards = (
            [], "", "", 0, []
        )

    facts.boards += line_boards

    # ----- best alternative ------------------------------
    best_uci = move_data.get("best_move_uci")
    best_san = move_data.get("best_move")

    best_description = None
    best_positives = []
    best_move_obj = None

    played_is_best = False

    if best_uci:

        try:

            best_move_obj = chess.Move.from_uci(best_uci)

            if best_move_obj not in board.legal_moves:
                best_move_obj = None

        except Exception:
            best_move_obj = None

    if best_move_obj is not None:

        played_is_best = best_move_obj == move

        if not played_is_best:

            best_after = board.copy()
            best_after.push(best_move_obj)

            facts.boards.append(best_after)

            best_description = describe_move(
                board,
                best_move_obj
            )

            best_san = board.san(best_move_obj)

            bp, bn, _ = _moved_piece_facts(
                board,
                best_move_obj,
                best_after
            )

            bp2, _ = _positional_facts(
                board,
                best_move_obj,
                best_after,
                phase,
                ply
            )

            best_positives = bp + bp2

    # ----- evaluation words ------------------------------
    eval_before = move_data.get("evaluation_before")
    eval_after = move_data.get("evaluation_after")

    words_before = _eval_words(eval_before, mover)
    words_after = _eval_words(eval_after, mover)

    cp_before = _eval_cp(eval_before)
    cp_after = _eval_cp(eval_after)

    mate_after = (
        isinstance(eval_after, dict)
        and eval_after.get("type") == "mate"
    )

    # ----- other equally good moves ----------------------
    equal_alternatives = []

    candidates = move_data.get("candidate_moves") or []

    if candidates:

        top_cp = _eval_cp(candidates[0].get("evaluation"))

        for candidate in candidates[1:]:

            cand_cp = _eval_cp(candidate.get("evaluation"))

            if (
                top_cp is not None
                and cand_cp is not None
                and top_cp - cand_cp <= 40
                and candidate.get("move") != facts.san
            ):
                equal_alternatives.append(
                    candidate.get("move")
                )

    # ----- classification-specific negatives -------------
    class_name = facts.classification

    if (
        class_name in NEGATIVE_CLASSES
        and mate_after
        and eval_after.get("value") is not None
        and eval_after["value"] < 0
    ):
        negatives.append(
            f"allows a forced checkmate for {SIDE[opponent]}"
        )

    line_negative = None

    if (
        class_name in NEGATIVE_CLASSES
        and delta <= -2
        and line_phrase
    ):
        line_negative = (
            f"in the engine's line {line_phrase}"
        )

    # ----- build the fact sheet --------------------------
    lines = []

    lines.append(
        f"SIDE TO MOVE: {SIDE[mover]}"
    )

    lines.append(
        f"PLAYED MOVE: {facts.san} = "
        f"{describe_move(board, move)}"
    )

    lines.append(
        f"RATING: {class_name} - "
        f"{CLASSIFICATION_MEANING.get(class_name, '')}"
    )

    lines.append(
        f"GAME PHASE: {phase or 'unknown'}"
    )

    lines.append("")
    lines.append("ASSESSMENT (from the engine, in words):")
    lines.append(
        f"- Before the move: {words_before}."
    )
    lines.append(
        f"- After the played move: {words_after}."
    )

    if best_description is not None:
        lines.append(
            f"- Had the best move been played the position "
            f"would have stayed: {words_before}."
        )

    lines.append("")
    lines.append("VERIFIED FACTS ABOUT THE PLAYED MOVE:")

    all_move_facts = positives + neutral + negatives

    if all_move_facts:
        for item in all_move_facts:
            lines.append(f"- {item}")
    else:
        lines.append(
            "- (nothing tactical happens: no capture, no "
            "threat is created)"
        )

    if equal_alternatives and class_name in POSITIVE_CLASSES:
        lines.append(
            "- other moves were about as good "
            f"({', '.join(equal_alternatives)}), so do not "
            "call this the only good move"
        )

    if class_name == "Forced":
        lines.append(
            "- it is the only legal move"
        )

    show_line = bool(line) and (
        detailed
        or class_name in NEGATIVE_CLASSES
        or delta != 0
    )

    if show_line:
        lines.append("")
        lines.append(
            "ENGINE LINE (starts with the played move):"
        )

        for item in line:
            lines.append(f"  {item}")

        lines.append(f"  RESULT OF LINE: {line_summary}")

    if best_description is not None:

        lines.append("")

        if class_name in NEGATIVE_CLASSES:
            lines.append(
                f"BETTER MOVE: {best_san} = {best_description}"
            )
        else:
            lines.append(
                f"ENGINE'S TOP CHOICE (reference only, the "
                f"played move is still fine): {best_san} = "
                f"{best_description}"
            )

        if best_positives:
            for item in best_positives:
                lines.append(f"- {item}")
        else:
            lines.append(
                "- (no immediate tactic; it is simply "
                "a sounder move)"
            )

    sheet = "\n".join(lines)

    # ----- optional piece list for detailed explanations -
    if detailed:

        lines.append("")
        lines.append("PIECES BEFORE THE MOVE:")

        for color in (chess.WHITE, chess.BLACK):

            parts = []

            for piece_type in (
                chess.KING, chess.QUEEN, chess.ROOK,
                chess.BISHOP, chess.KNIGHT, chess.PAWN,
            ):

                squares = sorted(
                    board.pieces(piece_type, color)
                )

                if not squares:
                    continue

                names = ", ".join(
                    chess.square_name(sq) for sq in squares
                )

                parts.append(
                    f"{PIECE_NAMES[piece_type]} {names}"
                )

            lines.append(
                f"{SIDE[color]}: " + "; ".join(parts)
            )

        sheet = "\n".join(lines)

    facts.sheet = sheet

    facts.allowed_squares = set(
        SQUARE_RE.findall(sheet)
    )

    lowered = sheet.lower()

    facts.mate_in_facts = bool(
        re.search(r"\bcheckmate\b|\bmate\b", lowered)
    )

    facts.check_in_facts = bool(
        re.search(
            r"giving check|gives check|in check|"
            r"checkmate|discovered",
            lowered
        )
    )

    facts.castling_in_facts = "castl" in lowered
    facts.promotion_in_facts = "promot" in lowered

    # ----- coaching tip ----------------------------------
    facts.tip = _choose_tip(
        class_name,
        positives,
        negatives,
        best_positives,
        played_is_best,
    )

    # ----- deterministic fallbacks -----------------------
    facts.short_fallback = _fallback_short(
        facts,
        positives,
        negatives,
        neutral,
        best_san,
        best_positives,
        played_is_best,
        words_after,
        line_negative,
    )

    facts.long_fallback = _fallback_long(
        facts,
        positives,
        negatives,
        neutral,
        best_san,
        best_description,
        best_positives,
        played_is_best,
        words_before,
        words_after,
        line_negative,
    )

    return facts


# ============================================================
# COACHING TIP
# ============================================================

def _choose_tip(
    class_name,
    positives,
    negatives,
    best_positives,
    played_is_best,
):

    joined_neg = " ".join(negatives)

    if class_name in NEGATIVE_CLASSES:

        if "does not deal with an existing threat" in joined_neg:
            return (
                "Tip for future: before choosing a move, ask "
                "what the opponent's last move attacks and "
                "whether one of your pieces is now in danger."
            )

        if (
            "can be captured" in joined_neg
            or "can then be taken" in joined_neg
            or "en prise" in joined_neg
        ):
            return (
                "Tip for future: before you play a move, check "
                "whether the piece you move, or any piece it was "
                "protecting, can be captured afterwards."
            )

        if "queen early" in joined_neg:
            return (
                "Tip for future: develop your knights and "
                "bishops before moving the queen out, so it "
                "cannot be chased around."
            )

        if "castle" in joined_neg:
            return (
                "Tip for future: castle before moving the king "
                "or rooks, so you keep the safest option for "
                "your king."
            )

        if any(
            item.startswith(("captures", "gives check", "creates a threat", "forks"))
            for item in best_positives
        ):
            return (
                "Tip for future: before you commit, list every "
                "check, capture and threat for both sides; the "
                "strongest move is often among them."
            )

        return (
            "Tip for future: after choosing a move, look at the "
            "opponent's most forcing replies (checks, captures, "
            "threats) before you play it."
        )

    joined_pos = " ".join(positives)

    if "develops" in joined_pos:
        return (
            "Tip for future: in the opening, bring minor pieces "
            "off their starting squares toward the center "
            "before starting other plans."
        )

    if "castles" in joined_pos:
        return (
            "Tip for future: castling early gets your king "
            "safe and brings a rook toward the action."
        )

    if "creates a threat" in joined_pos or "forks" in joined_pos:
        return (
            "Tip for future: moves that attack something "
            "force the opponent to react; look for them "
            "whenever the target is undefended."
        )

    if "captures" in joined_pos:
        return (
            "Tip for future: before capturing, check whether "
            "the capturing piece is safe afterwards, as here."
        )

    return (
        "Tip for future: after each move, check what your "
        "opponent threatens before choosing your reply."
    )


# ============================================================
# FALLBACK TEXT (always correct)
# ============================================================

def _generic_short(facts):

    if facts.classification in NEGATIVE_CLASSES:
        return (
            "This move gives up part of the advantage "
            "compared with the engine's preferred option."
        )

    if facts.classification:
        return (
            f"The engine rates this move as "
            f"{facts.classification.lower()}."
        )

    return "No detailed explanation is available for this move."


QUIET_MOVE_TEXT = (
    "A quiet move: it makes no capture or threat and does "
    "not leave a piece en prise."
)


def _first_sentence_case(text):
    return text[:1].upper() + text[1:] if text else text


def _fallback_short(
    facts,
    positives,
    negatives,
    neutral,
    best_san,
    best_positives,
    played_is_best,
    words_after,
    line_negative,
):

    if facts.classification in NEGATIVE_CLASSES:

        problem = (
            negatives[0]
            if negatives
            else line_negative
            or (
                f"the position afterwards is worse: "
                f"{words_after}"
            )
        )

        if problem is line_negative or problem.startswith(
            "the position afterwards"
        ):
            text = _first_sentence_case(problem) + "."
        else:
            text = "This move " + problem + "."

        if best_san and not played_is_best:

            if best_positives:
                text += (
                    f" {best_san} was better: it "
                    f"{best_positives[0]}."
                )
            else:
                text += f" {best_san} was the sounder choice."

        return text

    chosen = (
        positives[0]
        if positives
        else (neutral[0] if neutral else None)
    )

    if chosen is None:

        if negatives:
            return "This move " + negatives[0] + "."

        return QUIET_MOVE_TEXT

    text = "This move " + chosen + "."

    if len(positives) >= 2:
        text += " It also " + positives[1] + "."

    return text


def _fallback_long(
    facts,
    positives,
    negatives,
    neutral,
    best_san,
    best_description,
    best_positives,
    played_is_best,
    words_before,
    words_after,
    line_negative,
):

    parts = []

    if facts.classification in NEGATIVE_CLASSES:

        if negatives:
            parts.append("This move " + negatives[0] + ".")
        else:
            parts.append(
                f"After this move {words_after}, which is "
                f"worse than before ({words_before})."
            )

        if line_negative:
            parts.append(
                _first_sentence_case(line_negative) + "."
            )

        if best_san and not played_is_best:

            sentence = f"{best_san} was better"

            if best_positives:
                sentence += (
                    ": it " + best_positives[0]
                )

            parts.append(sentence + ".")

        parts.append(facts.tip)

    else:

        if positives:
            parts.append("This move " + positives[0] + ".")

            for item in positives[1:3]:
                parts.append(
                    "It also " + item + "."
                )

        elif neutral:
            parts.append("This move " + neutral[0] + ".")

        elif negatives:
            parts.append("This move " + negatives[0] + ".")

        else:
            parts.append(QUIET_MOVE_TEXT)

        parts.append(
            f"Afterwards {words_after}."
        )

        parts.append(facts.tip)

    return " ".join(parts)


# ============================================================
# VALIDATION
# ============================================================

PIECE_WORDS = "pawn|knight|bishop|rook|queen|king"

PIECE_ON_SQUARE_RE = re.compile(
    rf"\b({PIECE_WORDS})s?\s+(?:on|at|to|from|via)\s+"
    rf"([a-h][1-8])(?![0-9a-z])",
    re.IGNORECASE,
)

SQUARE_PIECE_RE = re.compile(
    rf"\b([a-h][1-8])[\s-]+({PIECE_WORDS})\b",
    re.IGNORECASE,
)

PIECE_TYPE_BY_WORD = {
    "pawn": chess.PAWN,
    "knight": chess.KNIGHT,
    "bishop": chess.BISHOP,
    "rook": chess.ROOK,
    "queen": chess.QUEEN,
    "king": chess.KING,
}

PRAISE_RE = re.compile(
    r"\b(great move|excellent move|brilliant|perfect|"
    r"well[- ]played|an? (very )?strong move)\b",
    re.IGNORECASE,
)

CRITICISM_RE = re.compile(
    r"\b(blunder|mistake|error|inaccura\w*|bad move|"
    r"poor move|weak move|misses?|missed|loses? material|"
    r"gives? away|throws? away|a serious problem)\b",
    re.IGNORECASE,
)

MATE_RE = re.compile(
    r"\b(checkmate|checkmates|checkmating|mating|mate)\b",
    re.IGNORECASE,
)

CHECK_CLAIM_RE = re.compile(
    r"\b(gives?|giving|delivers?|delivering|with|puts?|"
    r"putting)\s+(a\s+|the\s+)?check\b|\bchecks?\s+the\s+"
    r"(king|queen)\b",
    re.IGNORECASE,
)

CASTLE_RE = re.compile(r"\bcastl\w*", re.IGNORECASE)
PROMOTE_RE = re.compile(r"\bpromot\w*", re.IGNORECASE)

FILLER_RE = re.compile(
    r"\b(improves? (the )?(position|coordination|activity)|"
    r"creates? counterplay|prepares? development)\b",
    re.IGNORECASE,
)


def _piece_seen(facts, piece_type, square_name):
    square = chess.parse_square(square_name)

    for board in facts.boards:

        piece = board.piece_at(square)

        if piece is not None and piece.piece_type == piece_type:
            return True

    return False


def validate_explanation(text, facts, min_words=8, max_words=160):
    """
    Return a list of problems with `text` (empty list = OK).
    """

    problems = []

    if not text or not text.strip():
        return ["empty explanation"]

    words = len(text.split())

    if words < min_words:
        problems.append("too short")

    if words > max_words:
        problems.append("too long")

    if facts.degraded:
        if SQUARE_RE.search(text):
            problems.append(
                "mentions squares although no board facts exist"
            )
        return problems

    # ----- squares must come from the fact sheet ----------
    for square in SQUARE_RE.findall(text):

        if square not in facts.allowed_squares:
            problems.append(
                f"mentions square {square}, which is not in "
                f"the facts"
            )
            break

    # ----- piece/square pairs must be real ----------------
    for match in PIECE_ON_SQUARE_RE.finditer(text):

        piece_word = match.group(1).lower()
        square = match.group(2).lower()

        if not _piece_seen(
            facts,
            PIECE_TYPE_BY_WORD[piece_word],
            square
        ):
            problems.append(
                f"there is no {piece_word} on {square}"
            )
            break

    for match in SQUARE_PIECE_RE.finditer(text):

        square = match.group(1).lower()
        piece_word = match.group(2).lower()

        if not _piece_seen(
            facts,
            PIECE_TYPE_BY_WORD[piece_word],
            square
        ):
            problems.append(
                f"there is no {piece_word} on {square}"
            )
            break

    # ----- fake tactics ----------------------------------
    if MATE_RE.search(text) and not facts.mate_in_facts:
        problems.append("claims mate that is not in the facts")

    if CHECK_CLAIM_RE.search(text) and not facts.check_in_facts:
        problems.append("claims a check that is not in the facts")

    if CASTLE_RE.search(text) and not facts.castling_in_facts:
        problems.append("mentions castling not in the facts")

    if PROMOTE_RE.search(text) and not facts.promotion_in_facts:
        problems.append("mentions promotion not in the facts")

    # ----- tone must match the rating ---------------------
    if facts.classification in NEGATIVE_CLASSES:

        if PRAISE_RE.search(text):
            problems.append(
                "praises a move that was rated "
                + facts.classification
            )

    elif facts.classification in POSITIVE_CLASSES:

        if CRITICISM_RE.search(text):
            problems.append(
                "criticises a move that was rated "
                + facts.classification
            )

    if FILLER_RE.search(text):
        problems.append(
            "uses vague filler instead of a concrete effect"
        )

    return problems
