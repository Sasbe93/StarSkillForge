#!/usr/bin/env python3
"""Sanitize failure reports before leaving a local workspace.

Removes user paths, usernames, emails, secrets/tokens, internal ticket IDs,
map/unit/campaign names, long file/code dumps, base64/binary blobs, and raw
game data references while preserving the generic error pattern.

Usage:
  python3 tools/feedback/sanitize.py <file_or_-> [--redact name1,name2] [--json]
"""
from __future__ import annotations

import argparse
import getpass
import json
import os
import re
import sys
from typing import Iterable

GENERIC_FILES = {
    "war3map.j", "war3map.wct", "war3map.wtg", "war3map.w3i", "war3map.w3e",
    "war3map.w3u", "war3map.w3t", "war3map.w3a", "war3map.w3b", "war3map.w3d",
    "war3map.w3q", "war3map.w3h", "war3map.doo", "war3mapunits.doo",
    "war3map.imp", "war3map.shd", "war3map.wpm", "war3map.w3r", "war3map.w3c",
    "war3map.w3s", "war3mapmap.blp", "war3mappreview.tga",
    "common.j", "blizzard.j", "common.ai",
    "mapscript.galaxy", "triggers", "mapinfo", "terrain", "objects",
    "scenario.chk", "staredit/scenario.chk",
}

COMMON_WORDS = {
    "root", "user", "users", "home", "main", "test", "tests", "box", "node",
    "data", "code", "info", "warn", "fail", "pass", "true", "false", "null",
    "none", "file", "path", "name", "game", "unit", "hero", "map", "maps",
    "mod", "mods", "check", "error", "line", "call", "temp", "tmp", "work",
    "admin", "owner", "local", "build", "tools", "docs", "output", "input",
    "trigger", "function", "identifier", "script", "header", "campaign",
}

_TOKEN_PATTERNS = [
    re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9_]{16,}\b"),
    re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}\b"),
    re.compile(r"\bsk-[A-Za-z0-9_-]{16,}\b"),
    re.compile(r"\bhf_[A-Za-z0-9]{16,}\b"),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._~+/=-]{16,}"),
]

_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_FILE_URL_RE = re.compile(r"""file://[^\s"'<>)]+""", re.IGNORECASE)
_UNC_PATH_RE = re.compile(r"""\\\\[A-Za-z0-9._-]+\\[^\s"'<>|;,)]+""")
_WIN_PATH_RE = re.compile(r"""\b[A-Za-z]:\\(?:[^\s"'<>|;,)*?]+\\)*[^\s"'<>|;,)*?]*""")
_WIN_SLASH_PATH_RE = re.compile(r"""\b[A-Za-z]:/(?:[^\s"'<>|;,)*?]+/)*[^\s"'<>|;,)*?]+""")
_POSIX_PATH_RE = re.compile(
    r"""(?<![A-Za-z0-9_:/.-])(?:/(?:home|Users|workspace|workspaces|mnt|root|private|tmp|var|opt|srv|media|cygdrive)/[^\s"'<>|;,)*?]+)"""
)
_USER_FROM_PATH_RE = re.compile(
    r"(?:/home/|/Users/|[A-Za-z]:[\\/]Users[\\/])([A-Za-z0-9._-]{3,40})(?:[\\/]|\b)"
)
_GAME_DATA_RE = re.compile(
    r"""(?i)(?:external[\\/](?:wc3data|jass|TriggerLibs|bw|sc2|kokoro)[^\s"'<>|;,)*?]*|"""
    r"""Base\.SC2Data[\\/][^\s"'<>|;,)*?]*|"""
    r"""Assets[\\/]campaign[\\/][^\s"'<>|;,)*?]*|"""
    r"""Program Files(?: \(x86\))?[\\/](?:Warcraft III|StarCraft(?: II)?|Battle\.net)[^\s"'<>|;,)*?]*|"""
    r"""Documents[\\/](?:Warcraft III|StarCraft(?: II)?)[\\/][^\s"'<>|;,)*?]*|"""
    r"""Dokumente[\\/](?:Warcraft III|StarCraft(?: II)?)[\\/][^\s"'<>|;,)*?]*)"""
)
_TICKET_RE = re.compile(r"\b[tT]\d{4,5}\b")

_BINARY_MAGIC_RE = re.compile(r"(?:MPQ\x1a|MPQ\x1b|HM3W|STRX|WTG!|HMAP|H2CS)")
_BASE64_RE = re.compile(r"(?<![A-Za-z0-9+/=])[A-Za-z0-9+/]{48,}={0,2}(?![A-Za-z0-9+/=])")
_HEX_DUMP_RE = re.compile(r"(?:\b[0-9a-fA-F]{2}[ \t]+){12,}[0-9a-fA-F]{2}\b")
_ESC_HEX_RE = re.compile(r"(?:\\x[0-9a-fA-F]{2}){6,}")
_FENCED_BLOCK_RE = re.compile(r"```[^\n]*\n(.*?)\n```", re.DOTALL)

