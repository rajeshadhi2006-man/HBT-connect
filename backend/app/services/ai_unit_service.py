"""Authorized AI Kali Unit: manages activation, HTB link validation, encrypted AI provider keys, and automated Kali lab reasoning."""

import ipaddress
import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone

from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import KEYS_DIR
from app.core.security import generate_ephemeral_key, redact_sensitive_text
from app.models.core_models import ApplicationSetting
from app.models.ctf_models import CtfNote, HtbTarget
from app.services.audit_service import record_audit_log
from app.services.auto_enum_service import auto_enumerate_htb_target, parse_nmap_open_ports
from app.services.ctf_service import create_note
from app.services.recon_service import validate_authorized_target_ip
from app.services.ssh_service import get_setting_value, upsert_setting_value
from app.services.target_service import create_target, get_target, list_targets, update_target

AI_KEY_PATH = KEYS_DIR / "ai_unit.key"
VALID_PROVIDERS = {"built_in", "gemini", "openai", "anthropic", "ollama"}
VALID_MODES = {"full_authorized", "guided"}
_ALLOWED_HTB_HOST_SUFFIXES = (".hackthebox.com", ".hackthebox.eu")
_ALLOWED_HTB_HOSTS = {"hackthebox.com", "hackthebox.eu", "app.hackthebox.com", "academy.hackthebox.com", "ctf.hackthebox.com"}
_SAFE_URL_SCHEME_RE = re.compile(r"^https?://", re.IGNORECASE)


def _get_ai_fernet() -> Fernet:
    """Load or create local Fernet key used to encrypt optional external LLM API keys."""
    AI_KEY_PATH.parent.mkdir(parents=True, exist_ok=True)
    if not AI_KEY_PATH.is_file():
        key = generate_ephemeral_key()
        AI_KEY_PATH.write_bytes(key)
        if os.name != "nt":
            os.chmod(AI_KEY_PATH, 0o600)
    else:
        key = AI_KEY_PATH.read_bytes().strip()
    return Fernet(key)


def _set_encrypted_api_key(db: Session, raw_key: str) -> None:
    cleaned = raw_key.strip()
    row = db.scalar(select(ApplicationSetting).where(ApplicationSetting.key == "ai_unit.api_key_enc"))
    if not cleaned:
        if row:
            db.delete(row)
            db.commit()
        return

    token = _get_ai_fernet().encrypt(cleaned.encode("utf-8")).decode("utf-8")
    if row is None:
        db.add(
            ApplicationSetting(
                key="ai_unit.api_key_enc",
                value=token,
                value_type="string",
                is_encrypted=True,
                description="Encrypted optional LLM API key for AI Kali Unit",
            )
        )
    else:
        row.value = token
        row.is_encrypted = True
    db.commit()


def _get_decrypted_api_key(db: Session) -> str | None:
    row = db.scalar(select(ApplicationSetting).where(ApplicationSetting.key == "ai_unit.api_key_enc"))
    if not row or not row.value:
        return None
    try:
        return _get_ai_fernet().decrypt(row.value.encode("utf-8")).decode("utf-8")
    except (InvalidToken, ValueError):
        return None


def _is_private_lab_ip(host: str) -> bool:
    try:
        ip_obj = ipaddress.ip_address(host.strip())
    except ValueError:
        return False
    return ip_obj.is_private and not ip_obj.is_loopback and not ip_obj.is_multicast


