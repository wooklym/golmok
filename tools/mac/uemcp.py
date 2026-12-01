"""uemcp: a small stdlib-only client for the agent editor's Unreal MCP server (tools/mac/agent-editor.sh).

It speaks MCP streamable HTTP (JSON-RPC over POST) to http://127.0.0.1:18765/mcp and nothing else. Before
every request it checks that the process listening on the port is the agent editor PID that agent-editor.sh
recorded, so it never talks to another editor (for example the owner's). Runbook:
docs/runbooks/mac-agent-editor.md.

Usage (from the worktree that runs the agent editor):
  python3 tools/mac/uemcp.py ping
  python3 tools/mac/uemcp.py tools                      # tools/list (with tool search on: 3 meta tools)
  python3 tools/mac/uemcp.py toolsets                   # list_toolsets (the real toolsets)
  python3 tools/mac/uemcp.py describe <Toolset>         # describe_toolset
  python3 tools/mac/uemcp.py call <Toolset.Tool> '<json args>' [--save-image out.png]
  python3 tools/mac/uemcp.py raw <mcp tool name> '<json args>' [--save-image out.png]
  python3 tools/mac/uemcp.py capture out.png [--camera '<transform json>']   # CaptureViewport, overlays off

`call` goes through the server's call_tool meta tool; `raw` calls an MCP tool by its own name.
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import subprocess
import sys
import urllib.request
from pathlib import Path

HOST = "127.0.0.1"
PORT = 18765
URL = f"http://{HOST}:{PORT}/mcp"
PROTOCOL_VERSION = "2025-11-25"
REPO = Path(__file__).resolve().parents[2]
# No proxy, ever: urlopen would follow HTTP_PROXY/http_proxy even for 127.0.0.1 (PR #275 review).
OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))
PID_FILE = REPO / "unreal" / "Golmok" / "Saved" / "AgentUser" / "agent-editor.pid"


class UemcpError(RuntimeError):
    pass


def check_url(url: str) -> str:
    """Only the agent editor's loopback endpoint is allowed."""
    if url != URL:
        raise UemcpError(f"refusing URL {url!r}: only {URL} (the agent editor) is allowed")
    return url


def parse_lsof_pids(text: str) -> list[int]:
    """PIDs from `lsof -t` output (one per line)."""
    return [int(line) for line in text.split() if line.strip().isdigit()]


def listener_pids(port: int = PORT) -> list[int]:
    out = subprocess.run(
        ["lsof", "-nP", "-t", f"-iTCP:{port}", "-sTCP:LISTEN"],
        capture_output=True,
        text=True,
        check=False,
    ).stdout
    return parse_lsof_pids(out)


def recorded_pid(pid_file: Path = PID_FILE) -> int | None:
    try:
        text = pid_file.read_text(encoding="utf-8").strip()
    except OSError:
        return None
    return int(text) if text.isdigit() else None


def check_listener(listeners: list[int], recorded: int | None) -> int:
    """The port must have exactly one listener and it must be the recorded agent editor PID."""
    if recorded is None:
        raise UemcpError(
            f"no agent editor PID recorded in {PID_FILE}; start it with tools/mac/agent-editor.sh"
        )
    if not listeners:
        raise UemcpError(f"nothing listens on {HOST}:{PORT} (agent editor PID {recorded} still loading?)")
    if set(listeners) != {recorded}:
        raise UemcpError(
            f"port {PORT} listener PID(s) {listeners} != recorded agent editor PID {recorded}; refusing"
        )
    return recorded


def call_tool_args(tool: str, arguments: dict) -> dict:
    """call_tool parameters for "Toolset.Tool" (split at the last dot) or a bare top-level tool name."""
    if not isinstance(arguments, dict):
        raise UemcpError("tool arguments must be a JSON object")
    toolset, dot, name = tool.rpartition(".")
    params: dict = {"tool_name": name if dot else tool, "arguments": arguments}
    if dot:
        if not toolset or not name:
            raise UemcpError(f"bad tool name {tool!r}: expected Toolset.Tool")
        params["toolset_name"] = toolset
    return params


