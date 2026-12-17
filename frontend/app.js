/* =========================================================
   CHESSMATE
   Complete frontend logic
========================================================= */

const API_BASE = "";

let board = null;
let chess = new Chess();

let moves = [];
let keyMoments = [];

let currentPly = 0;
let currentGameId = null;
let reviewType = null;

let boardInteractiveGame = new Chess();

const $ = id => document.getElementById(id);


/* =========================================================
   CLASSIFICATION PRESENTATION
========================================================= */

const CLASSIFICATION_UI = {

    Best: {
        symbol: "★",
        className: "best",
        description: "Engine's top move"
    },

    Excellent: {
        symbol: "♛",
        className: "excellent",
        description: "A very strong move"
    },

    Good: {
        symbol: "✓",
        className: "good",
        description: "A sound move"
    },

    Great: {
        symbol: "★",
        className: "great",
        description: "An exceptionally strong move"
    },

    Brilliant: {
        symbol: "✦",
        className: "brilliant",
        description: "A standout tactical idea"
    },

    Book: {
        symbol: "◆",
        className: "book",
        description: "A known opening move"
    },

    Forced: {
        symbol: "→",
        className: "forced",
        description: "The position requires this move"
    },

    Inaccuracy: {
        symbol: "?!",
        className: "inaccuracy",
        description: "A small loss of accuracy"
    },

    Mistake: {
        symbol: "?",
        className: "mistake",
        description: "A significant error"
    },

    Miss: {
        symbol: "?",
        className: "miss",
        description: "A missed opportunity"
    },

    Blunder: {
        symbol: "??",
        className: "blunder",
        description: "A serious error"
    }
};


function getClassificationUI(classification) {

    return CLASSIFICATION_UI[classification] || {

        symbol: "—",

        className: "unknown",

        description: "Move classification"
    };
}


/* =========================================================
   API
========================================================= */

async function fetchJSON(
    url,
    options = {}
) {

    const response =
        await fetch(
            url,
            options
        );

    let data = null;

    try {

        data =
            await response.json();

    } catch {

        data = null;
    }

    if (!response.ok) {

        throw new Error(
            data?.detail ||
            data?.message ||
            `Request failed (${response.status})`
        );
    }

    return data;
}


/* =========================================================
   BOARD INITIALIZATION
========================================================= */

function initializeBoard() {

    board =
        Chessboard(
            "chessboard",
            {
                position: "start",

                draggable: true,

                moveSpeed: 0,

                pieceTheme:
                    "img/chesspieces/wikipedia/{piece}.png",

                onDragStart: function(
                    source,
                    piece
                ) {

                    /*
                        Always allow interaction.

                        Before a PGN is loaded, this is simply
                        a normal starting chess position.
                    */

                    if (!boardInteractiveGame) {

                        boardInteractiveGame =
                            new Chess(
                                getCurrentFen()
                            );
                    }


                    const pieceColor =
                        piece[0];


                    /*
                        Only allow moving the side whose
                        turn it currently is.
                    */

                    if (
                        pieceColor !==
                        boardInteractiveGame.turn()
                    ) {

                        return false;
                    }


                    return true;
                },


                onDrop: function(
                    source,
                    target
                ) {

                    if (!boardInteractiveGame) {

                        boardInteractiveGame =
                            new Chess(
                                getCurrentFen()
                            );
                    }


                    const move =
                        boardInteractiveGame.move({

                            from: source,

                            to: target,

                            promotion: "q"
                        });


                    /*
                        Illegal move.
                    */

                    if (move === null) {

                        return "snapback";
                    }


                    /*
                        Legal exploratory move.

                        Do NOT modify analyzed game data.
                    */

                    board.position(
                        boardInteractiveGame.fen(),
                        true
                    );


                    clearBoardMarker();


                    drawMoveArrow(
                        source,
                        target
                    );


                    const position =
                        $("currentPosition");


                    if (position) {

                        position.textContent =
                            "Exploring";
                    }


                    return undefined;
                },


                onSnapEnd: function() {

                    if (!boardInteractiveGame) {

                        return;
                    }


                    board.position(
                        boardInteractiveGame.fen(),
                        false
                    );
                }
            }
        );


    /*
        Keep Chessboard.js responsive.
    */

    window.addEventListener(
        "resize",
        () => {

            if (board) {

                board.resize();
            }

            renderMoveArrow();
        }
    );
}