def validate_authorized_htb_link(raw_link: str | None) -> dict:
    """Validate an authorized Hack The Box challenge URL or private HTB lab address and extract target hints."""
    cleaned = (raw_link or "").strip()
    if not cleaned:
        return {"authorized_link": "", "inferred_name": None, "inferred_ip": None}

    if _is_private_lab_ip(cleaned):
        return {"authorized_link": cleaned, "inferred_name": None, "inferred_ip": cleaned}

    if not _SAFE_URL_SCHEME_RE.match(cleaned):
        raise ValueError(
            "Authorized link must be a https://app.hackthebox.com/... URL or a private HTB lab IP (e.g. 10.129.x.x)."
        )

    parsed = urllib.parse.urlparse(cleaned)
    hostname = (parsed.hostname or "").lower()
    is_htb_domain = hostname in _ALLOWED_HTB_HOSTS or any(
        hostname.endswith(sfx) for sfx in _ALLOWED_HTB_HOST_SUFFIXES
    )
    if not is_htb_domain and not _is_private_lab_ip(hostname):
        raise ValueError(
            f"Refusing non-HTB link host '{hostname}'. Only Hack The Box URLs (hackthebox.com / hackthebox.eu) or private HTB lab IPs are authorized."
        )

    inferred_name = None
    segments = [seg for seg in parsed.path.split("/") if seg]
    if segments:
        candidate = segments[-1].strip()
        if candidate.lower() in {"machines", "starting-point", "challenges", "tier", "play"} and len(segments) >= 2:
            candidate = segments[-2]
        candidate = re.sub(r"[^a-zA-Z0-9_-]", " ", candidate).strip()
        if candidate:
            inferred_name = candidate.title()

    inferred_ip = hostname if _is_private_lab_ip(hostname) else None
    return {
        "authorized_link": cleaned,
        "inferred_name": inferred_name,
        "inferred_ip": inferred_ip,
    }


def _build_terminal_commands(target_ip: str, open_ports: list[dict], target_name: str) -> list[dict]:
    """Generate concrete, copy/run-ready Kali bash commands tailored to discovered services."""
    cmds: list[dict] = [
        {
            "label": "Verify HTB VPN & Host Reachability",
            "command": f"ip -br addr show tun0 && nmap -Pn -sV --top-ports 100 {target_ip}",
            "category": "network",
        }
    ]
    port_nums = {p["port"] for p in open_ports}

    if 445 in port_nums or 139 in port_nums:
        cmds.extend(
            [
                {
                    "label": "List Anonymous SMB Shares",
                    "command": f"smbclient -L //{target_ip} -N",
                    "category": "smb",
                },
                {
                    "label": "Check SMB Share Permissions",
                    "command": f"smbmap -H {target_ip}",
                    "category": "smb",
                },
            ]
        )
    if 80 in port_nums or 443 in port_nums or 8080 in port_nums or 8443 in port_nums:
        scheme = "https" if (443 in port_nums and 80 not in port_nums) else "http"
        cmds.extend(
            [
                {
                    "label": "Inspect Web Headers & robots.txt",
                    "command": f"curl -sSik {scheme}://{target_ip}/ | head -n 40 && curl -sSik {scheme}://{target_ip}/robots.txt",
                    "category": "web",
                },
                {
                    "label": "Directory Enumeration (Gobuster)",
                    "command": f"gobuster dir -u {scheme}://{target_ip} -w /usr/share/wordlists/dirb/common.txt -t 20",
                    "category": "web",
                },
            ]
        )
    if 21 in port_nums:
        cmds.append(
            {
                "label": "Check FTP Anonymous Access",
                "command": f"nmap -Pn -p 21 --script ftp-anon {target_ip}",
                "category": "ftp",
            }
        )
    if 22 in port_nums:
        cmds.append(
            {
                "label": "Check SSH Banner & Auth Methods",
                "command": f"nmap -Pn -p 22 --script ssh-auth-methods {target_ip}",
                "category": "ssh",
            }
        )
    if 6379 in port_nums:
        cmds.append(
            {
                "label": "Inspect Redis Info",
                "command": f"redis-cli -h {target_ip} INFO server",
                "category": "redis",
            }
        )
    if 23 in port_nums:
        cmds.append(
            {
                "label": "Inspect Telnet Banner",
                "command": f"nmap -Pn -p 23 -sV {target_ip}",
                "category": "telnet",
            }
        )

    cmds.append(
        {
            "label": "Full All-Port TCP Scan (-p-)",
            "command": f"nmap -Pn -p- --min-rate 1000 -T4 {target_ip}",
            "category": "recon",
        }
    )
    return cmds


