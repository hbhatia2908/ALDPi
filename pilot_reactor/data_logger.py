"""
Data logger for the pilot reactor.

DataLogger appends timestamped rows to a CSV file and maintains an
in-memory ring buffer for live plotting / status queries.

A background thread flushes the write buffer to disk at a configurable
interval so disk I/O does not block the control loop.
"""

import csv
import logging
import math
import os
import queue
import threading
import time
from datetime import datetime
from typing import Any, Dict, List, Optional

log = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# DataLogger
# ---------------------------------------------------------------------------

class DataLogger:
    """
    Thread-safe CSV logger with an in-memory ring buffer.

    Parameters
    ----------
    log_dir      : directory where CSV files are written
    columns      : list of column names (excluding 'timestamp' which is always first)
    max_memory   : maximum number of rows kept in the ring buffer
    flush_interval_s : how often the background thread writes to disk
    """

    def __init__(
        self,
        log_dir: str,
        columns: List[str],
        max_memory: int = 10_000,
        flush_interval_s: float = 1.0,
    ):
        self.log_dir = log_dir
        self.columns = ['timestamp'] + columns
        self.max_memory = max_memory
        self.flush_interval_s = flush_interval_s

        self._buffer: List[Dict[str, Any]] = []
        self._write_queue: queue.Queue = queue.Queue()
        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self._filepath: Optional[str] = None
        self._thread: Optional[threading.Thread] = None

        os.makedirs(log_dir, exist_ok=True)
        self._filepath = self._make_filepath()
        self._ensure_file()

    # ------------------------------------------------------------------ public

    def log(self, data: Dict[str, Any]):
        """
        Append a data row.  'timestamp' is added automatically if not present.
        Missing columns are recorded as empty strings.
        """
        row = {'timestamp': datetime.now().isoformat(timespec='milliseconds')}
        row.update(data)

        with self._lock:
            self._buffer.append(row)
            if len(self._buffer) > self.max_memory:
                self._buffer.pop(0)

        self._write_queue.put(row)

    def get_recent(self, n: int = 500) -> List[Dict[str, Any]]:
        """Return the last n rows from the in-memory buffer."""
        with self._lock:
            return list(self._buffer[-n:])

    def start(self):
        """Start the background flush thread."""
        if self._thread and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(
            target=self._flush_loop,
            name='DataLogger',
            daemon=True,
        )
        self._thread.start()
        log.info("DataLogger started → %s", self._filepath)

    def stop(self):
        """Stop the background thread and flush any remaining rows."""
        self._stop_event.set()
        if self._thread:
            self._thread.join(timeout=self.flush_interval_s * 3)
        self._flush_all()   # drain remaining queue items synchronously
        log.info("DataLogger stopped")

    @property
    def filepath(self) -> Optional[str]:
        return self._filepath

    # ----------------------------------------------------------------- private

    def _make_filepath(self) -> str:
        date_str = datetime.now().strftime('%Y-%m-%d_%H-%M-%S')
        filename = f"reactor_log_{date_str}.csv"
        return os.path.join(self.log_dir, filename)

    def _ensure_file(self):
        """Create the CSV file with a header row if it does not exist."""
        if not os.path.exists(self._filepath):
            with open(self._filepath, 'w', newline='') as f:
                writer = csv.DictWriter(f, fieldnames=self.columns, extrasaction='ignore')
                writer.writeheader()

    def _flush_loop(self):
        while not self._stop_event.is_set():
            time.sleep(self.flush_interval_s)
            self._flush_all()

    def _flush_all(self):
        rows = []
        try:
            while True:
                rows.append(self._write_queue.get_nowait())
        except queue.Empty:
            pass

        if not rows:
            return

        try:
            with open(self._filepath, 'a', newline='') as f:
                writer = csv.DictWriter(f, fieldnames=self.columns, extrasaction='ignore')
                for row in rows:
                    # Replace nan with empty string for cleaner CSV
                    clean = {
                        k: ('' if isinstance(v, float) and math.isnan(v) else v)
                        for k, v in row.items()
                    }
                    writer.writerow(clean)
        except OSError as exc:
            log.error("DataLogger: write error – %s", exc)
            # Put rows back so they are not lost
            for row in rows:
                self._write_queue.put(row)