/* =========================================================
   INTERACTIVE BOARD
========================================================= */

function updateInteractionPosition() {

    const position =
        $("currentPosition");

    if (position) {

        position.textContent =
            "Exploring position";
    }
}


function resetInteractiveBoardFromCurrentPosition() {

    const fen =
        getCurrentFen();

    boardInteractiveGame =
        new Chess(fen);

    if (board) {

        board.position(
            fen,
            false
        );
    }
}


/* =========================================================
   FEN / POSITION HELPERS
========================================================= */

function getCurrentFen() {

    if (currentPly === 0) {

        const initial =
            new Chess();

        return initial.fen();
    }


    const move =
        moves[currentPly - 1];


    if (move?.fen_after) {

        return move.fen_after;
    }


    if (move?.position_after) {

        return move.position_after;
    }


    /*
        Fallback:
        replay the game up to currentPly.
    */

    const replay =
        new Chess();


    for (
        let i = 0;
        i < currentPly &&
        i < moves.length;
        i++
    ) {

        const uci =
            moves[i].played_move_uci;


        if (
            !uci ||
            uci.length < 4
        ) {

            continue;
        }


        try {

            replay.move({

                from:
                    uci.slice(0, 2),

                to:
                    uci.slice(2, 4),

                promotion:
                    uci.length > 4
                        ? uci[4]
                        : undefined
            });

        } catch {

            break;
        }
    }


    return replay.fen();
}


/* =========================================================
   BOARD CLASSIFICATION MARKER
========================================================= */

function clearBoardMarker() {

    document
        .querySelectorAll(
            ".square-classification"
        )
        .forEach(
            element =>
                element.remove()
        );

    clearMoveArrow();
}


/* =========================================================
   MOVE ARROW (from-square -> to-square, like chess.com)
========================================================= */

let lastArrow = null;

const ARROW_COLOR = "rgba(255, 170, 0, 0.85)";


function clearMoveArrow() {

    lastArrow = null;

    const existing =
        document.getElementById(
            "moveArrowLayer"
        );

    if (existing) {

        existing.remove();
    }
}


function drawMoveArrow(from, to) {

    lastArrow = { from, to };

    renderMoveArrow();
}


function renderMoveArrow() {

    const existing =
        document.getElementById(
            "moveArrowLayer"
        );

    if (existing) {

        existing.remove();
    }

    if (!lastArrow) {

        return;
    }

    const wrapper =
        document.querySelector(
            ".board-wrapper"
        );

    const fromEl =
        findSquareElement(
            lastArrow.from
        );

    const toEl =
        findSquareElement(
            lastArrow.to
        );

    if (!wrapper || !fromEl || !toEl) {

        return;
    }

    const wrapRect =
        wrapper.getBoundingClientRect();

    const center = el => {

        const r =
            el.getBoundingClientRect();

        return {
            x: r.left - wrapRect.left + r.width / 2,
            y: r.top - wrapRect.top + r.height / 2,
            size: r.width
        };
    };

    const a = center(fromEl);
    const b = center(toEl);

    const sq = a.size;

    const dx = b.x - a.x;
    const dy = b.y - a.y;

    if (Math.abs(dx) + Math.abs(dy) < 1) {

        return;
    }

    const shaft = sq * 0.16;
    const headLen = sq * 0.42;
    const headHalf = sq * 0.30;

    /*
        Knight moves (1x2 / 2x1 squares) get an L-shaped
        arrow, everything else a straight one.
    */

    const fx = Math.round(Math.abs(dx) / sq);
    const fy = Math.round(Math.abs(dy) / sq);

    const isKnight =
        (fx === 1 && fy === 2) ||
        (fx === 2 && fy === 1);

    const points = [{ x: a.x, y: a.y }];

    if (isKnight) {

        /* travel the long axis first, then the short one */

        if (fy === 2) {

            points.push({ x: a.x, y: b.y });

        } else {

            points.push({ x: b.x, y: a.y });
        }
    }

    points.push({ x: b.x, y: b.y });

    /* direction of the final segment, for the arrow head */

    const last = points[points.length - 1];
    const prev = points[points.length - 2];

    const len =
        Math.hypot(
            last.x - prev.x,
            last.y - prev.y
        );

    const ux = (last.x - prev.x) / len;
    const uy = (last.y - prev.y) / len;

    /* shaft stops where the head begins */

    const tip = { x: last.x, y: last.y };

    const shaftEnd = {
        x: tip.x - ux * headLen,
        y: tip.y - uy * headLen
    };

    const linePoints =
        points.slice(0, -1)
            .concat([shaftEnd])
            .map(p => `${p.x},${p.y}`)
            .join(" ");

    const px = -uy;
    const py = ux;

    const headPoints = [
        `${tip.x},${tip.y}`,
        `${shaftEnd.x + px * headHalf},${shaftEnd.y + py * headHalf}`,
        `${shaftEnd.x - px * headHalf},${shaftEnd.y - py * headHalf}`
    ].join(" ");

    const NS = "http://www.w3.org/2000/svg";

    const svg =
        document.createElementNS(NS, "svg");

    svg.setAttribute("id", "moveArrowLayer");

    svg.setAttribute(
        "width",
        wrapRect.width
    );

    svg.setAttribute(
        "height",
        wrapRect.height
    );

    svg.style.cssText =
        "position:absolute;left:0;top:0;" +
        "pointer-events:none;z-index:50;";

    const polyline =
        document.createElementNS(NS, "polyline");

    polyline.setAttribute("points", linePoints);
    polyline.setAttribute("fill", "none");
    polyline.setAttribute("stroke", ARROW_COLOR);
    polyline.setAttribute("stroke-width", shaft);
    polyline.setAttribute("stroke-linejoin", "round");
    polyline.setAttribute("stroke-linecap", "butt");

    const head =
        document.createElementNS(NS, "polygon");

    head.setAttribute("points", headPoints);
    head.setAttribute("fill", ARROW_COLOR);

    svg.appendChild(polyline);
    svg.appendChild(head);

    wrapper.appendChild(svg);
}