def _reason_with_optional_llm(
    *,
    provider: str,
    model: str,
    api_key: str | None,
    endpoint_url: str | None,
    prompt_text: str,
) -> tuple[str | None, str]:
    """Query an optional user-configured LLM (OpenAI/Gemini/Anthropic/Ollama). Falls back cleanly if unavailable."""
    safe_prompt = redact_sensitive_text(prompt_text[:6000])
    if provider == "built_in":
        return None, "built_in"

    system_msg = (
        "You are an ethical Hack The Box cybersecurity lab tutor embedded inside a user's authorized Kali VM controller. "
        "Provide concise educational enumeration reasoning and safe Kali diagnostic commands only for the user's authorized lab target."
    )

    try:
        if provider == "openai":
            if not api_key:
                return None, "built_in_fallback_no_key"
            req = urllib.request.Request(
                "https://api.openai.com/v1/chat/completions",
                data=json.dumps(
                    {
                        "model": model or "gpt-4o-mini",
                        "messages": [
                            {"role": "system", "content": system_msg},
                            {"role": "user", "content": safe_prompt},
                        ],
                        "temperature": 0.2,
                    }
                ).encode("utf-8"),
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json",
                },
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=20) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            return data["choices"][0]["message"]["content"], "openai"

        if provider == "gemini":
            if not api_key:
                return None, "built_in_fallback_no_key"
            mdl = urllib.parse.quote(model or "gemini-2.5-flash", safe=".-_")
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{mdl}:generateContent?key={urllib.parse.quote(api_key, safe='')}"
            req = urllib.request.Request(
                url,
                data=json.dumps(
                    {
                        "system_instruction": {"parts": [{"text": system_msg}]},
                        "contents": [{"parts": [{"text": safe_prompt}]}],
                    }
                ).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=20) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            text = data["candidates"][0]["content"]["parts"][0]["text"]
            return text, "gemini"

        if provider == "anthropic":
            if not api_key:
                return None, "built_in_fallback_no_key"
            req = urllib.request.Request(
                "https://api.anthropic.com/v1/messages",
                data=json.dumps(
                    {
                        "model": model or "claude-3-5-sonnet-latest",
                        "max_tokens": 900,
                        "system": system_msg,
                        "messages": [{"role": "user", "content": safe_prompt}],
                    }
                ).encode("utf-8"),
                headers={
                    "x-api-key": api_key,
                    "anthropic-version": "2023-06-01",
                    "Content-Type": "application/json",
                },
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=20) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            return data["content"][0]["text"], "anthropic"

        if provider == "ollama":
            base = (endpoint_url or "http://127.0.0.1:11434").rstrip("/")
            parsed = urllib.parse.urlparse(base)
            if parsed.hostname not in {"127.0.0.1", "localhost", "::1"}:
                return None, "built_in_fallback_local_only"
            req = urllib.request.Request(
                f"{base}/api/generate",
                data=json.dumps(
                    {
                        "model": model or "llama3.1",
                        "prompt": f"{system_msg}\n\n{safe_prompt}",
                        "stream": False,
                    }
                ).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=25) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            return data.get("response"), "ollama"
    except (urllib.error.URLError, TimeoutError, KeyError, IndexError, ValueError, json.JSONDecodeError):
        return None, "built_in_fallback_error"

    return None, "built_in"


def get_ai_unit_state(db: Session) -> dict:
    """Return current AI Kali Unit configuration and last run report (never exposes raw API key)."""
    raw_last_run = get_setting_value(db, "ai_unit.last_run", "")
    last_run = None
    if raw_last_run:
        try:
            last_run = json.loads(raw_last_run)
        except json.JSONDecodeError:
            last_run = None

    return {
        "activated": get_setting_value(db, "ai_unit.activated", "false") == "true",
        "execution_mode": get_setting_value(db, "ai_unit.execution_mode", "full_authorized") or "full_authorized",
        "provider": get_setting_value(db, "ai_unit.provider", "built_in") or "built_in",
        "model": get_setting_value(db, "ai_unit.model", "") or "",
        "endpoint_url": get_setting_value(db, "ai_unit.endpoint_url", "http://127.0.0.1:11434") or "",
        "api_key_configured": _get_decrypted_api_key(db) is not None,
        "authorized_link": get_setting_value(db, "ai_unit.authorized_link", "") or "",
        "target_ip": get_setting_value(db, "ai_unit.target_ip", "") or "",
        "target_name": get_setting_value(db, "ai_unit.target_name", "") or "",
        "authorization_confirmed": get_setting_value(db, "ai_unit.authorization_confirmed", "false") == "true",
        "last_run": last_run,
    }


