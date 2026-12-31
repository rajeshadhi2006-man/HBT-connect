"""Real SSH-backed PTY terminal session service for xterm.js."""

import asyncio
import json
import os
import re
import shutil
import subprocess
from contextlib import suppress
from fastapi import WebSocket, WebSocketDisconnect
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import redact_sensitive_text
from app.database.session import SessionLocal
from app.models.core_models import Device
from app.models.ctf_models import CommandHistory
from app.services.audit_service import record_audit_log
from app.services.ssh_service import DEFAULT_KEY_PATH, get_selected_kali_vm, open_ssh_client

_ANSI_ESCAPE_RE = re.compile(r"\x1B(?:[@-Z\\-_]|\[[0-?]*[ -/]*[@-~])")
_SAFE_HOST_RE = re.compile(r"^[a-zA-Z0-9._:-]{1,128}$")
_SAFE_USER_RE = re.compile(r"^[a-zA-Z0-9_.-]{1,64}$")


def open_external_ssh_terminal(db: Session) -> dict:
    """Launch a native OS terminal window connected via SSH to the selected Kali VM."""
    vm = get_selected_kali_vm(db)
    device = db.scalar(
        select(Device).where(Device.device_type == "kali_agent").order_by(Device.id.desc()).limit(1)
    )
    host = (device.ip_address if device else None) or vm.guest_ip
    username = (device.ssh_username if device else None) or vm.ssh_username or "kali"
    port = int((device.ssh_port if device else None) or vm.ssh_port or 22)

    if not host or not _SAFE_HOST_RE.match(host.strip()):
        raise ValueError("Kali VM IP is not configured yet. Run Connect All first.")
    host = host.strip()
    if not _SAFE_USER_RE.match(username.strip()):
        raise ValueError(f"Invalid SSH username: {username!r}")
    username = username.strip()
    if not (1 <= port <= 65535):
        raise ValueError(f"Invalid SSH port: {port}")
    if not DEFAULT_KEY_PATH.is_file():
        raise ValueError("SSH Ed25519 key is missing. Run Connect All to pair with Kali first.")

    ssh_bin = shutil.which("ssh")
    if not ssh_bin:
        raise RuntimeError("OpenSSH client (ssh) is not installed on Windows.")

    ssh_args = [
        ssh_bin,
        "-i",
        str(DEFAULT_KEY_PATH),
        "-p",
        str(port),
        "-o",
        "StrictHostKeyChecking=accept-new",
        f"{username}@{host}",
    ]

    if os.name == "nt":
        wt_bin = shutil.which("wt")
        if wt_bin:
            cmd = [wt_bin, "new-tab", "--title", f"Kali ({username}@{host})", *ssh_args]
            launcher = "Windows Terminal"
        else:
            ps_bin = shutil.which("powershell") or "powershell.exe"
            # Invoke ssh with explicit PowerShell argument escaping (no shell=True)
            ps_quoted = " ".join("'" + arg.replace("'", "''") + "'" for arg in ssh_args[1:])
            cmd = [
                ps_bin,
                "-NoExit",
                "-Command",
                f"$Host.UI.RawUI.WindowTitle='Kali ({username}@{host})'; & '{ssh_bin}' {ps_quoted}",
            ]
            launcher = "PowerShell SSH"
        creationflags = getattr(subprocess, "CREATE_NEW_CONSOLE", 0)
        subprocess.Popen(cmd, shell=False, creationflags=creationflags)
    else:
        term_bin = shutil.which("x-terminal-emulator") or shutil.which("gnome-terminal") or shutil.which("xterm")
        if not term_bin:
            raise RuntimeError("No supported terminal emulator found to spawn external SSH.")
        subprocess.Popen([term_bin, "-e", *ssh_args], shell=False)
        launcher = os.path.basename(term_bin)

    record_audit_log(
        db,
        actor="operator",
        action="external_terminal_launched",
        resource_type="terminal",
        resource_id=f"{username}@{host}",
        details=f"Launched {launcher} SSH session to {username}@{host}:{port}",
    )
    return {
        "launched": True,
        "launcher": launcher,
        "host": host,
        "port": port,
        "username": username,
    }


