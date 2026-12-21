"""Replay one well on a plain industrial page.

python -m well_event.serve data/WELL-00006_20180618103000.parquet

Standard library only. The replay runs in a background thread, faster than
real time, and the page polls /state. The page shows the order when the rule
fires. It never shows the class label and never forecasts a failure time.
"""

from __future__ import annotations

import argparse
import json
import math
import threading
import time
from datetime import datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Callable, Iterable
from urllib.parse import parse_qs, urlsplit

from well_event.detector import PA_PER_MPA, SIGNAL, Observation, ScalingDetector
from well_event.quality import Reading
from well_event.replay import Sample, iter_samples, well_id_from_path
from well_event.study import RULE_PATH, load_rule
from well_event.tags import kind_of

PAGE_PATH = Path(__file__).with_name("page.html")
TREND_STEP_SECONDS = 60
DEFAULT_SPEED = 600.0
VALVE_WORDS = {0.0: "closed", 0.5: "moving", 1.0: "open"}


def page_html() -> str:
    return PAGE_PATH.read_text(encoding="utf-8")


def _finite(value: object) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        number = float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def display_value(name: str, reading: Reading) -> tuple[str, str]:
    value = reading.value
    if value is None or (isinstance(value, float) and value != value):
        return "—", ""
    number = float(value)
    if reading.quality == "bad" and reading.reason == "impossible":
        return f"{number:.3g}", "raw"
    kind = kind_of(name)
    if kind == "pressure":
        return f"{number / PA_PER_MPA:.3f}", "MPa"
    if kind == "temperature":
        return f"{number:.1f}", "°C"
    if kind == "opening":
        return f"{number:.1f}", "%"
    if kind == "valve":
        return VALVE_WORDS.get(number, f"{number:g}"), ""
    return f"{number:.4g}", ""


def _sensor_row(name: str, reading: Reading) -> dict:
    text, unit = display_value(name, reading)
    return {
        "name": name,
        "value": text,
        "unit": unit,
        "raw": _finite(reading.value),
        "quality": reading.quality,
        "reason": reading.reason,
    }


def _rounded(value: float | None, digits: int = 4) -> float | None:
    return None if value is None else round(value, digits)


class LiveState:
    """What the page can see: the latest second, the trend so far, the order."""

    def __init__(
        self,
        threshold_mpa: float | None,
        *,
        well_id: str | None,
        dataset_file: str,
        speed: float = DEFAULT_SPEED,
        window=None,
        scatter_factor: float = 0.0,
    ) -> None:
        if window is None:
            self.detector = ScalingDetector(
                threshold_mpa,
                well_id=well_id,
                dataset_file=dataset_file,
                scatter_factor=scatter_factor,
            )
        else:
            self.detector = ScalingDetector(
                threshold_mpa,
                well_id=well_id,
                dataset_file=dataset_file,
                window=window,
                scatter_factor=scatter_factor,
            )
        self.threshold_mpa = threshold_mpa
        self.well_id = well_id
        self.dataset_file = dataset_file
        self.speed = speed
        self._lock = threading.Lock()
        self._sample: Sample | None = None
        self._observation: Observation | None = None
        self._trend: list[list] = []
        self._last_trend_time: datetime | None = None
        self._order_index: int | None = None
        self._done = False
        self._error: str | None = None

    def advance(self, sample: Sample) -> Observation:
        observation = self.detector.update(sample.timestamp, sample.sensors)
        with self._lock:
            self._sample = sample
            self._observation = observation
            last = self._last_trend_time
            if last is None or (sample.timestamp - last).total_seconds() >= TREND_STEP_SECONDS:
                reading = sample.sensors.get(SIGNAL)
                value = None
                if reading is not None and reading.quality == "good":
                    raw = _finite(reading.value)
                    value = None if raw is None else round(raw / PA_PER_MPA, 4)
                self._trend.append([sample.timestamp.isoformat(sep=" "), value])
                self._last_trend_time = sample.timestamp
            if observation.new_order:
                self._order_index = max(len(self._trend) - 1, 0)
        return observation

    def finish(self, error: str | None = None) -> None:
        with self._lock:
            self._done = True
            if error is not None:
                self._error = error

    def snapshot(self, since: int = 0) -> dict:
        with self._lock:
            sample = self._sample
            observation = self._observation
            since = max(0, min(int(since), len(self._trend)))
            trend = [list(point) for point in self._trend[since:]]
            trend_next = len(self._trend)
            order_index = self._order_index
            done = self._done
            error = self._error

        payload = {
            "well": self.well_id,
            "file": self.dataset_file,
            "speed": self.speed,
            "threshold_mpa": self.threshold_mpa,
            "window_hours": self.detector.window.total_seconds() / 3600,
            "done": done,
            "error": error,
            "t": None,
            "sensors": [],
            "signal": None,
            "rise_mpa": None,
            "choke": {"checked": False, "move_pct": None, "suppressed": False},
            "order": None,
            "order_html": None,
            "order_index": order_index,
            "trend": trend,
            "trend_next": trend_next,
        }
        if sample is not None:
            payload["t"] = sample.timestamp.isoformat(sep=" ")
            payload["sensors"] = [_sensor_row(name, sample.sensors[name]) for name in sorted(sample.sensors)]
            signal = sample.sensors.get(SIGNAL)
            if signal is not None:
                raw = _finite(signal.value)
                payload["signal"] = {
                    "name": SIGNAL,
                    "mpa": None if raw is None else round(raw / PA_PER_MPA, 4),
                    "quality": signal.quality,
                    "reason": signal.reason,
                }
        if observation is not None:
            payload["rise_mpa"] = _rounded(observation.rise_mpa)
            payload["choke"] = {
                "checked": observation.choke_checked,
                "move_pct": _rounded(observation.choke_move_pct, 2),
                "suppressed": observation.suppressed,
            }
            if observation.threshold_mpa is not None:
                payload["threshold_mpa"] = observation.threshold_mpa
            if observation.order is not None:
                payload["order"] = observation.order.to_dict()
                payload["order_html"] = observation.order.to_html()
        return payload