def update_ai_unit_config(
    db: Session,
    *,
    activated: bool | None = None,
    execution_mode: str | None = None,
    provider: str | None = None,
    model: str | None = None,
    endpoint_url: str | None = None,
    api_key: str | None = None,
    authorized_link: str | None = None,
    target_ip: str | None = None,
    target_name: str | None = None,
    authorization_confirmed: bool | None = None,
) -> dict:
    """Validate and persist AI Kali Unit activation, authorized HTB link, and optional encrypted API key."""
    if execution_mode is not None:
        if execution_mode not in VALID_MODES:
            raise ValueError(f"Unsupported execution mode: {execution_mode}")
        upsert_setting_value(db, "ai_unit.execution_mode", execution_mode, "AI Kali Unit execution mode")

    if provider is not None:
        if provider not in VALID_PROVIDERS:
            raise ValueError(f"Unsupported AI provider: {provider}")
        upsert_setting_value(db, "ai_unit.provider", provider, "AI Kali Unit provider")

    if model is not None:
        upsert_setting_value(db, "ai_unit.model", model.strip()[:128], "AI Kali Unit model")

    if endpoint_url is not None:
        upsert_setting_value(db, "ai_unit.endpoint_url", endpoint_url.strip()[:256], "AI Kali Unit endpoint URL")

    if api_key is not None:
        _set_encrypted_api_key(db, api_key)

    parsed_link = None
    if authorized_link is not None:
        parsed_link = validate_authorized_htb_link(authorized_link)
        upsert_setting_value(
            db,
            "ai_unit.authorized_link",
            parsed_link["authorized_link"],
            "Validated authorized Hack The Box challenge URL or lab IP",
        )
        if parsed_link["inferred_ip"] and target_ip is None:
            target_ip = parsed_link["inferred_ip"]
        if parsed_link["inferred_name"] and target_name is None:
            current_name = get_setting_value(db, "ai_unit.target_name", "")
            if not current_name:
                target_name = parsed_link["inferred_name"]

    if target_ip is not None:
        clean_ip = target_ip.strip()
        if clean_ip and not _is_private_lab_ip(clean_ip):
            raise ValueError(
                f"Target IP {clean_ip!r} is outside private/HTB lab ranges. Only HTB VPN lab IPs are permitted."
            )
        upsert_setting_value(db, "ai_unit.target_ip", clean_ip, "Authorized HTB target IP for AI Kali Unit")

    if target_name is not None:
        upsert_setting_value(db, "ai_unit.target_name", target_name.strip()[:128], "Active AI Kali Unit HTB target name")

    if authorization_confirmed is not None:
        upsert_setting_value(
            db,
            "ai_unit.authorization_confirmed",
            "true" if authorization_confirmed else "false",
            "Operator explicit confirmation that HTB target/link is authorized",
        )

    if activated is not None:
        if activated:
            conf = (
                authorization_confirmed
                if authorization_confirmed is not None
                else get_setting_value(db, "ai_unit.authorization_confirmed", "false") == "true"
            )
            if not conf:
                raise ValueError(
                    "Confirm HTB lab authorization before activating Full AI Kali Unit."
                )
        upsert_setting_value(
            db,
            "ai_unit.activated",
            "true" if activated else "false",
            "AI Kali Unit activation state",
        )

    record_audit_log(
        db,
        actor="operator",
        action="ai_unit_config_updated",
        resource_type="ai_unit",
        details=f"Updated AI Kali Unit config (activated={get_setting_value(db, 'ai_unit.activated', 'false')}).",
    )
    return get_ai_unit_state(db)


