import threading
from typing import Any, Dict


class AnalysisProgress:
    """
    Thread-safe progress storage for a running
    ChessMate Stockfish analysis.
    """

    def __init__(self):

        self._lock = threading.Lock()

        self._data: Dict[str, Any] = {
            "status": "queued",
            "stage": "queued",
            "current": 0,
            "total": 0,
            "message": "Waiting to start...",
            "percent": 0,
            "error": None,
        }


    def update(
        self,
        stage: str,
        current: int,
        total: int,
        message: str
    ):

        with self._lock:

            percent = 0

            if total > 0:

                percent = int(
                    (current / total) * 100
                )

                percent = max(
                    0,
                    min(
                        100,
                        percent
                    )
                )


            self._data.update({
                "status": "running",
                "stage": stage,
                "current": current,
                "total": total,
                "message": message,
                "percent": percent,
                "error": None,
            })


    def complete(
        self,
        message="Analysis complete."
    ):

        with self._lock:

            self._data.update({
                "status": "complete",
                "stage": "complete",
                "current": 1,
                "total": 1,
                "message": message,
                "percent": 100,
                "error": None,
            })


    def fail(
        self,
        error: str
    ):

        with self._lock:

            self._data.update({
                "status": "failed",
                "stage": "error",
                "message": "Analysis failed.",
                "error": error,
            })


    def get(self):

        with self._lock:

            return dict(
                self._data
            )
