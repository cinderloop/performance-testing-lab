from perflab.phase_marks import from_plan

PLAN = {
    "plan": {
        "scenario": "spike",
        "phases": [
            {
                "name": "baseline",
                "startS": 60,
                "endS": 300,
                "startPerMin": 1186,
                "targetPerMin": 1186,
            },
            {
                "name": "surge",
                "startS": 300,
                "endS": 310,
                "startPerMin": 1186,
                "targetPerMin": 3708,
            },
        ],
    },
    "t0Ms": 1_000_000,
}


def test_one_region_per_phase_aligned_to_k6_start() -> None:
    a = from_plan(PLAN, "r1")
    assert [(x["time"], x["timeEnd"]) for x in a] == [
        (1_060_000, 1_300_000),
        (1_300_000, 1_310_000),
    ]
    assert a[0]["tags"] == ["k6", "r1", "spike"]
    assert a[0]["text"] == "spike · baseline · 1186/min sessions (r1)"
    assert "1186→3708/min" in a[1]["text"]


def test_no_plan_no_annotations() -> None:
    assert from_plan({"plan": None, "t0Ms": 5}, "smoke-run") == []
    assert from_plan({}, "x") == []