function findSquareElement(square) {

    return document.querySelector(
        `.square-${square}`
    );
}


function showBoardClassification(move) {

    clearBoardMarker();


    if (!move) {

        return;
    }


    const ui =
        getClassificationUI(
            move.classification
        );


    const uci =
        move.played_move_uci ||
        move.move_uci ||
        "";


    if (uci.length < 4) {

        return;
    }


    drawMoveArrow(
        uci.slice(0, 2),
        uci.slice(2, 4)
    );


    /*
        UCI:

        e2e4

        e2 = source
        e4 = destination
    */

    const destination =
        uci.slice(2, 4);


    const square =
        findSquareElement(
            destination
        );


    if (!square) {

        return;
    }


    square.style.position =
        "relative";


    const marker =
        document.createElement(
            "div"
        );


    marker.className =
        `square-classification ${ui.className}`;


    marker.textContent =
        ui.symbol;


    /*
        Small solid badge in the
        top-right corner.
    */

    marker.style.top =
        "4px";

    marker.style.right =
        "4px";

    marker.style.transform =
        "none";


    square.appendChild(
        marker
    );
}


/* =========================================================
   MOVE LIST
========================================================= */

function renderMoveList() {

    const container =
        $("moveList");


    if (!container) {

        return;
    }


    container.innerHTML =
        "";


    if (!moves.length) {

        container.innerHTML =
            '<div class="empty-state">Upload a PGN to begin.</div>';

        return;
    }


    for (
        let index = 0;
        index < moves.length;
        index += 2
    ) {

        const white =
            moves[index];

        const black =
            moves[index + 1];


        const row =
            document.createElement(
                "div"
            );


        row.className =
            "move-pair";


        const moveNumber =
            white?.move_number ||
            black?.move_number ||
            Math.floor(index / 2) + 1;


        const number =
            document.createElement(
                "div"
            );


        number.className =
            "move-number";


        number.textContent =
            moveNumber;


        row.appendChild(
            number
        );


        row.appendChild(
            createMoveButton(
                white
            )
        );


        row.appendChild(
            createMoveButton(
                black
            )
        );


        container.appendChild(
            row
        );
    }


    highlightCurrentMove();
}


