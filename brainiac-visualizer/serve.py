"""Lightweight local HTTP server for the Trusted Brainiac 3D Solar-System Visualizer.

Serves static ES modules from `brainiac-visualizer/` and safely exposes discovered
sibling JSON artifacts (`spawned_snapshot.json` / `bootstrapped_runtime.json`) over
read-only `/api/artifacts` endpoints so the browser opens directly into the 3D topology.
"""
from __future__ import annotations

import argparse
import json
import socket
import threading
import urllib.parse
import webbrowser
from http import HTTPStatus
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

VISUALIZER_DIR = Path(__file__).resolve().parent
WORKSPACE_ROOT = VISUALIZER_DIR.parent


def discover_artifacts() -> list[dict[str, Any]]:
    """Discover spawned_snapshot.json and bootstrapped_runtime.json files in the workspace."""
    candidates: list[Path] = []
    search_roots = [
        VISUALIZER_DIR,
        WORKSPACE_ROOT / "brainiac-agents",
        WORKSPACE_ROOT / "brainiac-backend" / "artifacts",
    ]

    for root in search_roots:
        if not root.is_dir():
            continue
        for pattern in ("*snapshot*.json", "*bootstrapped_runtime*.json"):
            candidates.extend(sorted(root.rglob(pattern)))

    # Prefer spawned_snapshot.json over raw bootstrapped_runtime.json
    candidates.sort(key=lambda p: (0 if "snapshot" in p.name.lower() else 1, str(p)))

    seen: set[Path] = set()
    entries: list[dict[str, Any]] = []
    for path in candidates:
        resolved = path.resolve()
        if resolved in seen or not resolved.is_file():
            continue
        seen.add(resolved)
        rel = resolved.relative_to(WORKSPACE_ROOT).as_posix()
        kind = "spawned_snapshot" if "snapshot" in resolved.name.lower() else "bootstrapped_runtime"
        entries.append(
            {
                "id": str(len(entries)),
                "label": rel,
                "kind": kind,
                "_path": resolved,
            }
        )
    return entries


class VisualizerRequestHandler(SimpleHTTPRequestHandler):
    """Serves visualizer static assets and whitelisted workspace JSON artifacts."""

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, directory=str(VISUALIZER_DIR), **kwargs)

    def end_headers(self) -> None:
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def do_GET(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path == "/api/artifacts":
            self._handle_list_artifacts()
            return
        if parsed.path == "/api/artifact":
            params = urllib.parse.parse_qs(parsed.query)
            requested_id = params.get("id", ["0"])[0]
            self._handle_get_artifact(requested_id)
            return
        super().do_GET()

    def _handle_list_artifacts(self) -> None:
        public_items = [
            {"id": item["id"], "label": item["label"], "kind": item["kind"]}
            for item in discover_artifacts()
        ]
        self._send_json(HTTPStatus.OK, {"artifacts": public_items})

    def _handle_get_artifact(self, artifact_id: str) -> None:
        items = discover_artifacts()
        match = next((item for item in items if item["id"] == artifact_id), None)
        if match is None:
            self._send_json(
                HTTPStatus.NOT_FOUND,
                {"error": f"No discovered artifact with id='{artifact_id}'."},
            )
            return

        target_path: Path = match["_path"]
        try:
            payload = json.loads(target_path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            self._send_json(
                HTTPStatus.INTERNAL_SERVER_ERROR,
                {"error": f"Failed to read artifact: {exc}"},
            )
            return

        self._send_json(
            HTTPStatus.OK,
            {
                "meta": {"id": match["id"], "label": match["label"], "kind": match["kind"]},
                "data": payload,
            },
        )

    def _send_json(self, status: HTTPStatus, payload: dict[str, Any]) -> None:
        raw = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)


def _pick_port(host: str, preferred_port: int) -> int:
    for port in range(preferred_port, preferred_port + 20):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            if sock.connect_ex((host, port)) != 0:
                return port
    return preferred_port


def main() -> None:
    parser = argparse.ArgumentParser(description="Launch the Brainiac 3D Solar-System Visualizer.")
    parser.add_argument("--host", default="127.0.0.1", help="Bind host (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8765, help="Preferred port (default: 8765)")
    parser.add_argument(
        "--no-browser",
        action="store_true",
        help="Start server without auto-opening the browser.",
    )
    args = parser.parse_args()

    port = _pick_port(args.host, args.port)
    url = f"http://{args.host}:{port}"

    server = ThreadingHTTPServer((args.host, port), VisualizerRequestHandler)
    print(f"Brainiac 3D Solar-System Visualizer running at: {url}")
    discovered = discover_artifacts()
    if discovered:
        print(f"Auto-discovered {len(discovered)} artifact(s) (default: {discovered[0]['label']})")
    else:
        print("No default artifacts found yet — drag & drop any JSON snapshot into the browser.")

    if not args.no_browser:
        threading.Timer(0.4, lambda: webbrowser.open(url)).start()

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down visualizer server.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
