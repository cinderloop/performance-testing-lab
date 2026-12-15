"""Interventions (ADR 0012): parsing, commands and the clean-up after a run."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from perflab import compose
from perflab.interventions import Intervention, failures, parse, set_flag, undo
from perflab.paths import FLAGS_FILE, ROOT, UPSTREAM_DIR
from perflab.runner import k6_command, overlay_record


def test_parse_valid_specs() -> None:
    assert parse("180:cpus:product-catalog:0.2") == Intervention(
        180, "cpus", "product-catalog", "0.2"
    )
    assert parse("450:pause:product-catalog") == Intervention(450, "pause", "product-catalog")
    assert parse("0.5:unpause:cart").at_s == 0.5


@pytest.mark.parametrize(
    ("spec", "message"),
    [
        ("180:cpus:product-catalog", "needs a value"),
        ("180:cpus:product-catalog:-1", ">= 0"),
        ("180:cpus:product-catalog:lots", ">= 0"),
        ("180:pause:product-catalog:1", "takes no value"),
        ("180:kill:product-catalog", "action must be"),
        ("180:pause:grafana", "isn't an app-tier service"),
        ("180:pause:k6", "isn't an app-tier service"),
        ("soon:pause:cart", "isn't a number"),
        ("-5:pause:cart", ">= 0"),
        ("pause:cart", "expected"),
    ],
)
def test_parse_rejects(spec: str, message: str) -> None:
    with pytest.raises(ValueError, match=message):
        parse(spec)


def test_commands() -> None:
    assert parse("1:cpus:cart:0.5").command("cart", 16) == [
        "docker",
        "update",
        "--cpus",
        "0.5",
        "cart",
    ]
    assert parse("1:pause:cart").command("cart", 16) == ["docker", "pause", "cart"]


def test_zero_cpus_is_sent_as_the_full_count() -> None:
    # `docker update --cpus 0` exits 0 and leaves the limit in place (found in experiment 01).
    assert parse("1:cpus:cart:0").command("cart", 16)[3] == "16"


def test_checks_compare_what_docker_inspect_shows() -> None:
    assert parse("1:cpus:cart:0.24").check(16) == ("{{.HostConfig.NanoCpus}}", "240000000")
    assert parse("1:cpus:cart:0").check(16) == ("{{.HostConfig.NanoCpus}}", "16000000000")
    assert parse("1:pause:cart").check(16) == ("{{.State.Paused}}", "true")
    assert parse("1:unpause:cart").check(16) == ("{{.State.Paused}}", "false")


def test_undo_restores_what_is_left_applied() -> None:
    left = [parse("1:cpus:cart:0.5"), parse("2:pause:product-catalog")]
    assert undo(left) == [
        Intervention(0, "cpus", "cart", "0"),
        Intervention(0, "unpause", "product-catalog"),
    ]
    # Already restored within the run: nothing to undo.
    done = [
        parse("1:cpus:cart:0.5"),
        parse("2:cpus:cart:0"),
        parse("3:pause:cart"),
        parse("4:unpause:cart"),
    ]
    assert undo(done) == []


def test_failures_make_the_run_invalid() -> None:
    records = [
        {"planned_s": 180, "action": "cpus", "service": "cart", "ok": True},
        {"planned_s": 450, "action": "pause", "service": "cart", "ok": False, "error": "boom"},
    ]
    assert failures(records) == ["intervention failed: 450s pause cart (boom)"]


def test_k6_cpu_limit_goes_on_the_container() -> None:
    cmd = k6_command(
        image="img",
        network="net",
        container="k6-x",
        scenario="scenarios/smoke.ts",
        results=Path("/tmp/r"),
        env={},
        k6_args=[],
        cpus=0.25,
    )
    i = cmd.index("--cpus")
    assert cmd[i + 1] == "0.25"
    assert i < cmd.index("img")  # a docker option, before the image
    assert "--cpus" not in k6_command(
        image="img",
        network="net",
        container="k6-x",
        scenario="scenarios/smoke.ts",
        results=Path("/tmp/r"),
        env={},
        k6_args=[],
    )


def test_overlays_must_live_in_demo_experiments(tmp_path: Path) -> None:
    stray = tmp_path / "x.yaml"
    stray.write_text("services: {}\n")
    with pytest.raises(ValueError, match="demo/experiments"):
        compose.use_overlays([stray])
    compose.use_overlays([])


def test_overlay_record_accepts_relative_and_absolute_paths(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # A relative path (what the docs use) crashed the manifest after a full measured run.
    rel = "demo/experiments/catalog-cpu-mild.yaml"
    monkeypatch.chdir(ROOT)
    assert overlay_record(Path(rel)) == overlay_record(ROOT / rel)
    assert overlay_record(Path(rel))["path"] == rel


FLAGS = {"paymentFailure": ["10%", "25%", "off"], "adHighCpu": ["off", "on"]}


def test_parse_flag() -> None:
    assert parse("360:flag:paymentFailure:25%", FLAGS) == Intervention(
        360, "flag", "paymentFailure", "25%"
    )


@pytest.mark.parametrize(
    ("spec", "message"),
    [
        ("360:flag:noSuchFlag:on", "isn't a flag"),
        ("360:flag:adHighCpu:maybe", "accepts off, on"),
        ("360:flag:adHighCpu", "accepts off, on"),
    ],
)
def test_parse_flag_rejects(spec: str, message: str) -> None:
    with pytest.raises(ValueError, match=message):
        parse(spec, FLAGS)


@pytest.mark.skipif(
    not (UPSTREAM_DIR / FLAGS_FILE).exists(), reason="needs the fetched demo (`make fetch`)"
)
def test_the_pinned_flag_file_parses() -> None:
    # Every flag the experiments use exists in the pinned demo with these variants.
    for spec in (
        "1:flag:paymentFailure:25%",
        "1:flag:productCatalogLockContention:on",
        "1:flag:adHighCpu:on",
        "1:flag:recommendationCacheFailure:on",
        "1:flag:kafkaQueueProblems:on",
        "1:flag:emailMemoryLeak:100x",
    ):
        assert parse(spec).action == "flag"


def test_undo_turns_flags_back_off() -> None:
    on = Intervention(1, "flag", "adHighCpu", "on")
    off = Intervention(2, "flag", "adHighCpu", "off")
    assert undo([on]) == [Intervention(0, "flag", "adHighCpu", "off")]
    assert undo([on, off]) == []


def test_set_flag_changes_only_the_default_variant(tmp_path: Path) -> None:
    f = tmp_path / "flags.json"
    f.write_text(json.dumps({"flags": {"adHighCpu": {"defaultVariant": "off", "x": 1}}}))
    set_flag("adHighCpu", "on", f)
    assert json.loads(f.read_text()) == {"flags": {"adHighCpu": {"defaultVariant": "on", "x": 1}}}