function createMoveButton(move) {

    const button =
        document.createElement(
            "button"
        );


    button.type =
        "button";


    button.className =
        "move-item";


    if (!move) {

        button.disabled =
            true;

        return button;
    }


    button.dataset.ply =
        move.ply;


    const text =
        document.createElement(
            "span"
        );


    text.className =
        "move-item-text";


    text.textContent =
        cleanNotation(
            move.notation
        );


    const mark =
        document.createElement(
            "span"
        );


    const ui =
        getClassificationUI(
            move.classification
        );


    mark.className =
        `move-mark ${ui.className}`;


    mark.textContent =
        ui.symbol;


    button.appendChild(
        text
    );


    button.appendChild(
        mark
    );


    button.addEventListener(
        "click",
        () =>
            selectMove(
                move.ply
            )
    );


    return button;
}


function cleanNotation(notation) {

    if (!notation) {

        return "—";
    }


    return notation

        .replace(
            /^\d+\.\.\.\s*/,
            ""
        )

        .replace(
            /^\d+\.\s*/,
            ""
        );
}


function highlightCurrentMove() {

    document
        .querySelectorAll(
            ".move-item"
        )
        .forEach(
            button => {

                button.classList.toggle(
                    "active",

                    Number(
                        button.dataset.ply
                    ) === currentPly
                );
            }
        );
}


/* =========================================================
   MOVE SELECTION
========================================================= */

function selectMove(ply) {

    currentPly =
        Math.max(
            0,
            Math.min(
                ply,
                moves.length
            )
        );


    const move =
        currentPly > 0
            ? moves[currentPly - 1]
            : null;


    const fen =
        getCurrentFen();


    chess =
        new Chess(fen);


    boardInteractiveGame =
        new Chess(fen);


    if (board) {

        board.position(
            fen,
            false
        );
    }


    clearBoardMarker();


    if (move) {

        showBoardClassification(
            move
        );
    }


    updateMoveReview(
        move
    );


    updateMovePosition(
        move
    );


    highlightCurrentMove();
}


/* =========================================================
   START / NAVIGATION
========================================================= */

function goToStart() {

    /*
        Reset to the initial position.
    */

    currentPly = 0;

    chess =
        new Chess();

    boardInteractiveGame =
        new Chess();


    clearBoardMarker();


    if (board) {

        board.position(
            "start",
            false
        );
    }


    updateMoveReview(
        null
    );


    const position =
        $("currentPosition");


    if (position) {

        position.textContent =
            "Start";
    }


    highlightCurrentMove();
}


function updateMovePosition(move) {

    const position =
        $("currentPosition");


    if (!position) {

        return;
    }


    if (!move) {

        position.textContent =
            "Start";

        return;
    }


    position.textContent =
        cleanNotation(
            move.notation
        ) ||
        move.played_move ||
        "Move";
}


/*
    IMPORTANT:

    "Start" means the FIRST ANALYZED MOVE.

    The initial board is represented by
    currentPly = 0 internally.
*/

function firstMove() {

    if (!moves.length) {

        return;
    }


    selectMove(1);
}


function previousMove() {

    if (!moves.length) {

        return;
    }


    selectMove(
        currentPly - 1
    );
}


function nextMove() {

    if (!moves.length) {

        return;
    }


    selectMove(
        currentPly + 1
    );
}


function lastMove() {

    if (!moves.length) {

        return;
    }


    selectMove(
        moves.length
    );
}


/* =========================================================
   MOVE REVIEW
========================================================= */

function updateMoveReview(move) {

    if (!move) {

        $("reviewMove")
            .textContent =
            "Select a move";


        $("classificationSymbol")
            .textContent =
            "—";


        $("classificationName")
            .textContent =
            "No move selected";


        $("classificationDescription")
            .textContent =
            "Select a move from the game.";


        $("evaluation")
            .textContent =
            "—";


        $("playedMove")
            .textContent =
            "—";


        $("bestMove")
            .textContent =
            "—";


        $("explanation")
            .textContent =
            "Select a move to see its explanation.";


        updateClassificationCard(
            "unknown"
        );


        return;
    }


    const ui =
        getClassificationUI(
            move.classification
        );


    $("reviewMove")
        .textContent =
        move.notation ||
        cleanNotation(
            move.played_move
        );


    $("classificationSymbol")
        .textContent =
        ui.symbol;


    $("classificationName")
        .textContent =
        move.classification ||
        "Unknown";


    $("classificationDescription")
        .textContent =
        ui.description;


    $("evaluation")
        .textContent =
        formatEvaluation(
            move.evaluation_before,
            move.evaluation_after
        );


    $("playedMove")
        .textContent =
        move.played_move ||
        cleanNotation(
            move.notation
        );


    $("bestMove")
        .textContent =
        move.best_move ||
        "—";


    $("explanation")
        .textContent =
        move.llm_short_explanation ||
        move.llm_explanation ||
        "No explanation available.";


    updateClassificationCard(
        ui.className
    );
}