_ASSET_EXT_RE = re.compile(
    r"(?<![A-Za-z0-9_])([A-Za-z0-9_][A-Za-z0-9_ .-]{0,80})\."
    r"(w3x|w3m|w3n|scx|scm|sc2map|sc2mod|sc2campaign|sc2bank|sc2replay|m3|dds|mdx|mdl|blp|wav|mp3|ogg|mpq|s2ma)\b",
    re.IGNORECASE,
)

_NAMED_ENTITY_RE = re.compile(
    r"\b(map|campaign|mission|unit|hero|mod|race|folder|project|player|author|bank)"
    r"""(\s+)(?:"([^"\n]{2,64})"|'([^'\n]{2,64})')""",
    re.IGNORECASE,
)

_ENV_USER_RE = re.compile(r"(?i)\b(USER|USERNAME|LOGNAME|AUTHOR|HOME)=([^\s,;]+)")

_EXT_LABELS = {
    "w3x": "<map>", "w3m": "<map>", "w3n": "<campaign>",
    "scx": "<map>", "scm": "<map>",
    "sc2map": "<map>", "sc2mod": "<mod>", "sc2campaign": "<campaign>",
    "sc2bank": "<bank>", "sc2replay": "<replay>",
    "m3": "<model>", "dds": "<texture>", "mdx": "<model>", "mdl": "<model>",
    "blp": "<texture>", "wav": "<audio>", "mp3": "<audio>", "ogg": "<audio>",
    "mpq": "<archive>", "s2ma": "<map>",
}


def _collect_os_usernames() -> list[str]:
    names = set()
    for env in ("USER", "USERNAME", "LOGNAME"):
        val = os.environ.get(env, "").strip()
        if val:
            names.add(val)
    try:
        u = getpass.getuser().strip()
        if u:
            names.add(u)
    except Exception:
        pass
    return [n for n in names if len(n) >= 4 and n.lower() not in COMMON_WORDS]


def _replace_term_ci(text: str, term: str, replacement: str) -> str:
    if not term or len(term) < 3:
        return text
    pat = re.compile(r"(?<![A-Za-z0-9_])" + re.escape(term) + r"(?![A-Za-z0-9_])", re.IGNORECASE)
    return pat.sub(replacement, text)


def _strip_fenced_blocks(text: str) -> str:
    def _repl(m: re.Match[str]) -> str:
        lines = m.group(1).splitlines()
        if len(lines) > 5 or len(m.group(1)) > 240:
            return "<trimmed-content>"
        return m.group(0)
    return _FENCED_BLOCK_RE.sub(_repl, text)


def _replace_asset_file(m: re.Match[str]) -> str:
    stem, ext = m.group(1), m.group(2)
    full = f"{stem}.{ext}".lower()
    if full in GENERIC_FILES:
        return m.group(0)
    if stem.lower() in {"war3map", "war3mapmap", "war3mappreview"}:
        return m.group(0)
    return _EXT_LABELS.get(ext.lower(), "<file>")


