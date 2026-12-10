#!/usr/bin/env python3
"""
Import a CSV list of routers into a WinBox (v4 / beta) .cdb address book.

The binary .cdb encoding is taken from:
https://github.com/alireza-k7/winbox-wbx-to-cdb/blob/main/wbx_to_cdb.py

Expected CSV columns (header row required, case-insensitive, order free):
    name, address, username, password, group
Optional:
    note    (if present, it is stored as the note; otherwise "name" is used)

Example CSV:
    name,address,username,password,group
    Core-R1,10.0.0.1,admin,secret1,Core
    Branch-01,192.168.88.1:8291,admin,secret2,Branches
"""

from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path

CDB_MAGIC = bytes.fromhex("0df01dc0")
CDB_RECORD_PREFIX = b"M2\x07\x00\x00\x01\x01\x00\xfe\x09"
MAX_ENTRIES_PER_FILE = 255  # record index is a single byte in this encoding

# Accepted header aliases -> internal field name
COLUMN_ALIASES = {
    "name": "name", "node": "name", "node name": "name", "node_name": "name",
    "nodename": "name", "hostname": "name", "identity": "name",
    "address": "host", "host": "host", "ip": "host", "ip address": "host",
    "ip_address": "host", "addr": "host",
    "username": "login", "user": "login", "login": "login", "user name": "login",
    "password": "pwd", "pass": "pwd", "pwd": "pwd",
    "group": "group", "folder": "group",
    "note": "note", "notes": "note", "comment": "note", "description": "note",
}


# --------------------------------------------------------------------------- #
# CDB encoding (same as wbx_to_cdb.py)
# --------------------------------------------------------------------------- #
def encode_cdb_field(field_id: int, value: str, flag: int = 0x00) -> bytes:
    raw = value.encode("utf-8")
    if len(raw) > 255:
        raise ValueError(f"value too long for field {field_id} (max 255 bytes): {value[:40]}...")
    return field_id.to_bytes(2, "little") + bytes([flag, 0x21, len(raw)]) + raw


def encode_cdb_record(index: int, entry: dict[str, str]) -> bytes:
    if not 1 <= index <= MAX_ENTRIES_PER_FILE:
        raise ValueError("record index out of range (1..255)")

    record = bytearray(CDB_RECORD_PREFIX + bytes([index]))
    record += encode_cdb_field(1, entry["host"])
    record += encode_cdb_field(2, entry["login"])
    record += encode_cdb_field(3, entry["pwd"])
    record += encode_cdb_field(4, entry["note"])
    record += encode_cdb_field(9, entry["group"], flag=0xFE)
    record += encode_cdb_field(8, "mine")
    record += encode_cdb_field(12, "<own>")
    record += encode_cdb_field(11, "")
    return len(record).to_bytes(4, "little") + record


def build_cdb(entries: list[dict[str, str]]) -> bytes:
    out = bytearray(CDB_MAGIC)
    for i, entry in enumerate(entries, start=1):
        out += encode_cdb_record(i, entry)
    return bytes(out)


# --------------------------------------------------------------------------- #
# CSV reading
# --------------------------------------------------------------------------- #
def read_csv(path: Path, delimiter: str | None, encoding: str) -> list[dict[str, str]]:
    text = path.read_text(encoding=encoding)
    if not text.strip():
        raise ValueError("CSV file is empty")

    if delimiter is None:
        try:
            delimiter = csv.Sniffer().sniff(text.splitlines()[0], delimiters=",;\t|").delimiter
        except csv.Error:
            delimiter = ","

    reader = csv.DictReader(text.splitlines(), delimiter=delimiter)
    if not reader.fieldnames:
        raise ValueError("CSV has no header row")

    # Map CSV headers to internal names
    header_map: dict[str, str] = {}
    for col in reader.fieldnames:
        key = (col or "").strip().lower()
        if key in COLUMN_ALIASES:
            header_map[col] = COLUMN_ALIASES[key]

    found = set(header_map.values())
    missing = [c for c in ("host", "login") if c not in found]
    if missing:
        raise ValueError(
            "CSV is missing required column(s): "
            + ", ".join({"host": "address", "login": "username"}[m] for m in missing)
            + f"  (found headers: {', '.join(reader.fieldnames)})"
        )

    entries: list[dict[str, str]] = []
    for line_no, row in enumerate(reader, start=2):
        e = {"name": "", "host": "", "login": "", "pwd": "", "group": "", "note": ""}
        for col, field in header_map.items():
            e[field] = (row.get(col) or "").strip()

        if not any(e.values()):
            continue  # skip blank lines
        if not e["host"]:
            raise ValueError(f"line {line_no}: address is empty")
        if not e["login"]:
            raise ValueError(f"line {line_no}: username is empty")

        # WinBox shows the note as the entry's label, so use the node name there
        # unless a separate note column was supplied.
        if not e["note"]:
            e["note"] = e["name"]
        elif e["name"]:
            e["note"] = f"{e['name']} - {e['note']}"

        entries.append(e)

    if not entries:
        raise ValueError("no data rows found in CSV")
    return entries


# --------------------------------------------------------------------------- #
# Main
# --------------------------------------------------------------------------- #
def chunks(seq: list, size: int):
    for i in range(0, len(seq), size):
        yield seq[i:i + size]


def main() -> None:
    p = argparse.ArgumentParser(
        description="Import a CSV (name, address, username, password, group) into a WinBox .cdb file."
    )
    p.add_argument("input", type=Path, help="source .csv file")
    p.add_argument("-o", "--output", type=Path,
                   help="output .cdb path (default: input name with .cdb extension)")
    p.add_argument("-d", "--delimiter",
                   help="CSV delimiter (default: auto-detect among , ; TAB |)")
    p.add_argument("-e", "--encoding", default="utf-8-sig",
                   help="CSV encoding (default: utf-8-sig, handles Excel BOM)")
    p.add_argument("--sort", action="store_true",
                   help="sort entries by group, then name")
    p.add_argument("--split", action="store_true",
                   help="if more than 255 entries, write several files (_1.cdb, _2.cdb, ...)")
    args = p.parse_args()

    try:
        if not args.input.exists():
            raise ValueError(f"input file not found: {args.input}")
        delim = "\t" if args.delimiter in ("\\t", "tab", "TAB") else args.delimiter

        entries = read_csv(args.input, delim, args.encoding)
        if args.sort:
            entries.sort(key=lambda e: (e["group"].lower(), e["note"].lower()))

        output = (args.output or args.input).with_suffix(".cdb")

        if len(entries) > MAX_ENTRIES_PER_FILE and not args.split:
            raise ValueError(
                f"{len(entries)} entries found; one .cdb holds at most {MAX_ENTRIES_PER_FILE}. "
                "Use --split to write multiple files."
            )

        parts = list(chunks(entries, MAX_ENTRIES_PER_FILE))
        for n, part in enumerate(parts, start=1):
            target = output if len(parts) == 1 else output.with_name(f"{output.stem}_{n}.cdb")
            target.write_bytes(build_cdb(part))
            print(f"Created {target} ({len(part)} entries)")

        groups = sorted({e["group"] for e in entries if e["group"]})
        no_pwd = sum(1 for e in entries if not e["pwd"])
        print(f"Total entries: {len(entries)} | groups: {len(groups)}"
              + (f" ({', '.join(groups)})" if groups else ""))
        if no_pwd:
            print(f"Warning: {no_pwd} entr{'y has' if no_pwd == 1 else 'ies have'} no password")

    except (ValueError, UnicodeDecodeError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        raise SystemExit(1) from exc


if __name__ == "__main__":
    main()