function updateClassificationCard(
    className
) {

    const card =
        $("classificationCard");


    if (!card) {

        return;
    }


    card.className =
        `classification-card ${className}`;
}


function formatEvaluation(
    before,
    after
) {

    const beforeDisplay =
        before?.display ??
        before ??
        "—";


    const afterDisplay =
        after?.display ??
        after ??
        "—";


    if (
        beforeDisplay === "—" &&
        afterDisplay === "—"
    ) {

        return "—";
    }


    if (
        beforeDisplay ===
        afterDisplay
    ) {

        return String(
            afterDisplay
        );
    }


    return (
        `${beforeDisplay} → ${afterDisplay}`
    );
}


/* =========================================================
   KEY MOMENTS
========================================================= */

function renderKeyMoments() {

    const container =
        $("keyMoments");


    if (!container) {

        return;
    }


    container.innerHTML =
        "";


    /*
        Update the tab count.
    */

    const count =
        $("keyMomentCount");


    if (count) {

        count.textContent =
            keyMoments.length;
    }


    if (!keyMoments.length) {

        container.innerHTML =
            '<div class="empty-state">No key moments detected.</div>';

        return;
    }


    keyMoments.forEach(
        moment => {

            const card =
                document.createElement(
                    "button"
                );


            card.type =
                "button";


            card.className =
                "key-card";


            const ui =
                getClassificationUI(
                    moment.classification
                );


            card.innerHTML = `

                <div class="key-card-top">

                    <span>
                        Ply ${escapeHTML(
                            moment.ply ?? "—"
                        )}
                    </span>

                    <span
                        class="move-mark ${ui.className}"
                    >
                        ${escapeHTML(
                            ui.symbol
                        )}
                    </span>

                </div>


                <div class="key-card-move">

                    ${escapeHTML(
                        moment.notation ||
                        cleanNotation(
                            moment.played_move
                        ) ||
                        "Move"
                    )}

                </div>


                <div
                    class="key-card-classification ${ui.className}"
                >

                    ${escapeHTML(
                        moment.classification ||
                        "Key Moment"
                    )}

                </div>

            `;


            /*
                Clicking a key moment:
                - jumps to its move
                - updates board
                - updates Move Review
                - preserves the Key Moments tab
            */

            card.addEventListener(
                "click",
                () => {

                    if (
                        moment.ply !== undefined &&
                        moment.ply !== null
                    ) {

                        selectMove(
                            Number(
                                moment.ply
                            )
                        );
                    }
                }
            );


            container.appendChild(
                card
            );
        }
    );
}


/* =========================================================
   GAME METADATA
========================================================= */

function renderGameMetadata(
    headers = {}
) {

    $("whitePlayer")
        .textContent =
        headers.White ||
        "White";


    $("blackPlayer")
        .textContent =
        headers.Black ||
        "Black";


    const white =
        headers.White ||
        "White";


    const black =
        headers.Black ||
        "Black";


    $("gameTitle")
        .textContent =
        `${white} vs ${black}`;


    $("moveCount")
        .textContent =
        moves.length;


    const keyCount =
        $("keyMomentCount");


    if (keyCount) {

        keyCount.textContent =
            keyMoments.length;
    }
}


/* =========================================================
   UPLOAD / ANALYSIS
========================================================= */

/*
    Share of the overall progress bar given to each
    backend stage: [start%, end%].
*/

const STAGE_RANGES = {
    pgn:            [5, 8],
    stockfish:      [8, 60],
    verification:   [60, 90],
    classification: [90, 95],
    key_moments:    [95, 100]
};

async function uploadPGN(file) {

    if (!file) {

        return;
    }


    showProgress();


    setProgress(
        "pgn",
        5,
        "Uploading and reading PGN..."
    );


    const formData =
        new FormData();


    formData.append(
        "file",
        file
    );


    try {

        const data =
            await fetchJSON(
                `${API_BASE}/api/games/analyze`,
                {
                    method: "POST",
                    body: formData
                }
            );


        currentGameId =
            data.game_id;


        await pollAnalysisProgress(
            currentGameId
        );


        hideProgress();


        showChoiceOverlay();

    } catch (error) {

        hideProgress();


        alert(
            error.message
        );
    }
}