def _is_image(node: object) -> bool:
    return (
        isinstance(node, dict)
        and isinstance(node.get("data"), str)
        and str(node.get("mimeType", "")).startswith("image/")
    )


def _walk_images(node: object, found: list[tuple[str, bytes]]) -> object:
    """Collect {mimeType: image/*, data: base64} dicts anywhere in node; return node with data elided."""
    if _is_image(node):
        found.append((node["mimeType"], base64.b64decode(node["data"])))
        return {**node, "data": f"<{len(node['data'])} base64 chars>"}
    if isinstance(node, dict):
        return {k: _walk_images(v, found) for k, v in node.items()}
    if isinstance(node, list):
        return [_walk_images(v, found) for v in node]
    return node


def split_images(result: dict) -> tuple[dict, list[tuple[str, bytes]]]:
    """(printable result, images) for a tools/call result.

    Images come either as MCP image content items or, for EditorAppToolset.CaptureViewport in UE 5.8.4, inside
    the JSON text item as returnValue.image {mimeType, data} (확인 2026-12-02). Text items holding JSON are
    decoded so their images can be found and elided.
    """
    found: list[tuple[str, bytes]] = []
    items = []
    for item in result.get("content", []) or []:
        if isinstance(item, dict) and item.get("type") == "text":
            try:
                decoded = json.loads(item.get("text", ""))
            except ValueError:
                items.append(item)
                continue
            items.append({**item, "text": _walk_images(decoded, found)})
        elif isinstance(item, dict) and item.get("type") == "image" and "data" in item:
            found.append((item.get("mimeType", ""), base64.b64decode(item["data"])))
            items.append({**item, "data": f"<{len(item['data'])} base64 chars>"})
        else:
            items.append(item)
    out = dict(result)
    if "content" in result:
        out["content"] = items
    return out, found


class Client:
    def __init__(self, url: str = URL, timeout: float = 600.0) -> None:
        self.url = check_url(url)
        self.timeout = timeout
        self.session: str | None = None
        self.version = PROTOCOL_VERSION
        self._next_id = 1

    def _post(self, body: dict) -> dict | None:
        check_listener(listener_pids(), recorded_pid())
        req = urllib.request.Request(self.url, data=json.dumps(body).encode(), method="POST")
        req.add_header("Content-Type", "application/json")
        req.add_header("Accept", "application/json, text/event-stream")
        if self.session:
            req.add_header("Mcp-Session-Id", self.session)
            req.add_header("Mcp-Protocol-Version", self.version)
        with OPENER.open(req, timeout=self.timeout) as resp:
            if body.get("method") == "initialize":
                self.session = resp.headers.get("Mcp-Session-Id")
            raw = resp.read().decode("utf-8")
        return json.loads(raw) if raw.strip() else None

    def request(self, method: str, params: dict | None = None) -> dict:
        self._next_id += 1
        reply = self._post({"jsonrpc": "2.0", "id": self._next_id, "method": method, "params": params or {}})
        if reply is None:
            raise UemcpError(f"{method}: empty reply")
        if "error" in reply:
            raise UemcpError(f"{method}: {json.dumps(reply['error'], ensure_ascii=False)}")
        return reply["result"]

    def open(self) -> dict:
        result = self.request(
            "initialize",
            {
                "protocolVersion": PROTOCOL_VERSION,
                "capabilities": {},
                "clientInfo": {"name": "golmok-uemcp", "version": "1"},
            },
        )
        self.version = result.get("protocolVersion", PROTOCOL_VERSION)
        self._post({"jsonrpc": "2.0", "method": "notifications/initialized"})
        return result

    def close(self) -> None:
        if not self.session:
            return
        check_listener(listener_pids(), recorded_pid())
        req = urllib.request.Request(self.url, method="DELETE")
        req.add_header("Mcp-Session-Id", self.session)
        try:
            OPENER.open(req, timeout=10).close()
        except OSError:
            pass
        self.session = None

    def call(self, name: str, arguments: dict) -> dict:
        return self.request("tools/call", {"name": name, "arguments": arguments})


