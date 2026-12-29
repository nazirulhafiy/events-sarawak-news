"""Headless Chrome DevTools Protocol helper using only the standard library."""
from __future__ import annotations

import json
import os
import shutil
import socket
import subprocess
import time
import urllib.request
from base64 import b64encode
from hashlib import sha1
from pathlib import Path


def chrome_bin() -> str:
    for name in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser"):
        path = shutil.which(name)
        if path:
            return path
    raise unittest_skip_or_fail()


def unittest_skip_or_fail() -> str:
    raise FileNotFoundError("Google Chrome is required for browser tests")


class WebSocket:
    def __init__(self, url: str):
        if not url.startswith("ws://"):
            raise RuntimeError(f"unsupported websocket url {url}")
        hostport, _, path = url[5:].partition("/")
        host, _, port = hostport.partition(":")
        self.sock = socket.create_connection((host, int(port or "80")), timeout=15)
        key = b64encode(os.urandom(16)).decode()
        request = (
            f"GET /{path} HTTP/1.1\r\n"
            f"Host: {hostport}\r\n"
            "Upgrade: websocket\r\n"
            "Connection: Upgrade\r\n"
            f"Sec-WebSocket-Key: {key}\r\n"
            "Sec-WebSocket-Version: 13\r\n"
            "\r\n"
        )
        self.sock.sendall(request.encode())
        buf = b""
        while b"\r\n\r\n" not in buf:
            chunk = self.sock.recv(4096)
            if not chunk:
                raise RuntimeError("websocket handshake failed")
            buf += chunk
        accept = b64encode(sha1((key + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11").encode()).digest()).decode()
        if accept not in buf.decode("latin1"):
            raise RuntimeError(buf.decode("latin1", "replace"))
        self.sock.settimeout(20)
        self._id = 0

    def close(self) -> None:
        try:
            self.sock.close()
        except OSError:
            pass

    def _send(self, payload: dict) -> None:
        data = json.dumps(payload).encode()
        header = bytearray([0x81])
        length = len(data)
        if length < 126:
            header.append(0x80 | length)
        elif length < 65536:
            header.append(0x80 | 126)
            header.extend(length.to_bytes(2, "big"))
        else:
            header.append(0x80 | 127)
            header.extend(length.to_bytes(8, "big"))
        mask = os.urandom(4)
        header.extend(mask)
        masked = bytes(byte ^ mask[i % 4] for i, byte in enumerate(data))
        self.sock.sendall(header + masked)

    def _recv(self) -> dict:
        def recvn(count: int) -> bytes:
            buf = b""
            while len(buf) < count:
                chunk = self.sock.recv(count - len(buf))
                if not chunk:
                    raise RuntimeError("websocket closed")
                buf += chunk
            return buf

        while True:
            first, second = recvn(2)
            opcode = first & 0x0F
            masked = second & 0x80
            length = second & 0x7F
            if length == 126:
                length = int.from_bytes(recvn(2), "big")
            elif length == 127:
                length = int.from_bytes(recvn(8), "big")
            mask = recvn(4) if masked else b""
            data = recvn(length)
            if masked:
                data = bytes(byte ^ mask[i % 4] for i, byte in enumerate(data))
            if opcode == 0x8:
                raise RuntimeError("websocket closed by peer")
            if opcode == 0x1:
                return json.loads(data.decode())

    def call(self, method: str, timeout: float = 20, **params):
        self._id += 1
        msg_id = self._id
        self._send({"id": msg_id, "method": method, "params": params})
        deadline = time.time() + timeout
        while time.time() < deadline:
            message = self._recv()
            if message.get("id") == msg_id:
                if "error" in message:
                    raise RuntimeError(f"{method}: {message['error']}")
                return message.get("result", {})
        raise TimeoutError(method)


def wait_http(url: str, tries: int = 80) -> None:
    last = None
    for _ in range(tries):
        try:
            urllib.request.urlopen(url, timeout=0.3).read()
            return
        except Exception as exc:  # noqa: BLE001
            last = exc
            time.sleep(0.1)
    raise RuntimeError(f"{url} not ready: {last}")


class ChromePage:
    def __init__(self, proc: subprocess.Popen, ws: WebSocket, user_dir: str):
        self.proc = proc
        self.ws = ws
        self.user_dir = user_dir

    def close(self) -> None:
        self.ws.close()
        self.proc.terminate()
        try:
            self.proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            self.proc.kill()
        shutil.rmtree(self.user_dir, ignore_errors=True)

    def freeze_clock(self, iso_utc: str) -> None:
        source = f"""
          (() => {{
            const FIXED = Date.parse({json.dumps(iso_utc)});
            const RealDate = Date;
            Date = class extends RealDate {{
              constructor(...args) {{
                if (args.length === 0) super(FIXED);
                else super(...args);
              }}
              static now() {{ return FIXED; }}
            }};
            Date.parse = RealDate.parse.bind(RealDate);
            Date.UTC = RealDate.UTC.bind(RealDate);
          }})();
        """
        self.ws.call("Page.addScriptToEvaluateOnNewDocument", source=source)

    def disable_javascript(self) -> None:
        self.ws.call("Emulation.setScriptExecutionDisabled", value=True)

    def set_viewport(self, width: int, height: int, scale: float = 1, mobile: bool = False) -> None:
        self.ws.call(
            "Emulation.setDeviceMetricsOverride",
            width=width,
            height=height,
            deviceScaleFactor=scale,
            mobile=mobile,
        )

    def goto(self, url: str, wait: float = 0.8) -> None:
        self.ws.call("Page.navigate", url=url)
        time.sleep(wait)

    def eval(self, expression: str):
        result = self.ws.call(
            "Runtime.evaluate",
            expression=expression,
            returnByValue=True,
            awaitPromise=True,
        )
        if result.get("exceptionDetails"):
            raise RuntimeError(result["exceptionDetails"])
        return result.get("result", {}).get("value")

    def screenshot_png(self) -> bytes:
        data = self.ws.call("Page.captureScreenshot", format="png", fromSurface=True)
        from base64 import b64decode
        return b64decode(data["data"])


def launch(port: int) -> ChromePage:
    user_dir = f"/tmp/events-chrome-{port}-{os.getpid()}"
    shutil.rmtree(user_dir, ignore_errors=True)
    Path(user_dir).mkdir(parents=True, exist_ok=True)
    proc = subprocess.Popen(
        [
            chrome_bin(),
            "--headless=new",
            "--disable-gpu",
            "--no-sandbox",
            "--disable-dev-shm-usage",
            f"--remote-debugging-port={port}",
            f"--user-data-dir={user_dir}",
            "about:blank",
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    wait_http(f"http://127.0.0.1:{port}/json/version")
    with urllib.request.urlopen(f"http://127.0.0.1:{port}/json/list", timeout=5) as response:
        pages = json.loads(response.read().decode())
    page = next(item for item in pages if item.get("type") == "page")
    ws = WebSocket(page["webSocketDebuggerUrl"])
    ws.call("Page.enable")
    ws.call("Runtime.enable")
    return ChromePage(proc, ws, user_dir)
