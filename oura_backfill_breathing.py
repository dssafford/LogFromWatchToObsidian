#!/usr/bin/env python3
"""Add the Breathing row to past Bio-Log tables, touching nothing else.

    uv run python oura_backfill_breathing.py                     # dry run, last 60 days, from Oura
    uv run python oura_backfill_breathing.py --write --days 90
    uv run python oura_backfill_breathing.py --write --values breath.txt

The Breathing row was added to the Bio-Log on 2026-12-09. Older tables were
written without it, and oura_backfill.py --force would re-render (and so
rewrite) every other row too. This inserts only the new row, right after RHR,
where render_bio_log_table puts it. Notes that already have it, or have no
Bio-Log table, are skipped.

--values reads "YYYY-MM-DD <breaths/min> ..." lines (extra columns ignored)
instead of calling Oura, for running where the Oura login isn't available.
"""
import re
import sys
from datetime import datetime, timedelta

import oura_client
import server
from oura_backfill import MARKER, biolog_section

RHR_ROW = re.compile(r"^\|\s*\*\*RHR\*\*.*$", re.MULTILINE)


def breathing_row(breath: float) -> str:
    return f"| **Breathing** | `{breath:.1f} /min` | |"


def insert_breathing_row(content: str, breath: float) -> str | None:
    """The note with a Breathing row after RHR, or None if there's nothing to do
    (no Bio-Log table, no RHR row, or a Breathing row is already there)."""
    section = biolog_section(content)
    if section is None or "**Breathing**" in section:
        return None
    m = RHR_ROW.search(section)
    if not m:
        return None
    start = content.index(MARKER) + len(MARKER)
    at = start + m.end()
    return content[:at] + "\n" + breathing_row(breath) + content[at:]


def round_breath(value) -> float:
    # Same rounding build_bio_log uses, so backfilled and synced rows agree.
    return round(float(value), 1)


def breaths_from_file(path: str) -> dict:
    out = {}
    for line in open(path):
        parts = line.split()
        if len(parts) >= 2 and re.fullmatch(r"\d{4}-\d{2}-\d{2}", parts[0]):
            out[parts[0]] = round_breath(parts[1])
    return out


def breaths_from_oura(first: str, last: str) -> dict:
    token = oura_client.OuraAuth().get_access_token()
    sleep = oura_client._get_collection("sleep", token, first, last)
    out = {}
    d = datetime.strptime(first, "%Y-%m-%d").date()
    end = datetime.strptime(last, "%Y-%m-%d").date()
    while d <= end:
        m = oura_client.build_bio_log({"sleep": sleep}, d.isoformat())
        if m.get("breath") is not None:
            out[d.isoformat()] = m["breath"]
        d += timedelta(days=1)
    return out


def main() -> int:
    write = "--write" in sys.argv
    days = 60
    if "--days" in sys.argv:
        days = int(sys.argv[sys.argv.index("--days") + 1])
    today = datetime.now().date()
    first = (today - timedelta(days=days - 1)).isoformat()

    if "--values" in sys.argv:
        breaths = breaths_from_file(sys.argv[sys.argv.index("--values") + 1])
    else:
        breaths = breaths_from_oura(first, today.isoformat())

    added = skipped = 0
    for i in range(days):
        d = today - timedelta(days=i)
        ds = d.isoformat()
        note = server.get_daily_note_path(datetime(d.year, d.month, d.day))
        if ds not in breaths:
            print(f"{ds}  skip: no Oura breathing rate"); skipped += 1; continue
        if not note.exists():
            print(f"{ds}  skip: no note"); skipped += 1; continue
        new = insert_breathing_row(note.read_text(), breaths[ds])
        if new is None:
            print(f"{ds}  skip: no table, or row already there"); skipped += 1; continue
        if write:
            note.write_text(new)
        print(f"{ds}  {'added' if write else 'would add'} {breaths[ds]:.1f} /min")
        added += 1

    print(f"\n{added} {'added' if write else 'to add (dry run; pass --write)'}, {skipped} skipped")
    return 0


if __name__ == "__main__":
    sys.exit(main())
