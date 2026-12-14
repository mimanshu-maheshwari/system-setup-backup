#!/usr/bin/env python3
"""Run SQLFluff, then apply the project's aligned PostgreSQL table layout."""
from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path


CONSTRAINT_START = re.compile(
    r"\b(?:NOT\s+NULL|NULL|DEFAULT|PRIMARY\s+KEY|UNIQUE|REFERENCES|CHECK|"
    r"GENERATED\b|CONSTRAINT\b|COLLATE\b)\b",
    re.IGNORECASE,
)
COLUMN_NAME = re.compile(r'^(?:"(?:""|[^"])+"|[A-Za-z_][\w$]*)')
CREATE_TABLE = re.compile(
    r"\bCREATE\s+(?:(?:TEMP|TEMPORARY|UNLOGGED)\s+)?TABLE\s+"
    r"(?:IF\s+NOT\s+EXISTS\s+)?(?:[\w$\"]+\.)?[\w$\"]+\s*\(",
    re.IGNORECASE,
)
TABLE_CONSTRAINT = re.compile(
    r"^(?:CONSTRAINT\s+[\w$\"]+\s+)?(?:PRIMARY\s+KEY|UNIQUE|FOREIGN\s+KEY|"
    r"CHECK|EXCLUDE)\b",
    re.IGNORECASE,
)


def project_has_sqlfluff_config(filename: str) -> bool:
    path = Path(filename).resolve().parent
    for parent in (path, *path.parents):
        if (parent / ".sqlfluff").is_file() or (parent / "pyproject.toml").is_file():
            return True
    return False


def split_top_level_commas(body: str) -> list[str] | None:
    parts: list[str] = []
    start = 0
    depth = 0
    quote: str | None = None
    dollar_tag: str | None = None
    i = 0
    while i < len(body):
        if dollar_tag:
            if body.startswith(dollar_tag, i):
                i += len(dollar_tag)
                dollar_tag = None
                continue
            i += 1
            continue
        ch = body[i]
        if quote == "--":
            if ch == "\n":
                quote = None
            i += 1
            continue
        if quote == "/*":
            if body.startswith("*/", i):
                quote = None
                i += 2
            else:
                i += 1
            continue
        if quote:
            if ch == quote:
                if i + 1 < len(body) and body[i + 1] == quote:
                    i += 2
                    continue
                quote = None
            elif ch == "\\" and quote == "'":
                i += 2
                continue
            i += 1
            continue
        if body.startswith("--", i):
            quote = "--"
            i += 2
            continue
        if body.startswith("/*", i):
            quote = "/*"
            i += 2
            continue
        if ch in ("'", '"', "`"):
            quote = ch
            i += 1
            continue
        if ch == "$":
            match = re.match(r"\$[A-Za-z_0-9]*\$", body[i:])
            if match:
                dollar_tag = match.group(0)
                i += len(dollar_tag)
                continue
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
            if depth < 0:
                return None
        elif ch == "," and depth == 0:
            parts.append(body[start:i])
            start = i + 1
        i += 1
    if depth != 0 or quote or dollar_tag:
        return None
    parts.append(body[start:])
    return parts


def find_table_end(sql: str, opening: int) -> int | None:
    depth = 1
    quote: str | None = None
    dollar_tag: str | None = None
    i = opening + 1
    while i < len(sql):
        if dollar_tag:
            if sql.startswith(dollar_tag, i):
                i += len(dollar_tag)
                dollar_tag = None
                continue
            i += 1
            continue
        ch = sql[i]
        if quote == "--":
            if ch == "\n":
                quote = None
            i += 1
            continue
        if quote == "/*":
            if sql.startswith("*/", i):
                quote = None
                i += 2
            else:
                i += 1
            continue
        if quote:
            if ch == quote:
                if i + 1 < len(sql) and sql[i + 1] == quote:
                    i += 2
                    continue
                quote = None
            elif ch == "\\" and quote == "'":
                i += 2
                continue
            i += 1
            continue
        if sql.startswith("--", i):
            quote = "--"
            i += 2
            continue
        if sql.startswith("/*", i):
            quote = "/*"
            i += 2
            continue
        if ch in ("'", '"', "`"):
            quote = ch
            i += 1
            continue
        if ch == "$":
            match = re.match(r"\$[A-Za-z_0-9]*\$", sql[i:])
            if match:
                dollar_tag = match.group(0)
                i += len(dollar_tag)
                continue
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
            if depth == 0:
                return i
        i += 1
    return None


def align_table_body(body: str) -> str:
    parts = split_top_level_commas(body)
    if not parts:
        return body
    parsed: list[tuple[str, str, str, str] | None] = []
    max_name = max_type = 0
    for part in parts:
        match = re.match(r"(\s*)(.*?)(\s*)$", part, re.DOTALL)
        assert match
        prefix, content, suffix = match.groups()
        name_match = COLUMN_NAME.match(content)
        if not name_match or TABLE_CONSTRAINT.match(content):
            parsed.append(None)
            continue
        name = name_match.group(0)
        remainder = content[name_match.end():]
        split = CONSTRAINT_START.search(remainder)
        datatype = (remainder[:split.start()] if split else remainder).strip()
        rest = remainder[split.start():].strip() if split else ""
        if not datatype:
            parsed.append(None)
            continue
        max_name = max(max_name, len(name))
        max_type = max(max_type, len(datatype))
        parsed.append((prefix, name, datatype, (rest + suffix).rstrip()))

    out: list[str] = []
    for part, item in zip(parts, parsed):
        if item is None:
            out.append(part)
            continue
        prefix, name, datatype, rest = item
        formatted = f"{name:<{max_name}} {datatype:<{max_type}}"
        if rest:
            formatted += f" {rest}"
        out.append(prefix + formatted.rstrip())
    return ",".join(out)


def apply_v10_layout(sql: str) -> str:
    output: list[str] = []
    cursor = 0
    for match in CREATE_TABLE.finditer(sql):
        opening = match.end() - 1
        closing = find_table_end(sql, opening)
        if closing is None:
            continue
        prefix = sql[cursor:opening]
        # Put the table's opening parenthesis on its own line, as in V10.
        prefix = re.sub(r"[ \t]+$", "\n", prefix)
        output.append(prefix)
        output.append("(" + align_table_body(sql[opening + 1:closing]) + ")")
        cursor = closing + 1
    output.append(sql[cursor:])
    return "".join(output)


def main() -> int:
    filename = sys.argv[1] if len(sys.argv) > 1 else "stdin.sql"
    input_sql = sys.stdin.read()
    cmd = ["sqlfluff", "format", "--stdin-filename", filename]
    if not project_has_sqlfluff_config(filename):
        cmd.extend(["--dialect", "postgres"])
    cmd.append("-")
    try:
        proc = subprocess.run(cmd, input=input_sql, text=True, capture_output=True)
    except FileNotFoundError:
        print("wusd_sql_format: sqlfluff was not found on PATH", file=sys.stderr)
        return 127
    if proc.returncode:
        sys.stderr.write(proc.stderr)
        return proc.returncode
    sys.stdout.write(apply_v10_layout(proc.stdout))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