async function pollAnalysisProgress(
    gameId
) {

    let finished =
        false;

    let highestPercent =
        5;


    while (!finished) {

        const data =
            await fetchJSON(
                `${API_BASE}/api/games/${gameId}/progress`
            );


        /*
            The backend reports percent PER STAGE (each stage
            goes 0 -> 100 on its own). Map each stage onto its
            own slice of one overall bar, and never let the
            bar move backwards.
        */

        const stagePercent =
            Number(
                data.percent ??
                data.progress ??
                0
            );

        const stageKey =
            data.stage ||
            data.current_stage ||
            "stockfish";

        const range =
            STAGE_RANGES[stageKey];

        let percent =
            range
                ? range[0] +
                  (range[1] - range[0]) *
                  (Math.max(0, Math.min(100, stagePercent)) / 100)
                : stagePercent;

        if (
            data.status === "complete" ||
            data.status === "completed"
        ) {
            percent = 100;
        }

        highestPercent =
            Math.max(
                highestPercent,
                percent
            );

        percent =
            highestPercent;


        const stage =
            data.stage ||
            data.current_stage ||
            "stockfish";


        const message =
            data.message ||
            data.detail ||
            "Analyzing...";


        setProgress(
            stage,
            percent,
            message
        );


        /*
            Do NOT use percent >= 100 as the
            completion condition.

            The backend must explicitly report
            that the analysis is complete.
        */

        if (
            data.status === "complete" ||
            data.status === "completed"
        ) {

            finished =
                true;

            break;
        }


        if (
            data.status === "error" ||
            data.status === "failed"
        ) {

            throw new Error(
                data.message ||
                data.error ||
                "Analysis failed."
            );
        }


        await sleep(
            500
        );
    }
}


function showProgress() {

    $("progressOverlay")
        .classList.remove(
            "hidden"
        );


    setProgress(
        "pgn",
        0,
        "Starting analysis..."
    );
}


function hideProgress() {

    $("progressOverlay")
        .classList.add(
            "hidden"
        );

    const barEl =
        document.querySelector(
            ".progress-bar"
        );

    if (barEl) {

        barEl.classList.remove(
            "indeterminate"
        );
    }
}


function setProgress(
    stage,
    percent,
    message
) {

    const barEl =
        document.querySelector(
            ".progress-bar"
        );

    if (barEl) {

        barEl.classList.remove(
            "indeterminate"
        );
    }


    const value =
        Math.max(
            0,
            Math.min(
                100,
                Number(percent) || 0
            )
        );


    $("progressBarFill")
        .style.width =
        `${value}%`;


    $("progressPercent")
        .textContent =
        `${Math.round(value)}%`;


    $("progressMessage")
        .textContent =
        message;


    const stages = [

        "pgn",

        "stockfish",

        "verification",

        "classification",

        "key_moments"

    ];


    const currentIndex =
        stages.indexOf(
            stage
        );


    document
        .querySelectorAll(
            ".progress-stage"
        )
        .forEach(
            element => {

                const stageName =
                    element.dataset.stage;


                const index =
                    stages.indexOf(
                        stageName
                    );


                element.classList.remove(
                    "active",
                    "done"
                );


                if (
                    index <
                    currentIndex
                ) {

                    element.classList.add(
                        "done"
                    );


                    element.querySelector(
                        ".stage-icon"
                    ).textContent =
                        "✓";

                } else if (
                    index ===
                    currentIndex
                ) {

                    element.classList.add(
                        "active"
                    );


                    element.querySelector(
                        ".stage-icon"
                    ).textContent =
                        "●";

                } else {

                    element.querySelector(
                        ".stage-icon"
                    ).textContent =
                        "○";
                }
            }
        );
}


/* =========================================================
   REVIEW CHOICE
========================================================= */