def _bind_or_create_target(db: Session, *, target_id: int | None, target_name: str, target_ip: str, authorized_link: str) -> HtbTarget:
    if target_id is not None:
        target = get_target(db, target_id)
        if target_ip and target.target_ip != target_ip:
            target = update_target(db, target.id, target_ip=target_ip)
        return target

    for existing in list_targets(db):
        if existing.target_ip == target_ip or (target_name and existing.name.lower() == target_name.lower()):
            if target_ip and existing.target_ip != target_ip:
                existing = update_target(db, existing.id, target_ip=target_ip)
            return existing

    clean_name = (target_name or f"HTB-{target_ip}").strip()[:100]
    category = "Starting Point" if "starting-point" in authorized_link.lower() else "Machines"
    return create_target(
        db,
        name=clean_name,
        category=category,
        difficulty="Tier 0" if category == "Starting Point" else "Easy",
        operating_system="Unknown",
        target_ip=target_ip,
        tags=f"ai-unit, {authorized_link[:120]}" if authorized_link else "ai-unit",
    )


def run_ai_unit(
    db: Session,
    *,
    target_id: int | None = None,
    authorized_link: str | None = None,
    target_ip: str | None = None,
    target_name: str | None = None,
    activate_now: bool = False,
    authorization_confirmed: bool | None = None,
) -> dict:
    """Execute the activated AI Kali Unit workflow on an authorized HTB target/link inside Kali."""
    if any(
        val is not None
        for val in (authorized_link, target_ip, target_name, authorization_confirmed)
    ) or activate_now:
        update_ai_unit_config(
            db,
            activated=True if activate_now else None,
            authorized_link=authorized_link,
            target_ip=target_ip,
            target_name=target_name,
            authorization_confirmed=authorization_confirmed,
        )

    state = get_ai_unit_state(db)
    if not state["activated"]:
        raise ValueError("AI Kali Unit is not activated yet. Enable Activate AI Unit first.")
    if not state["authorization_confirmed"]:
        raise ValueError("Explicit HTB lab authorization confirmation is required before running AI Kali Unit.")

    effective_link = state["authorized_link"]
    effective_ip = (target_ip or state["target_ip"] or "").strip()
    effective_name = (target_name or state["target_name"] or "").strip()

    if effective_link:
        validate_authorized_htb_link(effective_link)

    if target_id is not None:
        t_obj = get_target(db, target_id)
        if not effective_ip:
            effective_ip = t_obj.target_ip or ""
        if not effective_name:
            effective_name = t_obj.name

    if not effective_ip:
        raise ValueError("Provide a private HTB target IP (e.g. 10.129.x.x) for Kali to enumerate.")

    target = _bind_or_create_target(
        db,
        target_id=target_id,
        target_name=effective_name,
        target_ip=effective_ip,
        authorized_link=effective_link,
    )
    validated_ip = validate_authorized_target_ip(target)

    enum_result = auto_enumerate_htb_target(db, target_id=target.id, confirm=True)
    open_ports = enum_result.get("open_ports", [])
    commands = _build_terminal_commands(validated_ip, open_ports, target.name)

    port_lines = "\n".join(
        f"- {p['port']}/{p['proto']} {p['service']} {p['banner']}" for p in open_ports
    ) or "No open ports detected in top 1000 TCP scan."
    llm_prompt = (
        f"Authorized HTB Target: {target.name} ({validated_ip})\n"
        f"Authorized Link: {effective_link or 'Direct HTB VPN Lab IP'}\n"
        f"Discovered Services:\n{port_lines}\n\n"
        f"Nmap snippet:\n{(enum_result.get('nmap_output') or '')[:2200]}\n\n"
        "Summarize the attack surface and give prioritized Kali enumeration commands."
    )
    llm_summary, used_engine = _reason_with_optional_llm(
        provider=state["provider"],
        model=state["model"],
        api_key=_get_decrypted_api_key(db),
        endpoint_url=state["endpoint_url"],
        prompt_text=llm_prompt,
    )

    deterministic_summary = (
        f"Target {target.name} ({validated_ip}) scanned cleanly from Kali via HTB tun0. "
        f"Discovered {len(open_ports)} open port(s): {enum_result.get('discovered_services')}."
    )
    summary = llm_summary or deterministic_summary

    existing_ai_note = db.scalar(
        select(CtfNote).where(
            CtfNote.target_id == target.id,
            CtfNote.title == "AI Kali Unit Assessment",
        )
    )
    note_md = (
        f"### AI Kali Unit ({used_engine})\n"
        f"- **Authorized Scope**: {effective_link or validated_ip}\n"
        f"- **Discovered Services**: {enum_result.get('discovered_services')}\n\n"
        f"{summary}\n\n"
        "### Ready-to-Run Kali Commands\n"
        + "\n".join(f"- **{c['label']}**: `{c['command']}`" for c in commands)
    )
    if existing_ai_note is None:
        create_note(
            db,
            target_id=target.id,
            section="AI Kali Unit",
            title="AI Kali Unit Assessment",
            content_markdown=note_md,
        )
    else:
        existing_ai_note.content_markdown = note_md
        db.commit()

    report = {
        "status": "completed",
        "executed_at_utc": datetime.now(timezone.utc).isoformat(),
        "engine_used": used_engine,
        "authorized_link": effective_link,
        "target_id": target.id,
        "target_name": target.name,
        "target_ip": validated_ip,
        "open_ports": open_ports,
        "discovered_services": enum_result.get("discovered_services"),
        "steps": enum_result.get("steps", []),
        "summary": summary,
        "recommended_commands": commands,
        "nmap_output": enum_result.get("nmap_output"),
    }
    upsert_setting_value(db, "ai_unit.last_run", json.dumps(report), "Latest AI Kali Unit execution report")

    record_audit_log(
        db,
        actor="ai_unit",
        action="ai_unit_completed",
        resource_type="htb_target",
        resource_id=str(target.id),
        details=f"AI Kali Unit ({used_engine}) finished authorized work on {target.name} ({validated_ip}).",
    )
    return report


