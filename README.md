# ♟️ ChessMate

> AI-powered chess game reviewer and coach using Stockfish and a local LLM.

ChessMate is a chess analysis and coaching application that analyzes complete chess games, identifies important moments, and provides human-friendly explanations for the moves played.

It combines the objective chess analysis of **Stockfish** with **Qwen3 8B** running locally through **Ollama** to explain *why* a move was good or bad.

---

## ✨ Features

- ♟️ **Full Game Analysis**
  - Analyze an entire PGN game move-by-move.
  - Review every move made by both players.

- 📊 **Stockfish Analysis**
  - Objective position evaluation.
  - Best move detection.
  - Evaluation changes between positions.
  - Move classification.

- 🧠 **AI Explanations**
  - Human-friendly explanations for analyzed moves.
  - Detailed explanations for important moments.
  - Explains why the played move works or fails.
  - Provides practical advice for future games.

- 🔎 **Key Moments**
  - Automatically identifies important moments in a game.
  - Includes blunders, mistakes, inaccuracies and strong tactical moments.
  - Detailed explanations help understand what happened.

- 🎯 **Interactive Chessboard**
  - Navigate through the analyzed game.
  - Explore positions manually.
  - Move pieces freely to experiment with different ideas.

- 📋 **PGN Support**
  - Upload a `.pgn` file.
  - Review games directly in the browser.

- 🎨 **Modern Chess UI**
  - Clean chess-focused interface.
  - Move classifications displayed directly on the board.
  - Responsive analysis panels.
  - Dark themed interface.

- 🔒 **Local AI**
  - Uses Ollama and Qwen3 8B locally.
  - No external LLM API is required for explanations.

---

## 🧠 How It Works

ChessMate separates **chess analysis** from **language generation**.

```text
                     ┌──────────────┐
                     │   PGN Game   │
                     └──────┬───────┘
                            │
                            ▼
                    ┌───────────────┐
                    │  ChessMate    │
                    │   Analyzer    │
                    └───────┬───────┘
                            │
                            ▼
                    ┌───────────────┐
                    │   Stockfish   │
                    │ Chess Engine   │
                    └───────┬───────┘
                            │
                 ┌──────────┴──────────┐
                 │                     │
                 ▼                     ▼
          Best Move / Eval       Move Classification
                 │                     │
                 └──────────┬──────────┘
                            │
                            ▼
                    ┌───────────────┐
                    │   Qwen3 8B    │
                    │    Ollama     │
                    └───────┬───────┘
                            │
                            ▼
                    Human Explanation
                            │
                            ▼
                    ┌───────────────┐
                    │ ChessMate UI  │
                    └───────────────┘

## Architecture
chessmate/
├── analysis.json
├── analyzer
│   ├── evaluation.py
│   ├── game_analyzer.py
│   ├── __init__.py
│   ├── key_moments.py
│   ├── move_analyzer.py
│   ├── move_classifier.py
│   ├── move_features.py
│   └── verifier.py
├── backend
│   ├── __init__.py
│   ├── main.py
│   ├── progress.py
│   ├── schemas.py
│   └── services
│       ├── analysis_service.py
│       ├── __init__.py
│           
├── frontend
│   ├── app.js
│   ├── img/
│   ├── index.html
│   └── style.css
├── llm
│   ├── client.py
│   ├── __init__.py
│   ├── prompts.py
│   └── schemas.py
├── README.md
└── requirements.txt