async function requestReview(
    type
) {

    if (!currentGameId) {

        return;
    }


    reviewType =
        type;


    hideChoiceOverlay();


    showProgress();


    setProgress(
        "key_moments",
        0,
        type === "moves"
            ? "Generating move explanations..."
            : "Generating key-moment explanations..."
    );


    /*
        The review request is one long blocking call and the
        backend reports no progress for it, so show an honest
        animated "working" bar instead of a fake 100%.
    */

    document
        .querySelector(".progress-bar")
        .classList.add("indeterminate");


    $("progressPercent")
        .textContent =
        "Working...";


    try {

        await fetchJSON(
            `${API_BASE}/api/games/${currentGameId}/review`,
            {
                method: "POST",

                headers: {
                    "Content-Type":
                        "application/json"
                },

                body: JSON.stringify({

                    analysis_type:
                        type
                })
            }
        );


        await loadAnalysis();


        /*
            If the user selected Key Moments review,
            automatically open the Key Moments tab.
        */

        if (
            type === "key_moments"
        ) {

            activateAnalysisTab(
                "key-moments"
            );
        }


        hideProgress();

    } catch (error) {

        hideProgress();


        alert(
            error.message
        );
    }
}


/* =========================================================
   LOAD ANALYSIS
========================================================= */

async function loadAnalysis() {

    const moveData =
        await fetchJSON(
            `${API_BASE}/api/games/${currentGameId}/moves`
        );


    const keyData =
        await fetchJSON(
            `${API_BASE}/api/games/${currentGameId}/key-moments`
        );


    moves =
        Array.isArray(moveData)
            ? moveData
            : (
                moveData.moves ||
                moveData.analysis ||
                []
            );


    keyMoments =
        Array.isArray(keyData)
            ? keyData
            : (
                keyData.key_moments ||
                []
            );


    renderGameMetadata(
        moveData.headers ||
        keyData.headers ||
        {}
    );


    renderMoveList();


    renderKeyMoments();


    currentPly =
        0;


    selectMove(
        0
    );


    $("moveCount")
        .textContent =
        moves.length;


    const keyCount =
        $("keyMomentCount");


    if (keyCount) {

        keyCount.textContent =
            keyMoments.length;
    }
}


/* =========================================================
   ANALYSIS TABS
========================================================= */

function activateAnalysisTab(
    target
) {

    const tabs =
        document.querySelectorAll(
            ".analysis-tab"
        );


    const contents =
        document.querySelectorAll(
            ".analysis-tab-content"
        );


    tabs.forEach(
        tab => {

            tab.classList.toggle(
                "active",
                tab.dataset.tab === target
            );
        }
    );


    contents.forEach(
        content => {

            content.classList.remove(
                "active"
            );
        }
    );


    if (
        target === "moves"
    ) {

        const movesTab =
            $("movesTab");

        if (movesTab) {

            movesTab.classList.add(
                "active"
            );
        }

        return;
    }


    if (
        target === "key-moments"
    ) {

        const keyTab =
            $("keyMomentsTab");

        if (keyTab) {

            keyTab.classList.add(
                "active"
            );
        }
    }
}


function initializeAnalysisTabs() {

    const tabs =
        document.querySelectorAll(
            ".analysis-tab"
        );


    tabs.forEach(
        tab => {

            tab.addEventListener(
                "click",
                () => {

                    activateAnalysisTab(
                        tab.dataset.tab
                    );
                }
            );
        }
    );
}


/* =========================================================
   CHOICE OVERLAY
========================================================= */

function showChoiceOverlay() {

    $("choiceOverlay")
        .classList.remove(
            "hidden"
        );
}


function hideChoiceOverlay() {

    $("choiceOverlay")
        .classList.add(
            "hidden"
        );
}


/* =========================================================
   LEGEND
========================================================= */

function updateLegendSymbols() {

    const excellentSymbols =
        document.querySelectorAll(
            ".legend-symbol.excellent"
        );


    excellentSymbols.forEach(
        element => {

            element.textContent =
                CLASSIFICATION_UI
                    .Excellent
                    .symbol;
        }
    );
}


/* =========================================================
   UTILITIES
========================================================= */

function sleep(ms) {

    return new Promise(
        resolve =>
            setTimeout(
                resolve,
                ms
            )
    );
}


function escapeHTML(value) {

    return String(
        value ?? ""
    )

        .replace(
            /&/g,
            "&amp;"
        )

        .replace(
            /</g,
            "&lt;"
        )

        .replace(
            />/g,
            "&gt;"
        )

        .replace(
            /"/g,
            "&quot;"
        )

        .replace(
            /'/g,
            "&#039;"
        );
}


/* =========================================================
   EVENTS
========================================================= */