def analyze_terminal_context(
    db: Session,
    *,
    question: str,
    terminal_output: str = "",
) -> dict:
    """Analyze Kali terminal output or answer a question for the active authorized HTB target."""
    state = get_ai_unit_state(db)
    if not state["activated"] or not state["authorization_confirmed"]:
        raise ValueError("Activate AI Kali Unit and confirm HTB lab authorization first.")

    target_ip = state["target_ip"] or "<TARGET_IP>"
    target_name = state["target_name"] or "HTB Target"
    parsed_ports = parse_nmap_open_ports(terminal_output)
    commands = _build_terminal_commands(target_ip, parsed_ports, target_name)

    prompt = (
        f"Active HTB Target: {target_name} ({target_ip})\n"
        f"Authorized Link: {state['authorized_link'] or 'Direct Lab IP'}\n"
        f"Operator Question: {question.strip()}\n"
    )
    if terminal_output.strip():
        prompt += f"\nRecent Kali Output:\n{terminal_output.strip()[:2500]}\n"

    llm_answer, used_engine = _reason_with_optional_llm(
        provider=state["provider"],
        model=state["model"],
        api_key=_get_decrypted_api_key(db),
        endpoint_url=state["endpoint_url"],
        prompt_text=prompt,
    )

    if not llm_answer:
        q_lower = question.lower()
        hints = [f"Authorized Target: **{target_name}** (`{target_ip}`)"]
        if parsed_ports:
            hints.append("Detected open ports in output: " + ", ".join(f"{p['port']}/{p['service']}" for p in parsed_ports))
        if "smb" in q_lower or "445" in terminal_output:
            hints.append(f"Next SMB check: run `smbclient -L //{target_ip} -N` and then connect to any non-administrative share with `smbclient //{target_ip}/<SHARE> -N`.")
        elif "http" in q_lower or "web" in q_lower or "80" in terminal_output:
            hints.append(f"Next Web check: inspect headers/source (`curl -sSik http://{target_ip}/`) and enumerate directories (`gobuster dir -u http://{target_ip} -w /usr/share/wordlists/dirb/common.txt`).")
        elif "down" in terminal_output.lower() or "0 hosts up" in terminal_output.lower():
            hints.append(f"Host blocked ICMP ping probes; add `-Pn` to Nmap (`nmap -Pn -sC -sV {target_ip}`) and verify `ip route` routes `10.129.0.0/16` via `tun0`.")
        else:
            hints.append("Use the recommended Kali commands below directly in your active SSH session.")
        llm_answer = "\n".join(hints)

    return {
        "engine_used": used_engine,
        "answer": llm_answer,
        "recommended_commands": commands,
    }