async def run_ssh_terminal_websocket(websocket: WebSocket, session_id: str) -> None:
    """Bridge an xterm.js WebSocket connection to an interactive Kali SSH PTY channel."""
    await websocket.accept()
    client = None
    channel = None
    line_buffer = ""

    try:
        with SessionLocal() as db:
            client, device = open_ssh_client(db, timeout=8.0)
            channel = client.invoke_shell(term="xterm-256color", width=120, height=32)
            channel.settimeout(0.05)
            record_audit_log(
                db,
                actor="operator",
                action="terminal_session_started",
                resource_type="terminal",
                resource_id=session_id,
                details=f"Opened interactive SSH PTY session '{session_id}' on {device.ip_address}",
            )

        await websocket.send_json({"type": "status", "status": "connected"})

        async def pump_ssh_to_ws() -> None:
            loop = asyncio.get_running_loop()
            while channel is not None and not channel.closed:
                def _read_chunk() -> bytes | None:
                    if channel.recv_ready():
                        return channel.recv(4096)
                    if channel.recv_stderr_ready():
                        return channel.recv_stderr(4096)
                    return None

                data = await loop.run_in_executor(None, _read_chunk)
                if data:
                    await websocket.send_json(
                        {"type": "output", "data": data.decode("utf-8", errors="replace")}
                    )
                else:
                    if channel.exit_status_ready():
                        break
                    await asyncio.sleep(0.02)

        async def pump_ws_to_ssh() -> None:
            nonlocal line_buffer
            while True:
                raw_msg = await websocket.receive_text()
                try:
                    payload = json.loads(raw_msg)
                except json.JSONDecodeError:
                    continue

                msg_type = payload.get("type")
                if msg_type == "input" and channel is not None:
                    text = str(payload.get("data", ""))
                    channel.send(text)

                    for ch in text:
                        if ch in ("\r", "\n"):
                            cleaned = _ANSI_ESCAPE_RE.sub("", line_buffer).strip()
                            line_buffer = ""
                            if cleaned and not cleaned.startswith(" "):
                                with SessionLocal() as db:
                                    db.add(
                                        CommandHistory(
                                            session_id=session_id,
                                            command=redact_sensitive_text(cleaned[:500]),
                                            executed_on="kali",
                                        )
                                    )
                                    db.commit()
                        elif ch == "\x7f":
                            line_buffer = line_buffer[:-1]
                        elif ch.isprintable():
                            line_buffer += ch

                elif msg_type == "resize" and channel is not None:
                    cols = max(20, min(int(payload.get("cols", 120)), 400))
                    rows = max(5, min(int(payload.get("rows", 32)), 200))
                    channel.resize_pty(width=cols, height=rows)

        reader_task = asyncio.create_task(pump_ssh_to_ws())
        writer_task = asyncio.create_task(pump_ws_to_ssh())

        done, pending = await asyncio.wait(
            {reader_task, writer_task}, return_when=asyncio.FIRST_COMPLETED
        )
        for task in pending:
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task
        for task in done:
            with suppress(WebSocketDisconnect):
                await task

    except WebSocketDisconnect:
        pass
    except Exception as exc:
        with suppress(Exception):
            await websocket.send_json({"type": "error", "message": str(exc)})
    finally:
        with suppress(Exception):
            if channel is not None:
                channel.close()
            if client is not None:
                client.close()
        with suppress(Exception):
            with SessionLocal() as db:
                record_audit_log(
                    db,
                    actor="operator",
                    action="terminal_session_closed",
                    resource_type="terminal",
                    resource_id=session_id,
                    details=f"Closed SSH PTY session '{session_id}'",
                )