document.addEventListener(
    "DOMContentLoaded",
    () => {

        initializeBoard();

        initializeAnalysisTabs();

        updateLegendSymbols();


        /* ---------------------------------------------
           PGN upload
        --------------------------------------------- */

        const pgnInput =
            $("pgnInput");


        if (pgnInput) {

            pgnInput.addEventListener(
                "change",
                event => {

                    const file =
                        event.target.files?.[0];


                    if (file) {

                        uploadPGN(
                            file
                        );
                    }


                    event.target.value =
                        "";
                }
            );
        }


        /* ---------------------------------------------
           Paste PGN
        --------------------------------------------- */

        const pasteOverlay = $("pasteOverlay");
        const pasteText = $("pgnPasteText");
        const pasteError = $("pgnPasteError");

        const closePaste = () => {

            if (pasteOverlay) {

                pasteOverlay.classList.add("hidden");
            }
        };

        const pasteButton = $("pastePgnButton");

        if (pasteButton && pasteOverlay) {

            pasteButton.addEventListener(
                "click",
                () => {

                    pasteError.textContent = "";

                    pasteOverlay.classList.remove("hidden");

                    pasteText.focus();
                }
            );

            $("pasteCancel").addEventListener(
                "click",
                closePaste
            );

            pasteOverlay.addEventListener(
                "click",
                event => {

                    if (event.target === pasteOverlay) {

                        closePaste();
                    }
                }
            );

            $("pasteAnalyze").addEventListener(
                "click",
                () => {

                    const text =
                        pasteText.value.trim();

                    if (!text) {

                        pasteError.textContent =
                            "Paste a PGN first.";

                        return;
                    }

                    closePaste();

                    /*
                        The backend expects a .pgn file upload,
                        so wrap the pasted text in one.
                    */

                    const file =
                        new File(
                            [text],
                            "pasted.pgn",
                            { type: "application/x-chess-pgn" }
                        );

                    pasteText.value = "";

                    uploadPGN(file);
                }
            );
        }


        /* ---------------------------------------------
           Navigation
        --------------------------------------------- */

        const first =
            $("firstMove");


        if (first) {

            first.addEventListener(
                "click",
                firstMove
            );
        }


        const previous =
            $("previousMove");


        if (previous) {

            previous.addEventListener(
                "click",
                previousMove
            );
        }


        const next =
            $("nextMove");


        if (next) {

            next.addEventListener(
                "click",
                nextMove
            );
        }


        const last =
            $("lastMove");


        if (last) {

            last.addEventListener(
                "click",
                lastMove
            );
        }


        /* ---------------------------------------------
           START

           Start = FIRST ANALYZED MOVE
        --------------------------------------------- */

        const startButton =
            $("currentPosition");


        if (startButton) {

            startButton.addEventListener(
                "click",
                event => {

                    event.preventDefault();

                    firstMove();
                }
            );
        }


        /* ---------------------------------------------
           Flip board
        --------------------------------------------- */

        const flipBoard =
            $("flipBoard");


        if (flipBoard) {

            flipBoard.addEventListener(
                "click",
                () => {

                    if (board) {

                        board.flip();

                        renderMoveArrow();
                    }
                }
            );
        }


        /* ---------------------------------------------
           Review choices
        --------------------------------------------- */

        const movesChoice =
            $("movesChoice");


        if (movesChoice) {

            movesChoice.addEventListener(
                "click",
                () =>
                    requestReview(
                        "moves"
                    )
            );
        }


        const keyMomentsChoice =
            $("keyMomentsChoice");


        if (keyMomentsChoice) {

            keyMomentsChoice.addEventListener(
                "click",
                () =>
                    requestReview(
                        "key_moments"
                    )
            );
        }


        /* ---------------------------------------------
           Keyboard navigation
        --------------------------------------------- */

        document.addEventListener(
            "keydown",
            event => {

                /*
                    Don't hijack keyboard input while
                    typing in an input/textarea.
                */

                const tag =
                    event.target.tagName;


                if (
                    tag === "INPUT" ||
                    tag === "TEXTAREA"
                ) {

                    return;
                }


                if (
                    event.key ===
                    "ArrowLeft"
                ) {

                    previousMove();
                }


                if (
                    event.key ===
                    "ArrowRight"
                ) {

                    nextMove();
                }


                if (
                    event.key ===
                    "Home"
                ) {

                    firstMove();
                }


                if (
                    event.key ===
                    "End"
                ) {

                    lastMove();
                }
            }
        );

    }
);
