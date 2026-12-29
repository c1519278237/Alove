"""Optional text-only, loopback-only Transformers service for one workstation."""

from __future__ import annotations

import argparse
import json
import os
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

MAX_BODY = 256 * 1024
MAX_CONTEXT = 8192
MAX_OUTPUT = 1536


def validate(payload, aliases):
    if not isinstance(payload, dict) or payload.get("model") not in aliases:
        raise ValueError("Unknown model")
    if payload.get("stream") or payload.get("tools"):
        raise ValueError("Only non-streaming text completions are supported")
    messages = payload.get("messages")
    if not isinstance(messages, list) or not 1 <= len(messages) <= 100:
        raise ValueError("Invalid message count")
    clean = []
    for msg in messages:
        if not isinstance(msg, dict) or msg.get("role") not in ("user", "assistant", "system"):
            raise ValueError("Unsupported role")
        if not isinstance(msg.get("content"), str):
            raise TypeError("Text only")
        clean.append({"role": msg["role"], "content": msg["content"]})
    if clean[-1]["role"] != "user":
        raise ValueError("Last turn must be a user request")
    tokens = payload.get("max_tokens", 512)
    if type(tokens) is not int or not 1 <= tokens <= MAX_OUTPUT:
        raise ValueError("Invalid token budget")
    return clean, tokens


def load_model(path: Path, device: str):
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["TRANSFORMERS_OFFLINE"] = "1"
    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer

    dtype = torch.float32 if device == "cpu" else torch.bfloat16
    tokenizer = AutoTokenizer.from_pretrained(path, local_files_only=True, trust_remote_code=False)
    model = AutoModelForCausalLM.from_pretrained(
        path, local_files_only=True, trust_remote_code=False, use_safetensors=True,
        dtype=dtype, device_map={"": device},
    ).eval()

    @torch.inference_mode()
    def generate(messages, limit):
        text = tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
        inputs = tokenizer(text, add_special_tokens=False, return_tensors="pt").to(device)
        count = inputs["input_ids"].shape[-1]
        if count + limit > min(MAX_CONTEXT, getattr(model.config, "max_position_embeddings", MAX_CONTEXT)):
            raise ValueError("Context too long")
        ids = model.generate(**inputs, max_new_tokens=limit, do_sample=False)
        new = ids[0, count:]
        return tokenizer.decode(new, skip_special_tokens=True).strip(), count, len(new)

    return generate


def handler(model_id, alias, generate):
    lock = threading.Lock()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def send_json(self, status, body):
            raw = json.dumps(body, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def local_request(self):
            port = self.server.server_port
            return self.headers.get("Host") in (
                f"127.0.0.1:{port}", f"localhost:{port}"
            ) and self.headers.get("Origin") is None

        def do_GET(self):
            if not self.local_request():
                return self.send_json(403, {"error": "Local server only"})
            if self.path != "/v1/models":
                return self.send_json(404, {"error": "Unknown path"})
            return self.send_json(200, {"object": "list", "data": [{"id": model_id, "object": "model"}]})

        def do_POST(self):
            if not self.local_request():
                return self.send_json(403, {"error": "Local server only"})
            if self.path != "/v1/chat/completions":
                return self.send_json(404, {"error": "Unknown path"})
            if self.headers.get_content_type() != "application/json":
                return self.send_json(415, {"error": "JSON only"})
            try:
                size = int(self.headers.get("Content-Length", "0"))
                if not 1 <= size <= MAX_BODY:
                    return self.send_json(413, {"error": "Body too large or missing"})
                self.connection.settimeout(15)
                messages, limit = validate(json.loads(self.rfile.read(size)), (model_id, alias))
            except (ValueError, TypeError, TimeoutError, RecursionError):
                return self.send_json(400, {"error": "Check model, text content and token budget"})
            if not lock.acquire(blocking=False):
                return self.send_json(429, {"error": "Busy. Retry after the current generation."})
            try:
                answer, n_input, n_output = generate(messages, limit)
            except ValueError:
                return self.send_json(422, {"error": "Invalid template input or context length"})
            except (RuntimeError, OSError, TypeError, KeyError):
                return self.send_json(500, {"error": "Generation failed"})
            finally:
                lock.release()
            return self.send_json(200, {
                "id": "local-" + str(time.time_ns()), "object": "chat.completion",
                "created": int(time.time()), "model": model_id,
                "choices": [{
                    "index": 0, "message": {"role": "assistant", "content": answer},
                    "finish_reason": "length" if n_output >= limit else "stop",
                }],
                "usage": {"prompt_tokens": n_input, "completion_tokens": n_output,
                          "total_tokens": n_input + n_output},
            })

    return Handler


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("directory", type=Path)
    cli.add_argument("--device", choices=["cpu", "cuda"], default="cuda")
    cli.add_argument("--port", default=18647, type=int)
    cli.add_argument("--alias", default="local-writer")
    args = cli.parse_args()
    directory = args.directory.resolve(strict=True)
    if not directory.is_dir() or not list(directory.glob("*.safetensors")):
        cli.error("Expected a local directory containing safetensors weights")
    generate = load_model(directory, args.device)
    with ThreadingHTTPServer(("127.0.0.1", args.port), handler(directory.name, args.alias, generate)) as server:
        print("Model ready", directory.name, server.server_port, flush=True)
        server.serve_forever()


if __name__ == "__main__":
    main()
