"""Buddy Computer Forge node worker.

Only explicitly supported, bounded task types are executed. Model inference is
sent exclusively to a loopback Ollama endpoint on this worker machine.
"""
import argparse
import ipaddress
import json
import os
import platform
import time
from pathlib import Path
from urllib.parse import urlsplit

import requests


def request(session, method, url, **kwargs):
    response = session.request(method, url, timeout=15, **kwargs)
    response.raise_for_status()
    return response.json() if response.content else {}


def ollama_base_url() -> str:
    raw = os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434").strip().rstrip("/")
    parsed = urlsplit(raw)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise ValueError("OLLAMA_BASE_URL must be an HTTP(S) loopback URL")
    if parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise ValueError("OLLAMA_BASE_URL must not contain credentials, query, or fragment")
    hostname = parsed.hostname.lower()
    is_loopback = hostname == "localhost"
    if not is_loopback:
        try:
            is_loopback = ipaddress.ip_address(hostname).is_loopback
        except ValueError:
            is_loopback = False
    if not is_loopback:
        raise ValueError("Ollama worker endpoint must resolve to loopback; remote model endpoints are not accepted")
    return raw


def ollama_models() -> list[dict]:
    response = requests.get(f"{ollama_base_url()}/api/tags", timeout=5)
    response.raise_for_status()
    data = response.json()
    models = data.get("models", [])
    if not isinstance(models, list):
        raise ValueError("Ollama returned an invalid model catalogue")
    return [item for item in models if isinstance(item, dict) and isinstance(item.get("name"), str)]


def ollama_inventory() -> dict:
    try:
        models = ollama_models()
        return {"available": True, "models": [item["name"] for item in models[:100]]}
    except Exception as exc:
        return {"available": False, "models": [], "error": type(exc).__name__}


def run_ollama_task(task_type: str, payload: dict) -> str:
    if task_type == "ollama_list_models":
        return json.dumps({"available": True, "models": ollama_models()}, ensure_ascii=False)

    if task_type != "ollama_chat":
        raise ValueError(f"unsupported local model task: {task_type}")

    model = payload.get("model")
    prompt = payload.get("prompt")
    system = payload.get("system", "")
    max_tokens = payload.get("max_tokens", 1024)
    if not isinstance(model, str) or not model.strip() or len(model) > 160:
        raise ValueError("model must be an installed model name")
    if not isinstance(prompt, str) or not prompt.strip() or len(prompt) > 12000:
        raise ValueError("prompt must contain 1 to 12,000 characters")
    if not isinstance(system, str) or len(system) > 4000:
        raise ValueError("system must be a string of at most 4,000 characters")
    if isinstance(max_tokens, bool) or not isinstance(max_tokens, int) or not 1 <= max_tokens <= 2048:
        raise ValueError("max_tokens must be an integer between 1 and 2048")

    installed = {item["name"] for item in ollama_models()}
    if model not in installed:
        raise ValueError(f"model {model!r} is not installed on this worker")
    allowlist = {name.strip() for name in os.getenv("OLLAMA_MODEL_ALLOWLIST", "").split(",") if name.strip()}
    if allowlist and model not in allowlist:
        raise ValueError("requested model is not in OLLAMA_MODEL_ALLOWLIST")

    messages = []
    if system:
        messages.append({"role": "system", "content": system})
    messages.append({"role": "user", "content": prompt})
    response = requests.post(
        f"{ollama_base_url()}/api/chat",
        json={
            "model": model,
            "messages": messages,
            "stream": False,
            "options": {"num_predict": max_tokens},
        },
        timeout=(5, 180),
    )
    response.raise_for_status()
    data = response.json()
    message = data.get("message")
    content = message.get("content") if isinstance(message, dict) else None
    if not isinstance(content, str):
        raise ValueError("Ollama response did not contain message.content")
    return content[:200000]


def save_credentials(path: Path, server: str, node_id: str, node_token: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps({"server": server, "node_id": node_id, "node_token": node_token}, indent=2),
        encoding="utf-8",
    )
    try:
        path.chmod(0o600)
    except OSError:
        pass


def load_credentials(path: Path) -> tuple[str, str, str]:
    if not path.exists():
        raise SystemExit(
            "No node credentials found. Run with --enroll and an owner-issued enrollment code."
        )
    data = json.loads(path.read_text(encoding="utf-8"))
    server = data.get("server") or os.getenv("BUDDY_SERVER", "http://127.0.0.1:8741")
    node_id = data.get("node_id") or os.getenv("BUDDY_NODE_ID")
    node_token = data.get("node_token") or os.getenv("BUDDY_NODE_TOKEN")
    if not node_id or not node_token:
        raise SystemExit("Stored credentials are incomplete")
    return server.rstrip("/"), node_id, node_token


