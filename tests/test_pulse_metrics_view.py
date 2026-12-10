"""Tests for the per-story view the dashboard reads from the ledger."""

import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "skills/bmad-pulse-dashboard/scripts"
sys.path.insert(0, str(SCRIPTS))

from pulse_metrics_view import actual_hours, as_pulse_metrics, read_date  # noqa: E402


def story(key="1", status="accepted", sessions=(), metrics=None, spec="", id=None,
          identity_source="bmad-loop", **extra):
    return {"identity": {"id": id or key, "spec_folder": spec, "key": key, "source": identity_source},
            "status": status, "metrics": dict(metrics or {}), "sessions": list(sessions), **extra}


def down(hours, role="dev", **extra):
    return {"run": "r", "task": f"t-{role}-{hours}", "role": role, "phase": "downstream",
            "hours": hours, **extra}


def up(hours):
    return {"run": "r", "task": f"u-{hours}", "role": "dev", "phase": "upstream", "hours": hours}


def test_recorded_hours_win_over_computed_ones():
    assert actual_hours(story(metrics={"actual_hours": 3.0}, sessions=[down(1.0)])) == 3.0


def test_hours_are_the_downstream_sessions_of_an_accepted_story():
    assert actual_hours(story(sessions=[up(5.0), down(1.0), down(0.5)])) == 1.5
    assert actual_hours(story(status="open", sessions=[down(1.0)])) is None


def test_a_session_without_hours_counts_as_zero_unless_none_has_hours():
    assert actual_hours(story(sessions=[down(None), down(1.0)])) == 1.0
    assert actual_hours(story(sessions=[down(None)])) is None
    assert actual_hours(story(sessions=[up(2.0)])) is None


def test_derived_fields():
    e = as_pulse_metrics([story(key="4.2", sessions=[down(1.0), down(1.0, role="review")], metrics={
        "estimated_hours": 4.0, "estimated_hours_reference": 70.0, "bcp_total": 14,
        "bcp_at_start": {"total": 14}})])["4.2"]
    assert e["actual_hours"] == 2.0 and e["leverage_ratio"] == 2.0
    assert e["estimate_error_pct"] == 50.0 and e["leverage_vs_reference"] == 35.0
    assert e["bcp_recorded"] == {"total": 14, "h_per_bcp_actual": 0.1429,
                                 "h_per_bcp_estimated": 0.2857, "drift_pct": -50.0}
    assert (e["review_cycles"], e["first_pass"], e["dev_count"]) == (1, True, 1)


def test_only_downstream_sessions_count_for_the_process_fields():
    e = as_pulse_metrics([story(sessions=[up(1.0), down(1.0), down(1.0, role="review"),
                                          down(1.0, role="review")])])["1"]
    assert (e["review_cycles"], e["first_pass"], e["dev_count"]) == (2, False, 1)


def test_the_bcp_total_falls_back_to_the_start_snapshot():
    e = as_pulse_metrics([story(sessions=[down(2.0)], metrics={
        "estimated_hours": 4.0, "bcp_at_start": {"total": 8}})])["1"]
    assert e["bcp_recorded"]["total"] == 8 and e["bcp_recorded"]["h_per_bcp_actual"] == 0.25


def test_recorded_fields_are_never_replaced():
    e = as_pulse_metrics([story(key="1", metrics={"actual_hours": 2.0, "estimated_hours": 4.0,
        "leverage_ratio": 9.9, "first_pass": False})])["1"]
    assert (e["leverage_ratio"], e["first_pass"]) == (9.9, False)


def test_nothing_is_derived_without_its_inputs():
    e = as_pulse_metrics([story(metrics={"category": "web"})])["1"]
    assert e == {"category": "web"}
    e = as_pulse_metrics([story(sessions=[down(1.0)])])["1"]
    assert "leverage_ratio" not in e and "estimate_error_pct" not in e and "bcp_recorded" not in e


def test_start_and_end_come_from_the_sessions_and_the_closing():
    e = as_pulse_metrics([story(sessions=[down(1.0, started_at="2026-01-02T10:00:00")],
                                accepted_at="2026-01-02T12:00:00")])["1"]
    assert (e["start_ts"], e["end_ts"]) == ("2026-01-02T10:00:00", "2026-01-02T12:00:00")
    e = as_pulse_metrics([story(sessions=[down(1.0, started_at="2026-01-02T10:00:00")],
                                accepted_at="2026-01-02T12:00:00",
                                metrics={"start_ts": "2026-01-01T08:00:00", "end_ts": "2026-01-01T09:00:00"})])["1"]
    assert (e["start_ts"], e["end_ts"]) == ("2026-01-01T08:00:00", "2026-01-01T09:00:00")


def test_identity_and_sessions_are_not_copied():
    e = as_pulse_metrics([story(sessions=[down(1.0)])])["1"]
    assert "identity" not in e and "sessions" not in e


def test_the_input_is_not_changed():
    s = story(sessions=[down(1.0)], metrics={"estimated_hours": 2.0})
    as_pulse_metrics([s])
    assert s["metrics"] == {"estimated_hours": 2.0}


def test_oldest_first_open_last_mixing_naive_and_aware_times():
    keys = list(as_pulse_metrics([story(key="open", status="open"),
        story(key="b", accepted_at="2026-02-01T00:00:00-03:00"),
        story(key="a", metrics={"end_ts": "2026-01-01T00:00:00"})]))
    assert keys == ["a", "b", "open"]


def test_ties_keep_the_input_order():
    at = "2026-01-01T00:00:00+00:00"
    assert list(as_pulse_metrics([story(key=k, accepted_at=at) for k in "cab"])) == ["c", "a", "b"]


def test_an_unreadable_date_makes_the_story_undated_not_an_error():
    keys = list(as_pulse_metrics([story(key="x", metrics={"end_ts": "yesterday"}),
                                  story(key="a", accepted_at="2026-01-01T00:00:00"),
                                  story(key="open", status="open")]))
    assert keys == ["a", "x", "open"]


def test_read_date_is_none_for_text_that_is_not_a_date():
    assert read_date("yesterday") is None and read_date(None) is None
    assert read_date("2026-01-01T00:00:00Z").utcoffset().total_seconds() == 0


def legacy(**metrics):
    return story(key="k", metrics=metrics, identity_source="legacy")


def test_a_legacy_story_with_recorded_hours_is_returned_as_recorded():
    e = as_pulse_metrics([legacy(actual_hours=2.0, estimated_hours=3.0, category="web",
                                 bcp_at_start={"total": 5}, estimated_hours_reference=9.0)])["k"]
    assert e == {"actual_hours": 2.0, "estimated_hours": 3.0, "category": "web",
                 "bcp_at_start": {"total": 5}, "estimated_hours_reference": 9.0}


def test_a_legacy_story_closed_later_by_sessions_is_derived():
    s = story(key="k", sessions=[down(1.0)], metrics={"estimated_hours": 2.0},
              identity_source="legacy")
    assert as_pulse_metrics([s])["k"]["leverage_ratio"] == 2.0


def test_a_shared_key_never_loses_a_story():
    entries = as_pulse_metrics([story(key="4.1", id="1", spec="plans/a", metrics={"category": "a"}),
                                story(key="4.1", id="1", spec="plans/b", metrics={"category": "b"})])
    assert list(entries) == ["4.1", "b--1"]
    assert (entries["4.1"]["category"], entries["b--1"]["category"]) == ("a", "b")
