from __future__ import annotations

from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse
import argparse
import faulthandler
import json
import re
import shutil
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from genai.web.service import GemmaWebService


STATIC_DIR = ROOT / "web" / "gemma_chat"
# Plan 38: extra static scripts + private mouth keyframes rendered from the fixed avatar (guard-checked, never in git)
STATIC_SCRIPTS = {"/hud.js", "/avatar.js", "/realtime.js", "/pcm-worklet.js"}
MOUTH_DIR = ROOT / "runs" / "plan38" / "avatar" / "mouth"

MAX_JSON_BODY_BYTES = 1 * 1024 * 1024       # 1 MiB
MAX_AUDIO_BODY_BYTES = 25 * 1024 * 1024     # 25 MiB
STREAM_CHUNK_BYTES = 64 * 1024              # 64 KiB
_RANGE_RE = re.compile(r"^bytes=(\d*)-(\d*)$")


class PayloadTooLargeError(ValueError):
    """Raised when an HTTP request Content-Length exceeds the configured limit."""


def _static_content_type(name: str) -> str:
    if name.endswith(".html"):
        return "text/html; charset=utf-8"
    if name.endswith(".js"):
        return "application/javascript; charset=utf-8"
    if name.endswith(".css"):
        return "text/css; charset=utf-8"
    if name.endswith(".mp4"):
        return "video/mp4"
    if name.endswith(".jpg"):
        return "image/jpeg"
    return "application/octet-stream"