def enroll(server: str, enrollment_code: str, credential_path: Path) -> None:
    response = requests.post(
        f"{server.rstrip('/')}/api/nodes/enroll",
        json={"enrollment_code": enrollment_code, "hostname": platform.node()},
        timeout=15,
    )
    response.raise_for_status()
    data = response.json()
    save_credentials(credential_path, server, data["node_id"], data["node_token"])
    print(f"Enrolled node {data['node_id']}. Credentials saved to {credential_path}.")


def run(workspace: Path, credential_path: Path) -> None:
    server, node_id, node_token = load_credentials(credential_path)
    workspace.mkdir(parents=True, exist_ok=True)
    session = requests.Session()
    session.headers.update({"X-Buddy-Node": node_id, "X-Buddy-Node-Token": node_token})

    heartbeat = {
        "node_id": node_id,
        "node_token": node_token,
        "name": node_id,
        "hostname": platform.node(),
        "telemetry": {
            "system": platform.system(),
            "ollama": ollama_inventory(),
        },
    }
    request(session, "POST", f"{server}/api/nodes/heartbeat", json=heartbeat)
    last_heartbeat = time.monotonic()

    while True:
        if time.monotonic() - last_heartbeat >= 30:
            heartbeat["telemetry"]["ollama"] = ollama_inventory()
            request(session, "POST", f"{server}/api/nodes/heartbeat", json=heartbeat)
            last_heartbeat = time.monotonic()

        claim = request(session, "POST", f"{server}/api/tasks/claim", json={})
        if not claim.get("claimed"):
            time.sleep(3)
            continue
        task = claim["task"]
        task_type = task.get("task_type")
        payload = task.get("payload") or {}
        if isinstance(payload, str):
            payload = json.loads(payload)
        stdout, stderr, exit_code = "", "", 0
        try:
            if task_type == "collect_system_info":
                stdout = f"system={platform.system()}\nrelease={platform.release()}\n"
            elif task_type == "read_workspace_file":
                rel = Path(payload.get("path", ""))
                target = (workspace / rel).resolve()
                if workspace.resolve() not in target.parents and target != workspace.resolve():
                    raise ValueError("path escapes worker workspace")
                if target.stat().st_size > 200_000:
                    raise ValueError("file exceeds read limit")
                stdout = target.read_text(encoding="utf-8")
            elif task_type == "write_note":
                rel = Path(payload.get("path", ""))
                target = (workspace / rel).resolve()
                if workspace.resolve() not in target.parents or target.suffix not in {".txt", ".md", ".json"}:
                    raise ValueError("invalid workspace note path")
                content = payload.get("content", "")
                if not isinstance(content, str) or len(content.encode("utf-8")) > 200_000:
                    raise ValueError("invalid note content")
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(content, encoding="utf-8")
                stdout = f"wrote {rel.as_posix()}"
            elif task_type in {"ollama_list_models", "ollama_chat"}:
                stdout = run_ollama_task(task_type, payload)
            else:
                raise ValueError(f"unsupported worker task type: {task_type}")
        except Exception as exc:
            stderr, exit_code = str(exc), 1
        request(
            session,
            "POST",
            f"{server}/api/tasks/result",
            json={
                "node_id": node_id,
                "node_token": node_token,
                "task_id": task["id"],
                "stdout": stdout,
                "stderr": stderr,
                "exit_code": exit_code,
            },
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--workspace", default="./workspace")
    parser.add_argument("--credential-file", default=".buddy-node.json")
    parser.add_argument("--enroll", action="store_true", help="Redeem an owner-issued enrollment code")
    parser.add_argument("--enrollment-code", default=os.getenv("BUDDY_ENROLLMENT_CODE", ""))
    args = parser.parse_args()

    server = os.getenv("BUDDY_SERVER", "http://127.0.0.1:8741").rstrip("/")
    credential_path = Path(args.credential_file).resolve()

    if args.enroll:
        if not args.enrollment_code:
            raise SystemExit("An enrollment code is required: use --enrollment-code or BUDDY_ENROLLMENT_CODE")
        enroll(server, args.enrollment_code, credential_path)
    else:
        run(Path(args.workspace).resolve(), credential_path)
