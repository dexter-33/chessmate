import chess


PIECE_VALUES = {
    chess.PAWN: 1,
    chess.KNIGHT: 3,
    chess.BISHOP: 3,
    chess.ROOK: 5,
    chess.QUEEN: 9,
    chess.KING: 0,
}


def normalize_color(data):
    """
    Extract a python-chess color from the move-analysis data.

    The current game_analyzer.py passes the complete move_data
    dictionary here, for example:

        {
            "player": "White",
            "played_move": "e4",
            ...
        }

    Also supports direct chess.WHITE/chess.BLACK values.
    """

    # Direct python-chess color.
    if isinstance(data, bool):
        return data

    # Move-analysis dictionary.
    if isinstance(data, dict):

        player = data.get("player")

        if isinstance(player, str):
            player = player.lower().strip()

            if player == "white":
                return chess.WHITE

            if player == "black":
                return chess.BLACK

        # Support a few possible future formats.
        for key in (
            "color",
            "player_color",
            "turn",
        ):
            if key in data:
                return normalize_color(data[key])

        raise ValueError(
            f"Could not determine player color from move data: {data}"
        )

    # String representation.
    if isinstance(data, str):

        value = data.lower().strip()

        if value in ("white", "w"):
            return chess.WHITE

        if value in ("black", "b"):
            return chess.BLACK

    raise ValueError(
        f"Unsupported color/move-data value: {data}"
    )


def material_score(board, color):
    """
    Calculate the total material value for one side.
    """

    color = normalize_color(color)

    score = 0

    for piece_type, value in PIECE_VALUES.items():
        score += (
            len(board.pieces(piece_type, color))
            * value
        )

    return score


def material_balance(board, color):
    """
    Material balance from the player's perspective.
    """

    color = normalize_color(color)
    opponent = not color

    return (
        material_score(board, color)
        - material_score(board, opponent)
    )


def detect_game_phase(board, ply=None):
    """
    Determine the approximate game phase.

    Returns:

        opening
        middlegame
        endgame
    """

    # ---------------------------------------------------------
    # Count pieces
    # ---------------------------------------------------------

    queens = (
        len(board.pieces(chess.QUEEN, chess.WHITE))
        + len(board.pieces(chess.QUEEN, chess.BLACK))
    )

    rooks = (
        len(board.pieces(chess.ROOK, chess.WHITE))
        + len(board.pieces(chess.ROOK, chess.BLACK))
    )

    bishops = (
        len(board.pieces(chess.BISHOP, chess.WHITE))
        + len(board.pieces(chess.BISHOP, chess.BLACK))
    )

    knights = (
        len(board.pieces(chess.KNIGHT, chess.WHITE))
        + len(board.pieces(chess.KNIGHT, chess.BLACK))
    )

    minor_pieces = bishops + knights

    # ---------------------------------------------------------
    # Opening
    # ---------------------------------------------------------
    #
    # Use material + early-game position rather than simply
    # calling the first 10 moves "opening".
    # ---------------------------------------------------------

    if ply is not None and ply <= 16:

        total_material = (
            material_score(board, chess.WHITE)
            + material_score(board, chess.BLACK)
        )

        # Starting material = 78.
        #
        # If most material remains, we're very likely still
        # in the opening.
        if total_material >= 65:
            return "opening"

        # Allow a few early exchanges.
        if ply <= 10 and total_material >= 55:
            return "opening"

    # ---------------------------------------------------------
    # Endgame
    # ---------------------------------------------------------

    # No queens + very limited rook material.
    if queens == 0 and rooks <= 2:
        return "endgame"

    # Queenless position with few minor pieces.
    if (
        queens == 0
        and minor_pieces <= 4
        and rooks <= 4
    ):
        return "endgame"

    # Rook/minor endgames.
    if (
        queens == 0
        and rooks <= 2
        and minor_pieces <= 2
    ):
        return "endgame"

    # Very low non-pawn material.
    non_pawn_material = (
        queens * 9
        + rooks * 5
        + minor_pieces * 3
    )

    if non_pawn_material <= 10:
        return "endgame"

    return "middlegame"


def forced_move_info(board):
    """
    Determine whether there is exactly one legal move.
    """

    legal_moves = list(board.legal_moves)

    return {
        "forced": len(legal_moves) == 1,
        "legal_move_count": len(legal_moves),
    }


