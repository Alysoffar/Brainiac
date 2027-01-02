"""Local server for the Brainiac 3D visualizer and source-file upload flow.

Serves visualizer assets, exposes discovered runtime artifacts, runs the parser for
uploaded business JSON and optional UML, and proxies UnifiedIR to the AI backend.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import re
import socket
import sys
import tempfile
import threading
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from datetime import datetime, timezone
from http import HTTPStatus
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from uuid import uuid4

from pydantic import ValidationError

VISUALIZER_DIR = Path(__file__).resolve().parent
WORKSPACE_ROOT = VISUALIZER_DIR.parent
PARSER_DIR = WORKSPACE_ROOT / "brainiac-parser"
IMPORT_OUTPUT_DIR = Path(
    os.environ.get(
        "BRAINIAC_IMPORT_OUTPUT_DIR",
        str(WORKSPACE_ROOT / "shared_artifacts" / "imports"),
    )
)
BACKEND_URL = os.environ.get("BRAINIAC_BACKEND_URL", "http://127.0.0.1:8000").rstrip("/")
MAX_REQUEST_BYTES = 5 * 1024 * 1024 + 64 * 1024


class InvalidArtifactError(Exception):
    """Raised when uploaded source files cannot be parsed."""


def parse_uploaded_artifact(
    file_name: str | None,
    data: dict[str, Any] | None,
    *,
    uml_file_name: str | None = None,
    uml_text: str | None = None,
) -> dict[str, Any]:
    """Parse an optional business JSON file, UML file, or both into the backend IR."""
    if data is None and uml_text is None:
        raise InvalidArtifactError("Provide a business JSON file, a UML file, or both.")

    parser_main_path = PARSER_DIR / "main.py"
    if not parser_main_path.is_file():
        raise RuntimeError(f"Parser entry point not found: {parser_main_path}")

    parser_dir = str(PARSER_DIR)
    if parser_dir not in sys.path:
        sys.path.insert(0, parser_dir)

    spec = importlib.util.spec_from_file_location("_brainiac_parser_entrypoint", parser_main_path)
    if spec is None or spec.loader is None:
        raise RuntimeError("Could not load the Brainiac parser.")
    parser_module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(parser_module)
    from json_engine.normalizer import NormalizerError
    from json_engine.sanitizer import SanitizerError
    from uml.lexer import LexerError
    from uml.parser import ParserError

    with tempfile.TemporaryDirectory(prefix="brainiac-upload-") as temp_dir:
        input_dir = Path(temp_dir)
        json_path = None
        if data is not None:
            json_path = input_dir / Path(file_name or "uploaded.json").name
            json_path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")

        uml_path = None
        if uml_text is not None:
            uml_path = input_dir / Path(uml_file_name or "uploaded.puml").name
            uml_path.write_text(uml_text, encoding="utf-8")

        try:
            unified_ir = parser_module.run_pipeline(uml_path=uml_path, json_path=json_path)
        except (
            LexerError,
            NormalizerError,
            ParserError,
            SanitizerError,
            ValidationError,
            ValueError,
        ) as exc:
            raise InvalidArtifactError(str(exc)) from exc

    parsed = unified_ir.model_dump(mode="json", exclude_none=True)
    if "data_model" not in parsed:
        parsed["data_model"] = {"entities": [], "relationships": []}
    if "business_ops" not in parsed:
        organization_name = Path(uml_file_name or "uml_organization.puml").stem
        organization_name = organization_name.replace("_", " ").replace("-", " ").strip().title()
        parsed["business_ops"] = {
            "company": {"name": organization_name or "UML Organization", "domain": "general"},
            "roles": [],
            "visibility_policies": [],
            "workflows": [],
        }
    return parsed


def compile_unified_ir(
    unified_ir: dict[str, Any],
    *,
    no_cache: bool = False,
) -> dict[str, Any]:
    """Send parser output to the AI backend and return its compilation response."""
    endpoint = f"{BACKEND_URL}/v1/compile"
    if no_cache:
        endpoint = f"{endpoint}?no_cache=true"
    request = urllib.request.Request(
        endpoint,
        data=json.dumps(unified_ir).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=120) as response:
        compiled = json.loads(response.read().decode("utf-8"))
    save_import_outputs(unified_ir, compiled)
    return compiled


def save_import_outputs(
    unified_ir: dict[str, Any],
    compiled: dict[str, Any],
) -> Path:
    """Persist the parsed IR, signed agent blueprint, and runtime for one import."""
    business_ops = unified_ir.get("business_ops")
    company = business_ops.get("company") if isinstance(business_ops, dict) else None
    company_name = company.get("name") if isinstance(company, dict) else None
    if not isinstance(company_name, str) or not company_name.strip():
        raise RuntimeError("Parsed UnifiedIR is missing the company name.")

    company_stem = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', "_", company_name.strip())
    company_stem = re.sub(r"[\s_]+", "_", company_stem).strip(" ._")[:80].rstrip(" ._")
    if not company_stem:
        raise RuntimeError("Company name cannot be used for output filenames.")

    runtime = compiled.get("runtime")
    if not isinstance(runtime, dict):
        raise RuntimeError("AI backend response did not contain a runtime artifact.")
    manifest = compiled.get("manifest")
    signature = compiled.get("signature")
    if not isinstance(manifest, dict) or not isinstance(signature, str):
        raise RuntimeError("AI backend response did not contain a signed agent blueprint.")

    import_id = f"{datetime.now(timezone.utc):%Y%m%dT%H%M%SZ}_{uuid4().hex}"
    output_dir = IMPORT_OUTPUT_DIR / f"{company_stem}_{import_id}"
    output_dir.mkdir(parents=True, exist_ok=False)
    (output_dir / f"{company_stem}_unified_ir.json").write_text(
        json.dumps(unified_ir, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    (output_dir / f"{company_stem}_agent_blueprint.json").write_text(
        json.dumps(
            {"manifest": manifest, "signature": signature},
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    (output_dir / f"{company_stem}_runtime.json").write_text(
        json.dumps(runtime, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return output_dir


def delete_compilation(organization_name: str, cache_key: str) -> dict[str, Any]:
    """Request deletion of one saved compilation from the AI backend."""
    request = urllib.request.Request(
        f"{BACKEND_URL}/v1/compilation",
        data=json.dumps(
            {"organization_name": organization_name, "cache_key": cache_key}
        ).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="DELETE",
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.loads(response.read().decode("utf-8"))


def delete_discovered_artifact(label: str) -> dict[str, Any]:
    """Delete one artifact only if it is currently discoverable by the visualizer."""
    match = next(
        (item for item in discover_artifacts() if item["label"] == label),
        None,
    )
    if match is None:
        raise FileNotFoundError(f"No discovered artifact with label='{label}'.")

    target_path: Path = match["_path"]
    target_path.unlink()
    return {
        "deleted": True,
        "label": match["label"],
        "artifacts": [
            {"id": item["id"], "label": item["label"], "kind": item["kind"]}
            for item in discover_artifacts()
        ],
    }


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

    def do_POST(self) -> None:
        parsed_request = urllib.parse.urlparse(self.path)
        route = parsed_request.path
        if route not in {
            "/api/parse",
            "/api/compile",
            "/api/delete",
            "/api/artifact/delete",
        }:
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "Not found."})
            return

        try:
            content_length = int(self.headers.get("Content-Length", "0"))
            if content_length <= 0:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Request body is required."})
                return
            if content_length > MAX_REQUEST_BYTES:
                self._send_json(
                    HTTPStatus.REQUEST_ENTITY_TOO_LARGE,
                    {"error": "Request must contain a JSON body no larger than 5 MB."},
                )
                return
            payload = json.loads(self.rfile.read(content_length))

            if route == "/api/parse":
                if not isinstance(payload, dict):
                    self._send_json(
                        HTTPStatus.BAD_REQUEST,
                        {"error": "Expected an object containing jsonFile, umlFile, or both."},
                    )
                    return
                json_file = payload.get("jsonFile")
                uml_file = payload.get("umlFile")
                if json_file is None and uml_file is None:
                    self._send_json(
                        HTTPStatus.BAD_REQUEST,
                        {"error": "Provide a business JSON file, a UML file, or both."},
                    )
                    return
                if json_file is not None and (
                    not isinstance(json_file, dict) or not isinstance(json_file.get("data"), dict)
                ):
                    self._send_json(
                        HTTPStatus.BAD_REQUEST,
                        {"error": "jsonFile must contain a fileName and a JSON object in data."},
                    )
                    return
                if uml_file is not None and (
                    not isinstance(uml_file, dict) or not isinstance(uml_file.get("text"), str)
                ):
                    self._send_json(
                        HTTPStatus.BAD_REQUEST,
                        {"error": "umlFile must contain a fileName and UML text in text."},
                    )
                    return

                result = {
                    "unifiedIr": parse_uploaded_artifact(
                        json_file.get("fileName") if json_file else None,
                        json_file.get("data") if json_file else None,
                        uml_file_name=uml_file.get("fileName") if uml_file else None,
                        uml_text=uml_file.get("text") if uml_file else None,
                    )
                }
            elif route == "/api/delete":
                if (
                    not isinstance(payload, dict)
                    or not isinstance(payload.get("organizationName"), str)
                    or not isinstance(payload.get("cacheKey"), str)
                ):
                    self._send_json(
                        HTTPStatus.BAD_REQUEST,
                        {"error": "Expected organizationName and cacheKey fields."},
                    )
                    return
                result = delete_compilation(
                    payload["organizationName"],
                    payload["cacheKey"],
                )
            elif route == "/api/artifact/delete":
                if not isinstance(payload, dict) or not isinstance(payload.get("label"), str):
                    self._send_json(
                        HTTPStatus.BAD_REQUEST,
                        {"error": "Expected a discovered artifact label."},
                    )
                    return
                result = delete_discovered_artifact(payload["label"])
            else:
                if not isinstance(payload, dict):
                    self._send_json(
                        HTTPStatus.BAD_REQUEST,
                        {"error": "UnifiedIR must be a JSON object."},
                    )
                    return
                no_cache_values = urllib.parse.parse_qs(parsed_request.query).get(
                    "no_cache", ["false"]
                )
                no_cache_value = no_cache_values[0].lower()
                if no_cache_value not in {"true", "false"}:
                    self._send_json(
                        HTTPStatus.BAD_REQUEST,
                        {"error": "no_cache must be either true or false."},
                    )
                    return
                result = compile_unified_ir(payload, no_cache=no_cache_value == "true")

            self._send_json(HTTPStatus.OK, result)
        except (json.JSONDecodeError, UnicodeDecodeError, ValueError) as exc:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": f"Invalid request: {exc}"})
        except InvalidArtifactError as exc:
            self._send_json(HTTPStatus.UNPROCESSABLE_ENTITY, {"error": str(exc)})
        except FileNotFoundError as exc:
            self._send_json(HTTPStatus.NOT_FOUND, {"error": str(exc)})
        except urllib.error.HTTPError as exc:
            try:
                backend_error = json.loads(exc.read().decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                backend_error = {"error": f"AI backend returned HTTP {exc.code}."}
            self._send_json(HTTPStatus(exc.code), backend_error)
        except urllib.error.URLError as exc:
            self._send_json(
                HTTPStatus.BAD_GATEWAY,
                {"error": f"Could not reach the AI backend at {BACKEND_URL}: {exc.reason}"},
            )
        except Exception as exc:
            self.log_error("Pipeline request failed: %s", exc)
            self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": str(exc)})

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
        print(
            "No default artifacts found yet — import business JSON, UML, "
            "or a runtime snapshot in the browser."
        )
    print(f"AI backend: {BACKEND_URL}")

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
