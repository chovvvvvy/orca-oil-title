"""Adapt Orca's public CLI to the existing oil-codex-title naming workflow."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys


CODEX_HOME = Path(os.environ.get("CODEX_HOME", Path.home() / ".codex"))
TITLE_SCRIPTS = Path(
    os.environ.get(
        "OIL_CODEX_TITLE_SCRIPTS",
        CODEX_HOME / "local-marketplaces" / "oil-codex-title" / "plugins" / "oil-codex-title" / "scripts",
    )
)
sys.path.insert(0, str(TITLE_SCRIPTS))

try:
    import oil_codex_title as title
except ModuleNotFoundError:
    print("missing_oil_codex_title")
    sys.exit(1)


def transcript_turns(entries):
    turns = []
    for entry in entries:
        if entry.get("kind") != "message" or not isinstance(entry.get("text"), str):
            continue
        text = entry["text"]
        if entry.get("role") == "user":
            turns.append({"items": [{"type": "userMessage", "content": [{"type": "text", "text": text}]}]})
        elif entry.get("role") == "assistant" and turns:
            # Orca exposes assistant messages together. Keep the last one in each turn.
            turns[-1]["items"][1:] = [{"type": "agentMessage", "text": text}]
    for index, turn in enumerate(turns):
        message_digest = hashlib.sha256(json.dumps(turn["items"], ensure_ascii=False).encode()).hexdigest()
        turn["id"] = f"{index}:{message_digest}"
        turn["status"] = "completed" if len(turn["items"]) > 1 else "inProgress"
    return turns


class OrcaChat:
    def __init__(self, cli):
        self.cli = cli

    def invoke(self, *args):
        run = subprocess.run(
            [self.cli, *args, "--environment", "local", "--json"],
            capture_output=True, encoding="utf-8", timeout=15,
            **title.process_options(),
        )
        try:
            reply = json.loads(run.stdout)
        except ValueError:
            raise title.BackendError("orca_invalid_response") from None
        if not reply.get("ok"):
            raise title.BackendError(reply.get("error", {}).get("code", "orca_request_failed"))
        return reply["result"]

    def chat_row(self, session_id):
        result = self.invoke("agent", "show", f"orca_session_id:{session_id}")
        return next((row for row in result.get("places", []) if
                     row.get("kind") == "chat" and row.get("agent") == "codex"
                     and row.get("hostId") == "local"), None)

    def is_archived(self, session_id):
        return self.chat_row(session_id) is None

    def read(self, session_id):
        row = self.chat_row(session_id)
        if not row or row.get("state") != "done":
            raise title.ModelSkipped("chat_not_idle")
        result = self.invoke("agent", "read", f"orca_session_id:{session_id}")
        if result.get("kind") != "chat" or result.get("state") != "done":
            raise title.ModelSkipped("chat_not_idle")
        cwd = (row.get("worktreeId") or "").partition("::")[2]
        return {
            "name": row.get("title") or "",
            "cwd": cwd,
            "turns": transcript_turns(result.get("entries", [])),
        }

    def rename(self, session_id, new_name):
        if (self.chat_row(session_id) or {}).get("state") != "done":
            raise title.ModelSkipped("chat_not_idle")
        self.invoke("chat", "rename", "--session", session_id, "--name", new_name)


def codex_binary(config):
    if config.get("codex_bin"):
        return title.find_codex(config["codex_bin"])
    try:
        return title.find_codex()
    except title.BackendError:
        entry = shutil.which("codex.cmd")
        installs = Path.home() / "AppData" / "Local" / "Programs"
        module_dirs = [item / "node_modules" for item in installs.glob("CodexCLI-*")]
        if entry:
            module_dirs.insert(0, Path(entry).parent.parent)
        for modules in module_dirs:
            vendor = modules / "@openai" / "codex-win32-x64" / "vendor"
            native = next(vendor.glob("*/bin/codex.exe"), None)
            if native:
                return str(native)
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("orca")
    parser.add_argument("session_id", type=title.valid_id)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--inspect", action="store_true", help="Check the Orca transcript and binaries without calling the model")
    modes.add_argument("--preview", action="store_true", help="Generate a title without changing the chat")
    args = parser.parse_args()

    root = title.data_dir()
    config = title.load_config(root)
    chat = OrcaChat(args.orca)
    if not config["enabled"]:
        return "disabled"
    if chat.is_archived(args.session_id):
        return "not_local_codex_chat"
    thread = chat.read(args.session_id)
    turns = thread["turns"]
    if not turns or turns[-1]["status"] != "completed":
        return "no_completed_turn"
    binary = codex_binary(config)
    if args.inspect:
        return f"ready: {len(turns)} user turns, model={config['model']}"
    result = title.process_thread(
        chat,
        lambda context: title.limited_title(binary, root, config, context,
            before_model=lambda: title.ensure_title_active(chat, args.session_id, root)),
        args.session_id, root, config, apply=not args.preview, event_turn=turns[-1]["id"],
    )
    return result["status"]


if __name__ == "__main__":
    try:
        print(main())
    except title.ModelSkipped as exc:
        print(exc.status)
    except Exception as exc:
        # Keep transcript, arguments, and raw subprocess/model output out of Orca logs.
        print(type(exc).__name__)
        sys.exit(1)