def move_tactical_properties(board, move):
    """
    Extract basic tactical properties.
    """

    return {
        "is_capture": board.is_capture(move),
        "is_check": board.gives_check(move),
        "is_castling": board.is_castling(move),
        "is_promotion": move.promotion is not None,
        "is_en_passant": board.is_en_passant(move),
    }


def detect_material_change(
    board_before,
    board_after,
    move_data,
):
    """
    Determine material change for the player who made the move.

    move_data is the complete analysis dictionary.
    """

    color = normalize_color(move_data)

    before = material_score(
        board_before,
        color,
    )

    after = material_score(
        board_after,
        color,
    )

    return {
        "material_before": before,
        "material_after": after,
        "material_change": after - before,
    }


def detect_possible_sacrifice(
    board_before,
    board_after,
    move,
    move_data,
):
    """
    Detect whether the move appears to give up material.

    This is only a candidate signal.

    It does NOT determine whether the sacrifice is good.
    """

    color = normalize_color(move_data)

    before = material_score(
        board_before,
        color,
    )

    after = material_score(
        board_after,
        color,
    )

    material_loss = before - after

    return {
        "possible_sacrifice": material_loss >= 2,
        "material_loss": material_loss,
    }


def count_passed_pawns(board, color):
    """
    Count passed pawns for one side.
    """

    color = normalize_color(color)
    opponent = not color

    count = 0

    pawn_squares = board.pieces(
        chess.PAWN,
        color,
    )

    opponent_pawns = board.pieces(
        chess.PAWN,
        opponent,
    )

    for square in pawn_squares:

        file = chess.square_file(square)
        rank = chess.square_rank(square)

        passed = True

        for opponent_square in opponent_pawns:

            opponent_file = chess.square_file(
                opponent_square
            )

            opponent_rank = chess.square_rank(
                opponent_square
            )

            # Same or adjacent file.
            if abs(opponent_file - file) > 1:
                continue

            if color == chess.WHITE:

                if opponent_rank > rank:
                    passed = False
                    break

            else:

                if opponent_rank < rank:
                    passed = False
                    break

        if passed:
            count += 1

    return count


def endgame_features(board, move_data):
    """
    Extract endgame-specific features.
    """

    color = normalize_color(move_data)
    opponent = not color

    return {
        "is_endgame": (
            detect_game_phase(board)
            == "endgame"
        ),

        "passed_pawns": count_passed_pawns(
            board,
            color,
        ),

        "opponent_passed_pawns": count_passed_pawns(
            board,
            opponent,
        ),

        "material_balance": material_balance(
            board,
            color,
        ),

        "king_square": chess.square_name(
            board.king(color)
        ),

        "opponent_king_square": chess.square_name(
            board.king(opponent)
        ),
    }


def extract_features(
    board_before,
    board_after,
    move,
    move_data,
    ply=None,
):
    """
    Extract all contextual features for a move.

    IMPORTANT:
    move_data is the complete dictionary produced by
    move_analyzer.py.
    """

    tactical = move_tactical_properties(
        board_before,
        move,
    )

    forced = forced_move_info(
        board_before,
    )

    material = detect_material_change(
        board_before,
        board_after,
        move_data,
    )

    sacrifice = detect_possible_sacrifice(
        board_before,
        board_after,
        move,
        move_data,
    )

    phase = detect_game_phase(
        board_before,
        ply=ply,
    )

    features = {
        "forced": forced["forced"],
        "legal_move_count": forced["legal_move_count"],

        "is_capture": tactical["is_capture"],
        "is_check": tactical["is_check"],
        "is_castling": tactical["is_castling"],
        "is_promotion": tactical["is_promotion"],
        "is_en_passant": tactical["is_en_passant"],

        "material_before": (
            material["material_before"]
        ),

        "material_after": (
            material["material_after"]
        ),

        "material_change": (
            material["material_change"]
        ),

        "possible_sacrifice": (
            sacrifice["possible_sacrifice"]
        ),

        "material_loss": (
            sacrifice["material_loss"]
        ),

        "game_phase": phase,
    }

    # Endgame-specific information.
    if phase == "endgame":

        features.update(
            endgame_features(
                board_after,
                move_data,
            )
        )

    return features
