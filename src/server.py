#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Nuwax 模型 API 转发服务（零依赖，仅用 Python 标准库）

对外提供 OpenAI 兼容接口，内部转发到 Nuwax 模型代理（Anthropic Messages API）。

对外路由:
    GET  /health                 健康检查
    GET  /v1/models              模型列表（OpenAI 格式）
    POST /v1/chat/completions    OpenAI 兼容对话（支持 stream）
    POST /v1/messages            Anthropic 原生格式直通（支持 stream）
    GET  /                       说明页

鉴权:
    请求头 Authorization: Bearer <PROXY_TOKEN>
    或     x-api-key: <PROXY_TOKEN>
    /health 与 / 不鉴权。

上游:
    ANTHROPIC_BASE_URL / ANTHROPIC_API_KEY / ANTHROPIC_MODEL 环境变量
"""

import json
import os
import random
import socket
import string
import sys
import time
import urllib.error
import urllib.request
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

# ----------------------------------------------------------------------------
# 配置
# ----------------------------------------------------------------------------
UPSTREAM = os.environ.get(
    "ANTHROPIC_BASE_URL", "https://nuwax-api.nuwao.com/api/proxy/model"
).rstrip("/")
UPSTREAM_KEY = os.environ.get("ANTHROPIC_API_KEY", "")
DEFAULT_MODEL = os.environ.get("ANTHROPIC_MODEL", "deepseek-v4.1-flash-1017")
HOST = os.environ.get("HOST", "0.0.0.0")
PORT = int(os.environ.get("PORT", "8080"))
TIMEOUT = int(os.environ.get("UPSTREAM_TIMEOUT", "300"))

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
TOKEN_FILE = os.path.join(BASE_DIR, "token.txt")


def load_or_create_token() -> str:
    """优先用环境变量；否则读取/生成 token.txt，保证重启后 token 不变。"""
    env_token = os.environ.get("PROXY_TOKEN", "").strip()
    if env_token:
        return env_token
    if os.path.exists(TOKEN_FILE):
        with open(TOKEN_FILE, "r", encoding="utf-8") as f:
            t = f.read().strip()
            if t:
                return t
    alphabet = string.ascii_letters + string.digits
    token = "sk-proxy-" + "".join(random.choices(alphabet, k=32))
    with open(TOKEN_FILE, "w", encoding="utf-8") as f:
        f.write(token)
    os.chmod(TOKEN_FILE, 0o600)
    return token


PROXY_TOKEN = load_or_create_token()

# 对外展示的模型：真实可用模型 + 若干别名（别名同样指向 DEFAULT_MODEL）
MODELS = [
    DEFAULT_MODEL,
    "deepseek-v4.1-flash",
    "deepseek-chat",
]


# ----------------------------------------------------------------------------
# 工具函数
# ----------------------------------------------------------------------------
def now() -> int:
    return int(time.time())


def log(*args):
    print(f"[{time.strftime('%H:%M:%S')}]", *args, flush=True)


def to_text(content) -> str:
    """把 OpenAI 的 content（str 或数组）拼成纯文本。"""
    if content is None:
        return ""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for item in content:
            if isinstance(item, dict):
                if item.get("type") == "text":
                    parts.append(item.get("text", ""))
                elif "text" in item:
                    parts.append(str(item["text"]))
            elif isinstance(item, str):
                parts.append(item)
        return "\n".join(p for p in parts if p)
    return str(content)


def openai_to_anthropic(body: dict) -> dict:
    """OpenAI chat.completions 请求体 -> Anthropic messages 请求体。"""
    messages = body.get("messages") or []
    system_parts = []
    converted = []

    for m in messages:
        role = m.get("role", "user")
        text = to_text(m.get("content"))
        if role == "system":
            system_parts.append(text)
        elif role in ("user", "assistant"):
            # Anthropic 要求 user/assistant 交替，合并相邻同角色
            if converted and converted[-1]["role"] == role:
                converted[-1]["content"] += "\n" + text
            else:
                converted.append({"role": role, "content": text})
        elif role == "tool":
            # 简单适配：tool 结果当作 user 文本
            if converted and converted[-1]["role"] == "user":
                converted[-1]["content"] += "\n" + text
            else:
                converted.append({"role": "user", "content": text})
        else:
            converted.append({"role": "user", "content": text})

    if not converted:
        converted = [{"role": "user", "content": "hi"}]
    if converted[0]["role"] != "user":
        converted.insert(0, {"role": "user", "content": "continue"})

    req = {
        "model": body.get("model") or DEFAULT_MODEL,
        "messages": converted,
        "max_tokens": int(body.get("max_tokens") or body.get("max_completion_tokens") or 1024),
    }
    if system_parts:
        req["system"] = "\n".join(system_parts)
    for src, dst in (("temperature", "temperature"), ("top_p", "top_p")):
        if body.get(src) is not None:
            req[dst] = body[src]
    if body.get("stop"):
        stop = body["stop"]
        req["stop_sequences"] = stop if isinstance(stop, list) else [stop]
    if body.get("stream"):
        req["stream"] = True
    # 思考模式：默认关闭，避免只读 content 的客户端拿到空回复
    if body.get("thinking") is not None:
        req["thinking"] = body["thinking"]
    elif os.environ.get("DISABLE_THINKING", "1") == "1":
        req["thinking"] = {"type": "disabled"}
    return req


def anthropic_to_openai(resp: dict, model: str) -> dict:
    """Anthropic 响应 -> OpenAI chat.completion 响应。"""
    text_parts = []
    reasoning_parts = []
    for block in resp.get("content") or []:
        btype = block.get("type")
        if btype == "text":
            text_parts.append(block.get("text", ""))
        elif btype in ("thinking", "reasoning"):
            reasoning_parts.append(block.get("thinking") or block.get("text") or "")

    stop_reason = resp.get("stop_reason")
    finish = {
        "end_turn": "stop",
        "stop_sequence": "stop",
        "max_tokens": "length",
        "tool_use": "tool_calls",
    }.get(stop_reason, "stop")

    usage = resp.get("usage") or {}
    prompt_tokens = int(usage.get("input_tokens") or 0)
    completion_tokens = int(usage.get("output_tokens") or 0)

    message = {"role": "assistant", "content": "".join(text_parts)}
    if reasoning_parts:
        message["reasoning_content"] = "".join(reasoning_parts)

    return {
        "id": "chatcmpl-" + uuid.uuid4().hex[:24],
        "object": "chat.completion",
        "created": now(),
        "model": model,
        "choices": [{"index": 0, "message": message, "finish_reason": finish}],
        "usage": {
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
            "total_tokens": prompt_tokens + completion_tokens,
        },
    }


# ----------------------------------------------------------------------------
# HTTP Handler
# ----------------------------------------------------------------------------
class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "NuwaxModelProxy/1.0"

    # ---------------- 基础响应 ----------------
    def _cors(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Authorization, Content-Type, x-api-key")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")

    def send_json(self, code: int, obj: dict):
        data = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self._cors()
        self.end_headers()
        self.wfile.write(data)

    def send_error_json(self, code: int, message: str, etype: str = "invalid_request_error"):
        self.send_json(code, {"error": {"message": message, "type": etype, "code": code}})

    # ---------------- 鉴权 ----------------
    def authorized(self) -> bool:
        auth = self.headers.get("Authorization", "")
        if auth.startswith("Bearer "):
            if auth[7:].strip() == PROXY_TOKEN:
                return True
        if self.headers.get("x-api-key", "").strip() == PROXY_TOKEN:
            return True
        return False

    def require_auth(self) -> bool:
        if not self.authorized():
            self.send_error_json(401, "Invalid API key. Use: Authorization: Bearer <PROXY_TOKEN>", "authentication_error")
            return False
        return True

    # ---------------- 路由 ----------------
    def do_OPTIONS(self):
        self.send_response(204)
        self._cors()
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_GET(self):
        path = self.path.split("?")[0]
        if path == "/health":
            self.send_json(200, {"status": "ok", "upstream": UPSTREAM, "model": DEFAULT_MODEL})
            return
        if path == "/v1/models":
            if not self.require_auth():
                return
            self.send_json(200, {
                "object": "list",
                "data": [
                    {"id": m, "object": "model", "created": 1700000000, "owned_by": "nuwax"}
                    for m in MODELS
                ],
            })
            return
        if path in ("/", ""):
            self.send_json(200, {
                "service": "Nuwax Model API Proxy",
                "upstream": UPSTREAM,
                "model": DEFAULT_MODEL,
                "endpoints": ["/v1/models", "/v1/chat/completions", "/v1/messages", "/health"],
                "auth": "Authorization: Bearer <PROXY_TOKEN>",
            })
            return
        self.send_error_json(404, f"Not found: {path}", "not_found_error")

    def do_POST(self):
        path = self.path.split("?")[0]
        if not self.require_auth():
            return
        try:
            length = int(self.headers.get("Content-Length") or 0)
            raw = self.rfile.read(length) if length else b""
            body = json.loads(raw) if raw else {}
        except Exception as e:
            self.send_error_json(400, f"Invalid JSON body: {e}")
            return

        if path == "/v1/chat/completions":
            self.handle_chat(body)
        elif path == "/v1/messages":
            self.handle_messages(body)
        else:
            self.send_error_json(404, f"Not found: {path}", "not_found_error")

    # ---------------- 核心：转发 ----------------
    def _upstream_request(self, payload: dict, stream: bool):
        url = UPSTREAM + "/v1/messages"
        data = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(url, data=data, method="POST")
        req.add_header("x-api-key", UPSTREAM_KEY)
        req.add_header("anthropic-version", "2023-06-01")
        req.add_header("content-type", "application/json")
        req.add_header("accept", "text/event-stream" if stream else "application/json")
        return urllib.request.urlopen(req, timeout=TIMEOUT)

    def _read_upstream_error(self, e: urllib.error.HTTPError) -> tuple[int, str]:
        try:
            detail = e.read().decode("utf-8", "replace")
        except Exception:
            detail = ""
        return e.code, detail

    def handle_chat(self, body: dict):
        model = body.get("model") or DEFAULT_MODEL
        stream = bool(body.get("stream"))
        payload = openai_to_anthropic(body)
        payload["model"] = DEFAULT_MODEL  # 上游只认真实模型名

        if payload["model"] in (None, ""):
            self.send_error_json(400, "model is required")
            return

        try:
            resp = self._upstream_request(payload, stream)
        except urllib.error.HTTPError as e:
            code, detail = self._read_upstream_error(e)
            self.send_json(code if code >= 400 else 502, {
                "error": {"message": f"upstream {code}: {detail[:500]}",
                          "type": "upstream_error", "code": code}
            })
            return
        except Exception as e:
            self.send_error_json(502, f"upstream connection failed: {e}", "upstream_error")
            return

        if not stream:
            try:
                data = json.loads(resp.read().decode("utf-8"))
                self.send_json(200, anthropic_to_openai(data, model))
            except Exception as e:
                self.send_error_json(502, f"bad upstream response: {e}", "upstream_error")
            return

        # ---- 流式：Anthropic SSE -> OpenAI SSE ----
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Connection", "keep-alive")
        self.send_header("Transfer-Encoding", "chunked")
        self._cors()
        self.end_headers()

        chunk_id = "chatcmpl-" + uuid.uuid4().hex[:24]
        created = now()

        def send_chunk(obj):
            data = ("data: " + json.dumps(obj, ensure_ascii=False) + "\n\n").encode("utf-8")
            self.wfile.write(f"{len(data):X}\r\n".encode() + data + b"\r\n")
            self.wfile.flush()

        def base_delta(delta, finish=None):
            return {
                "id": chunk_id, "object": "chat.completion.chunk",
                "created": created, "model": model,
                "choices": [{"index": 0, "delta": delta, "finish_reason": finish}],
            }

        try:
            # 首个 chunk：角色
            send_chunk(base_delta({"role": "assistant"}))

            buffer = ""
            for raw_line in resp:
                line = raw_line.decode("utf-8", "replace").strip()
                if not line or line.startswith("event:"):
                    continue
                if not line.startswith("data:"):
                    continue
                data_str = line[5:].strip()
                if not data_str:
                    continue
                try:
                    ev = json.loads(data_str)
                except Exception:
                    continue

                etype = ev.get("type")
                if etype == "content_block_delta":
                    delta = ev.get("delta") or {}
                    dtype = delta.get("type")
                    if dtype == "text_delta" and delta.get("text"):
                        send_chunk(base_delta({"content": delta["text"]}))
                    elif dtype == "thinking_delta" and delta.get("thinking"):
                        send_chunk(base_delta({"reasoning_content": delta["thinking"]}))
                elif etype == "message_delta":
                    sr = (ev.get("delta") or {}).get("stop_reason")
                    finish = {"end_turn": "stop", "stop_sequence": "stop",
                              "max_tokens": "length", "tool_use": "tool_calls"}.get(sr, "stop")
                    send_chunk(base_delta({}, finish))
                elif etype == "message_stop":
                    pass
                elif etype == "error":
                    err = ev.get("error") or {}
                    send_chunk({"error": {"message": err.get("message", "upstream error"),
                                          "type": "upstream_error"}})

            done = "data: [DONE]\n\n".encode("utf-8")
            self.wfile.write(f"{len(done):X}\r\n".encode() + done + b"\r\n")
            self.wfile.write(b"0\r\n\r\n")
            self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError):
            log("client disconnected during stream")
        except Exception as e:
            log("stream error:", e)

    def handle_messages(self, body: dict):
        """Anthropic 原生直通。"""
        stream = bool(body.get("stream"))
        try:
            resp = self._upstream_request(body, stream)
        except urllib.error.HTTPError as e:
            code, detail = self._read_upstream_error(e)
            self.send_json(code if code >= 400 else 502,
                           {"error": {"message": f"upstream {code}: {detail[:500]}", "type": "upstream_error"}})
            return
        except Exception as e:
            self.send_error_json(502, f"upstream connection failed: {e}", "upstream_error")
            return

        if not stream:
            try:
                data = resp.read()
                self.send_response(200)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(data)))
                self._cors()
                self.end_headers()
                self.wfile.write(data)
            except Exception as e:
                self.send_error_json(502, f"bad upstream response: {e}", "upstream_error")
            return

        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Transfer-Encoding", "chunked")
        self._cors()
        self.end_headers()
        try:
            for raw_line in resp:
                self.wfile.write(f"{len(raw_line):X}\r\n".encode() + raw_line + b"\r\n")
                self.wfile.flush()
            self.wfile.write(b"0\r\n\r\n")
            self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError):
            pass

    def log_message(self, fmt, *args):
        log(f"{self.address_string()} {fmt % args}")


def main():
    if not UPSTREAM_KEY:
        print("ERROR: ANTHROPIC_API_KEY 未设置，无法转发到上游", file=sys.stderr)
        sys.exit(1)
    log(f"上游: {UPSTREAM}")
    log(f"模型: {DEFAULT_MODEL}")
    log(f"监听: {HOST}:{PORT}")
    log(f"访问令牌: {PROXY_TOKEN}")
    httpd = ThreadingHTTPServer((HOST, PORT), Handler)
    httpd.daemon_threads = True
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        log("bye")


if __name__ == "__main__":
    main()