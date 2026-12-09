#!/usr/bin/env python3
"""Tests for oura_backfill_breathing. Run: uv run --project . python test_backfill_breathing.py"""
import tempfile

import oura_backfill_breathing as bb
import oura_client

NOTE = """# 2026-10-15

## 🩺 Bio-Log

| Metric | Value | Status |
| :--- | :--- | :--- |
| **Steps** | `4810` | - |
| **HRV** | `10 ms` | - |
| **RHR** | `54 bpm` | + |
| **Readiness** | `76` | - |

*synced 09:24 · Oura*

---

## Later
| **RHR** | not the Bio-Log | |
"""


def test_inserts_after_rhr_only():
    new = bb.insert_breathing_row(NOTE, 14.4)
    assert "| **RHR** | `54 bpm` | + |\n| **Breathing** | `14.4 /min` | |\n| **Readiness**" in new, new
    assert new.count("Breathing") == 1
    assert new.replace("| **Breathing** | `14.4 /min` | |\n", "") == NOTE   # nothing else changed
    print("ok test_inserts_after_rhr_only")


def test_idempotent():
    once = bb.insert_breathing_row(NOTE, 14.4)
    assert bb.insert_breathing_row(once, 15.0) is None
    print("ok test_idempotent")


def test_skips_without_table():
    assert bb.insert_breathing_row("# note\n\n## 🩺 Bio-Log\n\n---\n", 14.4) is None
    assert bb.insert_breathing_row("# no section\n", 14.4) is None
    print("ok test_skips_without_table")


def test_tolerates_obsidian_padding():
    padded = NOTE.replace("| **RHR** | `54 bpm` | + |", "| **RHR**        | `54 bpm` | +      |")
    new = bb.insert_breathing_row(padded, 14.4)
    assert "| +      |\n| **Breathing**" in new, new
    print("ok test_tolerates_obsidian_padding")


def test_matches_live_render():
    # Backfilled rows must read exactly like the ones the daily sync writes.
    m = oura_client.build_bio_log({"sleep": {"data": [
        {"day": "2026-10-02", "type": "long_sleep", "average_breath": 14.625,
         "lowest_heart_rate": 50, "average_hrv": 12}]}}, "2026-10-02")
    assert bb.breathing_row(m["breath"]) in oura_client.render_bio_log_table(m, "08:00")
    assert bb.round_breath("14.625") == m["breath"]
    print("ok test_matches_live_render")


def test_values_file_parsing():
    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False) as f:
        f.write("2026-10-01 15.5 66.25 10\n2026-10-02 14.625 60.0 11\n"
                "n 70 baseline mean 14.77 sd 0.71\n")
    assert bb.breaths_from_file(f.name) == {"2026-10-01": 15.5, "2026-10-02": 14.6}
    print("ok test_values_file_parsing")


if __name__ == "__main__":
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    for fn in fns:
        fn()
    print(f"\nALL {len(fns)} TESTS PASSED")