def run_replay(
    state: LiveState,
    samples: Iterable[Sample],
    speed: float,
    stop: threading.Event | None = None,
    clock: Callable[[], float] = time.monotonic,
    sleep: Callable[[float], None] = time.sleep,
) -> None:
    """Feed samples to the state, paced so that `speed` data seconds pass per wall second."""
    wall_start = clock()
    first: datetime | None = None
    try:
        for sample in samples:
            if stop is not None and stop.is_set():
                break
            if first is None:
                first = sample.timestamp
            due = wall_start + (sample.timestamp - first).total_seconds() / speed
            wait = due - clock()
            if wait > 0.005:
                sleep(wait)
            state.advance(sample)
    except Exception as error:  # shown on the page instead of dying silently in a thread
        state.finish(f"{type(error).__name__}: {error}")
        return
    state.finish()


class _Handler(BaseHTTPRequestHandler):
    server_version = "well-event/1.0"

    def do_GET(self) -> None:  # noqa: N802 (name fixed by http.server)
        parts = urlsplit(self.path)
        state: LiveState = self.server.state  # type: ignore[attr-defined]
        if parts.path in ("/", "/index.html"):
            self._send(200, "text/html; charset=utf-8", page_html().encode("utf-8"))
        elif parts.path == "/state":
            try:
                since = int(parse_qs(parts.query).get("since", ["0"])[0])
            except ValueError:
                since = 0
            body = json.dumps(state.snapshot(since), allow_nan=False).encode("utf-8")
            self._send(200, "application/json", body)
        elif parts.path == "/order.json":
            order = state.detector.order
            if order is None:
                self._send(404, "application/json", b'{"order": null}')
            else:
                self._send(200, "application/json", order.to_json().encode("utf-8"))
        else:
            self._send(404, "text/plain; charset=utf-8", b"not found")

    def _send(self, status: int, content_type: str, body: bytes) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args: object) -> None:  # noqa: A002
        return


def make_server(state: LiveState, host: str = "127.0.0.1", port: int = 8000) -> ThreadingHTTPServer:
    server = ThreadingHTTPServer((host, port), _Handler)
    server.daemon_threads = True
    server.state = state  # type: ignore[attr-defined]
    return server


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Replay a 3W well file on a plain industrial page.")
    parser.add_argument("path", help="Parquet file, for example data/WELL-00006_20180618103000.parquet")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument(
        "--speed",
        type=float,
        default=DEFAULT_SPEED,
        help="Recorded seconds per wall-clock second. The default plays 37 hours in about 4 minutes.",
    )
    parser.add_argument("--rule", default=str(RULE_PATH), help="Frozen rule to apply.")
    args = parser.parse_args(argv)
    if not args.speed > 0:
        parser.error("--speed must be greater than 0")
    path = Path(args.path)
    if not path.exists():
        parser.error(f"{path} does not exist. Fetch the demo with: python -m well_event")
    try:
        rule = load_rule(Path(args.rule))
    except (FileNotFoundError, ValueError) as error:
        parser.exit(1, f"{error}\n")

    state = LiveState(
        float(rule["threshold_mpa"]),
        well_id=well_id_from_path(path),
        dataset_file=path.name,
        speed=args.speed,
        window=timedelta(hours=float(rule.get("window_hours", 4))),
        scatter_factor=float(rule.get("scatter_factor", 0.0)),
    )
    server = make_server(state, args.host, args.port)
    stop = threading.Event()
    replay = threading.Thread(target=run_replay, args=(state, iter_samples(path), args.speed, stop), daemon=True)
    replay.start()
    host, port = server.server_address[:2]
    print(f"Replaying {path.name} at {args.speed:g}x with threshold {state.threshold_mpa:.3f} MPa.")
    print(f"Open http://{host}:{port}/   (Ctrl+C to stop)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        stop.set()
        server.server_close()


if __name__ == "__main__":
    main()