class GemmaWebHandler(BaseHTTPRequestHandler):
    server_version = "GemmaWeb/0.1"

    @property
    def app(self) -> GemmaWebService:
        return self.server.app

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path
        if path in {"/", "/index.html"}:
            self._serve_static("index.html")
            return
        if path == "/app.js":
            self._serve_static("app.js")
            return
        if path == "/styles.css":
            self._serve_static("styles.css")
            return
        if path == "/generated_video-3.mp4":
            self._serve_static("generated_video-3.mp4")
            return
        if path == "/avatar.jpg":
            self._serve_static("avatar.jpg")
            return
        if path in STATIC_SCRIPTS:
            self._serve_static(path.lstrip("/"))
            return
        if path.startswith("/avatar/clips/"):
            self._serve_clip(path.removeprefix("/avatar/clips/"))
            return
        if path.startswith("/avatar/mouth/"):
            self._serve_mouth(path.removeprefix("/avatar/mouth/"))
            return
        if path == "/api/thoughts":
            n = int((parse_qs(parsed.query).get("n") or ["20"])[0])
            self._send_json(self.app.thoughts_payload(n))
            return
        if path in {"/mic_check", "/mic_check.html"}:
            self._serve_static("mic_check.html")
            return
        if path == "/api/health":
            self._send_json(self.app.health_payload())
            return
        if path == "/api/life":
            self._send_json(self.app.life_payload())
            return
        if path == "/api/dna":
            self._send_json({"ok": True, **self.app.dna_payload()})
            return
        if path == "/api/profile":  # Plan 40: active persona/voice profile + available ones
            self._send_json(self.app.profile_payload())
            return
        if path == "/api/emotion":
            sid = (parse_qs(parsed.query).get("session_id") or [None])[0]
            self._send_json(self.app.emotion_payload(sid))
            return
        if path.startswith("/api/tts/"):
            try:
                body = self.app.read_tts(path.removeprefix("/api/tts/"))
            except FileNotFoundError:
                self._send_json({"ok": False, "error": "tts_missing"}, status=HTTPStatus.NOT_FOUND)
                return
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "audio/wav")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)
            return
        if path.startswith("/artifacts/asal/"):
            self._serve_life_artifact(path)
            return
        self._send_json(
            {"ok": False, "error": "not_found", "path": path},
            status=HTTPStatus.NOT_FOUND,
        )

    def do_POST(self) -> None:
        if self.path == "/api/transcribe":
            self._handle_transcribe()
            return
        if self.path == "/api/voice_chat":
            self._handle_transcribe(voice_chat=True)
            return
        try:
            payload = self._read_json_body()
            if self.path == "/api/chat":
                response = self.app.chat(
                    payload.get("session_id"),
                    payload.get("message", ""),
                    want_tts=bool(payload.get("tts", False)),
                )
                self._send_json(response)
                return
            if self.path == "/api/mic_check_log":
                self._send_json(self.app.save_mic_check(payload))
                return
            if self.path == "/api/tts":
                self._send_json(self.app.synthesize(payload.get("session_id"), payload.get("text", "")))
                return
            if self.path == "/api/profile":  # Plan 40: {"profile": "yaying"|"digiclone", "voice": optional}
                try:
                    if payload.get("profile"):
                        self._send_json(self.app.apply_profile(str(payload["profile"]), voice=payload.get("voice")))
                    elif payload.get("voice"):
                        self._send_json({"ok": True, "tts": self.app.set_voice(str(payload["voice"])), **self.app.profile_payload()})
                    else:
                        raise ValueError("need 'profile' or 'voice'")
                except (KeyError, ValueError) as exc:
                    raise ValueError(str(exc)) from exc
                return
            if self.path == "/api/reset":
                response = self.app.reset(payload.get("session_id"))
                self._send_json(response)
                return
            self._send_json(
                {"ok": False, "error": "not_found", "path": self.path},
                status=HTTPStatus.NOT_FOUND,
            )
        except PayloadTooLargeError as exc:
            self._send_json(
                {"ok": False, "error": "payload_too_large", "detail": str(exc)},
                status=HTTPStatus.REQUEST_ENTITY_TOO_LARGE,
            )
        except ValueError as exc:
            self._send_json(
                {"ok": False, "error": "bad_request", "detail": str(exc)},
                status=HTTPStatus.BAD_REQUEST,
            )
        except Exception as exc:
            self._send_json(
                {
                    "ok": False,
                    "error": "internal_error",
                    "detail": f"{type(exc).__name__}: {exc}",
                },
                status=HTTPStatus.INTERNAL_SERVER_ERROR,
            )

    def _parse_content_length(self, max_bytes: int) -> int:
        raw_len = self.headers.get("Content-Length", "0")
        try:
            content_length = int(raw_len)
        except ValueError as exc:
            raise ValueError(f"invalid Content-Length: {raw_len!r}") from exc
        if content_length < 0:
            raise ValueError(f"negative Content-Length: {content_length}")
        if content_length > max_bytes:
            raise PayloadTooLargeError(
                f"Content-Length {content_length} exceeds limit of {max_bytes} bytes"
            )
        return content_length

    def _handle_transcribe(self, voice_chat: bool = False) -> None:
        try:
            content_length = self._parse_content_length(MAX_AUDIO_BODY_BYTES)
            if content_length <= 0:
                raise ValueError("audio body is required")
            audio_bytes = self.rfile.read(content_length)
            content_type = self.headers.get("Content-Type", "application/octet-stream")
            session_id = self.headers.get("X-Session-ID")
            if voice_chat:
                response = self.app.voice_chat(session_id, audio_bytes, content_type)
            else:
                response = self.app.transcribe(session_id, audio_bytes, content_type)
            self._send_json(response)
        except PayloadTooLargeError as exc:
            self._send_json(
                {"ok": False, "error": "payload_too_large", "detail": str(exc)},
                status=HTTPStatus.REQUEST_ENTITY_TOO_LARGE,
            )
        except ValueError as exc:
            self._send_json(
                {"ok": False, "error": "bad_request", "detail": str(exc)},
                status=HTTPStatus.BAD_REQUEST,
            )
        except Exception as exc:
            self._send_json(
                {
                    "ok": False,
                    "error": "internal_error",
                    "detail": f"{type(exc).__name__}: {exc}",
                },
                status=HTTPStatus.INTERNAL_SERVER_ERROR,
            )

    def log_message(self, fmt: str, *args) -> None:
        return

    def _stream_file(self, path: Path, content_type: str, cache_control: str | None = None) -> None:
        total_size = path.stat().st_size
        range_header = self.headers.get("Range")
        start = 0
        end = total_size - 1
        status = HTTPStatus.OK

        if range_header:
            match = _RANGE_RE.fullmatch(range_header.strip())
            if not match or total_size == 0:
                self.send_response(HTTPStatus.REQUESTED_RANGE_NOT_SATISFIABLE)
                self.send_header("Content-Range", f"bytes */{total_size}")
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            raw_start, raw_end = match.groups()
            if raw_start == "" and raw_end == "":
                self.send_response(HTTPStatus.REQUESTED_RANGE_NOT_SATISFIABLE)
                self.send_header("Content-Range", f"bytes */{total_size}")
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            if raw_start == "":
                suffix = int(raw_end)
                if suffix <= 0:
                    self.send_response(HTTPStatus.REQUESTED_RANGE_NOT_SATISFIABLE)
                    self.send_header("Content-Range", f"bytes */{total_size}")
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                start = max(0, total_size - suffix)
                end = total_size - 1
            else:
                start = int(raw_start)
                end = int(raw_end) if raw_end != "" else total_size - 1
                if start >= total_size or end < start:
                    self.send_response(HTTPStatus.REQUESTED_RANGE_NOT_SATISFIABLE)
                    self.send_header("Content-Range", f"bytes */{total_size}")
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                end = min(end, total_size - 1)
            status = HTTPStatus.PARTIAL_CONTENT

        length = max(0, end - start + 1) if total_size > 0 else 0
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(length))
        if status == HTTPStatus.PARTIAL_CONTENT:
            self.send_header("Content-Range", f"bytes {start}-{end}/{total_size}")
        if cache_control:
            self.send_header("Cache-Control", cache_control)
        self.end_headers()

        if length == 0:
            return
        try:
            with path.open("rb") as fh:
                if start > 0:
                    fh.seek(start)
                if status == HTTPStatus.OK and start == 0:
                    shutil.copyfileobj(fh, self.wfile, STREAM_CHUNK_BYTES)
                else:
                    remaining = length
                    while remaining > 0:
                        chunk = fh.read(min(STREAM_CHUNK_BYTES, remaining))
                        if not chunk:
                            break
                        self.wfile.write(chunk)
                        remaining -= len(chunk)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def _serve_static(self, asset_name: str) -> None:
        path = STATIC_DIR / asset_name
        if not path.is_file():
            self._send_json(
                {"ok": False, "error": "asset_missing", "asset": asset_name},
                status=HTTPStatus.NOT_FOUND,
            )
            return
        self._stream_file(path, _static_content_type(asset_name), cache_control="no-store")

    def _serve_clip(self, name: str) -> None:
        """Plan 38 J3.1: guard-passed LivePortrait clips of the fixed avatar (web/gemma_chat/clips, private)."""
        clip_dir = STATIC_DIR / "clips"
        path = clip_dir / name
        if not re.fullmatch(r"(?:idle|smile|concerned|talking|yaying_(?:smile|glance|head_tilt|idle_sway|speaking))\.mp4|manifest\.json", name) or not path.is_file():
            self._send_json({"ok": False, "error": "not_found"}, status=HTTPStatus.NOT_FOUND)
            return
        self._stream_file(path, "video/mp4" if name.endswith(".mp4") else "application/json", cache_control="max-age=300")

    def _serve_mouth(self, name: str) -> None:
        path = MOUTH_DIR / name
        if not re.fullmatch(r"k[0-7]\.jpg|manifest\.json", name) or not path.is_file():
            self._send_json({"ok": False, "error": "not_found"}, status=HTTPStatus.NOT_FOUND)
            return
        self._stream_file(path, "image/jpeg" if name.endswith(".jpg") else "application/json", cache_control="max-age=300")

    def _serve_life_artifact(self, path: str) -> None:
        rel = unquote(path.removeprefix("/artifacts/asal/"))
        run_id, sep, asset = rel.partition("/")
        if not sep:
            self._send_json(
                {"ok": False, "error": "artifact_missing", "path": path},
                status=HTTPStatus.NOT_FOUND,
            )
            return
        try:
            body, content_type = self.app.read_life_artifact(run_id, asset)
        except FileNotFoundError:
            self._send_json(
                {"ok": False, "error": "artifact_missing", "path": path},
                status=HTTPStatus.NOT_FOUND,
            )
            return
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _read_json_body(self) -> dict:
        content_length = self._parse_content_length(MAX_JSON_BODY_BYTES)
        raw = self.rfile.read(content_length) if content_length > 0 else b"{}"
        try:
            payload = json.loads(raw.decode("utf-8"))
        except json.JSONDecodeError as exc:
            raise ValueError(f"invalid JSON body: {exc}") from exc
        if not isinstance(payload, dict):
            raise ValueError("JSON body must be an object")
        return payload

    def _send_json(self, payload: dict, status: HTTPStatus = HTTPStatus.OK) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def main() -> int:
    # 2026-10-05: dump all-thread Python stacks on native crashes (SIGSEGV had no traceback before).
    # faulthandler supports one FD; use stderr so the daemon/tmux log captures dumps. Also append a
    # pointer into runs/live_engine/gemma_web_faulthandler.log for operators.
    faulthandler.enable(all_threads=True)
    try:
        fault_path = ROOT / "runs" / "live_engine" / "gemma_web_faulthandler.log"
        fault_path.parent.mkdir(parents=True, exist_ok=True)
        with open(fault_path, "a", encoding="utf-8") as fh:
            fh.write("faulthandler enabled on stderr (daemon log captures dumps)" + "\n")
    except Exception as _fh_exc:  # never block startup
        print(f"faulthandler pointer file failed: {_fh_exc}", file=sys.stderr)

    parser = argparse.ArgumentParser(
        description="Run a local Gemma web chat UI with text input and browser microphone support."
    )
    parser.add_argument("--config", required=True)
    parser.add_argument("--profile")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8080)
    parser.add_argument("--history-turns", type=int, default=6)
    parser.add_argument("--ws-port", type=int, default=None, help="realtime WebSocket port (default: port+1; 0 disables)")
    args = parser.parse_args()

    app = GemmaWebService(
        config_path=args.config,
        profile=args.profile,
        host=args.host,
        port=args.port,
        history_turns=args.history_turns,
    )
    server = ThreadingHTTPServer((args.host, args.port), GemmaWebHandler)
    server.app = app
    ws_port = args.port + 1 if args.ws_port is None else args.ws_port
    if ws_port and app.loop is not None:
        from genai.web.realtime import RealtimeServer
        rt = RealtimeServer(app, host=args.host, port=ws_port)
        rt.warm()
        ok = rt.start()
        app.realtime = rt
        app.ws_port = ws_port if ok else None
        print(f"Realtime WebSocket {'listening on ws://%s:%d/ws/session' % (args.host, ws_port) if ok else 'failed: ' + str(rt.error)}")
    print(f"Gemma web chat listening on http://{args.host}:{args.port}")
    print(f"Run artifacts: {app.run_dir}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping Gemma web chat.")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