CAPTURE_TOOL = "EditorToolset.EditorAppToolset.CaptureViewport"
CAMERA_TOOL = "EditorToolset.EditorAppToolset.GetCameraTransform"
# UE 5.8.4 CaptureViewport refuses a call without captureTransform and annotations (확인 2026-12-02);
# zero spacing and label distance switch both overlays off.
NO_ANNOTATIONS = {
    "gridSpacing": 0,
    "gridExtent": 0,
    "gridHeight": 0,
    "maxLabelDistance": 0,
    "classFilter": {"refPath": "/Script/Engine.Actor"},
    "maxLabels": 0,
}


def capture_args(transform: dict, annotations: dict | None = None) -> dict:
    """CaptureViewport arguments for a camera transform ({location, rotation, scale})."""
    return {"captureTransform": transform, "annotations": annotations or NO_ANNOTATIONS, "bShowUI": False}


def returned_value(result: dict) -> object:
    """returnValue of a toolset call result (JSON text item), or None."""
    for item in result.get("content", []) or []:
        if isinstance(item, dict) and item.get("type") == "text":
            try:
                return json.loads(item.get("text", "")).get("returnValue")
            except (ValueError, AttributeError):
                return None
    return None


def _print(obj: object) -> None:
    print(json.dumps(obj, indent=1, ensure_ascii=False))


def _emit_result(result: dict, save_image: str | None) -> int:
    printable, images = split_images(result)
    if save_image:
        if not images:
            print("uemcp: the result has no image content", file=sys.stderr)
        for i, (_mime, data) in enumerate(images):
            path = Path(save_image) if i == 0 else Path(save_image).with_stem(f"{Path(save_image).stem}-{i}")
            path.write_bytes(data)
            print(f"uemcp: saved {path} ({len(data)} bytes)", file=sys.stderr)
    _print(printable)
    return 1 if result.get("isError") else 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="uemcp", description=__doc__.split("\n")[0])
    ap.add_argument("--url", default=URL, help=f"must be {URL}")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("ping")
    sub.add_parser("tools")
    sub.add_parser("toolsets")
    d = sub.add_parser("describe")
    d.add_argument("toolset")
    for name in ("call", "raw"):
        c = sub.add_parser(name)
        c.add_argument("tool")
        c.add_argument("args", nargs="?", default="{}")
        c.add_argument("--save-image")
    cap = sub.add_parser("capture", help="CaptureViewport from the current (or given) camera into a PNG")
    cap.add_argument("out")
    cap.add_argument("--camera", help="JSON transform {location, rotation, scale}; default: current camera")
    a = ap.parse_args(argv)

    try:
        client = Client(a.url)
        info = client.open()
        try:
            if a.cmd == "ping":
                server = info.get("serverInfo", {})
                print(f"uemcp: OK {server.get('name')} {server.get('version')} protocol {client.version}")
                return 0
            if a.cmd == "tools":
                _print(client.request("tools/list"))
                return 0
            if a.cmd == "toolsets":
                return _emit_result(client.call("list_toolsets", {}), None)
            if a.cmd == "describe":
                return _emit_result(client.call("describe_toolset", {"toolset_name": a.toolset}), None)
            if a.cmd == "capture":
                if a.camera:
                    camera = json.loads(a.camera)
                else:
                    camera = returned_value(client.call("call_tool", call_tool_args(CAMERA_TOOL, {})))
                if not isinstance(camera, dict):
                    raise UemcpError("could not read the viewport camera")
                return _emit_result(
                    client.call("call_tool", call_tool_args(CAPTURE_TOOL, capture_args(camera))), a.out
                )
            args = json.loads(a.args)
            if a.cmd == "call":
                result = client.call("call_tool", call_tool_args(a.tool, args))
            else:
                result = client.call(a.tool, args)
            return _emit_result(result, a.save_image)
        finally:
            client.close()
    except (UemcpError, OSError, ValueError) as exc:
        print(f"uemcp: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    os.environ.setdefault("PYTHONIOENCODING", "utf-8")
    sys.exit(main())