def sanitize_text(
    text: str,
    extra_terms: Iterable[str] | None = None,
    max_len: int = 600,
    include_os_user: bool = True,
) -> str:
    """Return a sanitized version of *text* safe to review and share publicly."""
    if not text:
        return ""
    out = str(text).replace("\r\n", "\n").replace("\r", "\n")
    # Remove control characters except tab and newline.
    out = _BINARY_MAGIC_RE.sub("<binary>", out)
    out = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", out)

    # Extract usernames present in paths BEFORE stripping paths.
    path_users = []
    for m in _USER_FROM_PATH_RE.finditer(out):
        u = m.group(1)
        if u.lower() not in COMMON_WORDS and len(u) >= 3:
            path_users.append(u)

    # Strip long fenced code dumps and binary blobs.
    out = _strip_fenced_blocks(out)
    out = _ESC_HEX_RE.sub("<binary>", out)
    out = _HEX_DUMP_RE.sub("<binary>", out)
    out = _BASE64_RE.sub("<binary>", out)

    # Secrets and tokens.
    for pat in _TOKEN_PATTERNS:
        out = pat.sub("<redacted-token>", out)

    # Emails and env user assignments.
    out = _EMAIL_RE.sub("<email>", out)
    out = _ENV_USER_RE.sub(lambda m: f"{m.group(1)}=<redacted>", out)

    # Game data paths and filesystem paths.
    out = _GAME_DATA_RE.sub("<game-data>", out)
    out = _FILE_URL_RE.sub("<path>", out)
    out = _UNC_PATH_RE.sub("<path>", out)
    out = _WIN_PATH_RE.sub("<path>", out)
    out = _WIN_SLASH_PATH_RE.sub("<path>", out)
    out = _POSIX_PATH_RE.sub("<path>", out)

    # Map/asset filenames (preserving generic engine file names).
    out = _ASSET_EXT_RE.sub(_replace_asset_file, out)

    # Quoted entity names following keywords like map/campaign/unit/hero/mod.
    def _entity_repl(m: re.Match[str]) -> str:
        kw, sp = m.group(1), m.group(2)
        quote = '"' if m.group(3) is not None else "'"
        val = m.group(3) if m.group(3) is not None else m.group(4)
        if val.startswith("<") and val.endswith(">"):
            return m.group(0)
        return f"{kw}{sp}{quote}<name>{quote}"

    out = _NAMED_ENTITY_RE.sub(_entity_repl, out)

    # Strip extracted path usernames, OS username, and caller-provided names.
    redact_terms = list(path_users)
    if include_os_user:
        redact_terms.extend(_collect_os_usernames())
    if extra_terms:
        redact_terms.extend(t.strip() for t in extra_terms if t and t.strip())
    # Replace longest terms first to avoid partial leftovers.
    for term in sorted(set(redact_terms), key=len, reverse=True):
        out = _replace_term_ci(out, term, "<redacted>")

    # Strip standalone internal ticket numbers.
    out = _TICKET_RE.sub("<ref>", out)

    # Collapse excessive blank lines/whitespace.
    lines = [re.sub(r"[ \t]+", " ", ln).strip() for ln in out.splitlines()]
    lines = [ln for ln in lines if ln]
    if len(lines) > 12:
        lines = lines[:10] + ["<trimmed-content>"]
    out = "\n".join(lines)
    if max_len and len(out) > max_len:
        out = out[: max_len - 20].rstrip() + " ... <trimmed>"
    return out


_SIG_STOP = {"in", "is", "not", "of", "from", "with", "was", "to", "for", "at", "by", "on", "or", "and", "the", "a", "an"}


def normalize_for_signature(text: str, extra_terms: Iterable[str] | None = None) -> str:
    """Normalize an error message so equivalent errors share one stable signature."""
    s = sanitize_text(text, extra_terms=extra_terms, max_len=1000).lower()
    s = re.sub(r"\b0x[0-9a-f]+\b", "<hex>", s)
    s = re.sub(r"\bline\s+\d+\b", "line <n>", s)
    s = re.sub(r"\bcol(?:umn)?\s+\d+\b", "col <n>", s)
    s = re.sub(r"`[^`\n]{1,80}`", "<id>", s)
    s = re.sub(r"'[^'\n]{1,80}'", "<id>", s)
    s = re.sub(r'''"[^"\n]{1,80}"''', "<id>", s)
    s = re.sub(r"\b(?:udg|gg|trig)_[a-z0-9_]+\b", "<ident>", s)
    s = re.sub(
        r"\b(identifier|function|trigger|variable|unit|ability|actor|building|field|symbol|check)\s+([a-z_][a-z0-9_]+)",
        lambda m: m.group(0) if m.group(2) in _SIG_STOP or m.group(2).startswith("<") else f"{m.group(1)} <ident>",
        s,
    )
    s = re.sub(r"\b\d+(?:\.\d+)?\b", "<n>", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def sanitize_report(report: dict, extra_terms: Iterable[str] | None = None) -> dict:
    """Return a sanitized shallow copy of a feedback report dictionary."""
    clean = dict(report)
    for key, limit in (
        ("check_id", 100),
        ("normalized_message", 600),
        ("root_cause", 600),
        ("fix_applied", 600),
        ("pattern", 400),
        ("evidence", 600),
        ("rationale", 600),
        ("scope", 200),
        ("credit", 64),
    ):
        if key in clean and clean[key] is not None:
            clean[key] = sanitize_text(str(clean[key]), extra_terms=extra_terms, max_len=limit)
    # Keep credit simple (single GitHub handle / short display token without spaces if handle).
    if "credit" in clean and clean["credit"]:
        clean["credit"] = clean["credit"].replace("\n", " ").strip()[:64]
    return clean


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Sanitize text or a feedback report JSON before sharing.")
    ap.add_argument("input", help="Input file path, or '-' for stdin")
    ap.add_argument("--redact", default="", help="Comma-separated extra terms (map/unit/campaign names) to redact")
    ap.add_argument("--json", action="store_true", help="Treat input as a feedback report JSON file")
    args = ap.parse_args(argv)

    raw = sys.stdin.read() if args.input == "-" else open(args.input, encoding="utf-8", errors="replace").read()
    terms = [t.strip() for t in args.redact.split(",") if t.strip()]
    if args.json:
        obj = json.loads(raw)
        print(json.dumps(sanitize_report(obj, extra_terms=terms), indent=2, ensure_ascii=True))
    else:
        print(sanitize_text(raw, extra_terms=terms))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
