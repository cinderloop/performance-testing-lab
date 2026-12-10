"""Grafana dashboards for the lab, generated as code (Phase 3).

`perflab dashboards` writes `demo/grafana/dashboards/*.json`; Grafana provisions them read-only
into the "Lab" folder (`demo/grafana/lab-dashboards.yaml`, mounted by `demo/compose.lab.yaml`).
CI checks the committed JSON matches this module, so a dashboard is changed here, never in the UI.

Data intervals (docs/environment.md, "Metric resolution"): k6, app SDKs, span metrics and
docker_stats all arrive every 10 s, frontend SDK metrics every 60 s. Every panel has a minimum
interval of 10 s and a `rate()` window of at least 30 s (three samples), and its description says
which source it reads. Histogram percentiles here are **interpolated within buckets** (k6's OTel
buckets: 0, 5, 10, 25, 50, 75, 100, 250, 500, 750, 1000, 2500, 5000, 7500, 10000 ms). They're fine
for watching a run; analysis always uses the raw per-request data.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from perflab.paths import ROOT

OUT_DIR = ROOT / "demo" / "grafana" / "dashboards"
PROM = {"type": "prometheus", "uid": "webstore-metrics"}
JAEGER_SEARCH = (
    "http://localhost:8080/jaeger/ui/search?service=frontend-proxy"
    "&start=${__from}000&end=${__to}000&limit=50"
)
# Fixed rate window. Grafana's $__rate_interval is 4 x the datasource's scrape interval, which
# upstream declares as 60 s, so it came out at 4 min and smeared a 1-min spike over 4 min. All lab
# series arrive every 10 s, so 30 s always holds three samples.
W = "30s"
K6 = 'job="k6", run_id=~"$run_id"'
APP = 'container_name!~"k6-.*"'

INTERVAL_NOTE = {
    "k6": "k6 OTLP metrics, exported every 10 s; rates over 30 s.",
    "span": "Span metrics from traces (collector span_metrics connector), flushed every 10 s; rates over 30 s.",
    "docker": "docker_stats receiver, every 10 s; rates over 30 s.",
}
BUCKET_NOTE = (
    " Percentiles are interpolated within histogram buckets, so they're approximate; "
    "use the run's raw data (perflab report) for numbers."
)


@dataclass
class Panel:
    title: str
    exprs: list[tuple[str, str]]  # (PromQL, legend)
    unit: str = "short"
    description: str = ""
    kind: str = "timeseries"
    w: int = 12
    h: int = 8
    stack: bool = False
    links: list[dict[str, Any]] = field(default_factory=list)
    thresholds: list[tuple[float, str]] = field(default_factory=list)
    max: float | None = None


def _panel(p: Panel, pid: int, x: int, y: int) -> dict[str, Any]:
    defaults: dict[str, Any] = {"unit": p.unit, "links": p.links}
    if p.max is not None:
        defaults["max"] = p.max
    if p.thresholds:
        defaults["thresholds"] = {
            "mode": "absolute",
            "steps": [{"color": "green", "value": None}]
            + [{"color": c, "value": v} for v, c in p.thresholds],
        }
    if p.kind == "timeseries":
        defaults["custom"] = {
            "drawStyle": "line",
            "lineWidth": 1,
            "fillOpacity": 10 if p.stack else 0,
            "showPoints": "never",
            "spanNulls": False,
            "stacking": {"mode": "normal" if p.stack else "none", "group": "A"},
            "thresholdsStyle": {"mode": "line" if p.thresholds else "off"},
        }
    panel: dict[str, Any] = {
        "id": pid,
        "type": p.kind,
        "title": p.title,
        "description": p.description,
        "datasource": PROM,
        "interval": "10s",
        "gridPos": {"x": x, "y": y, "w": p.w, "h": p.h},
        "fieldConfig": {"defaults": defaults, "overrides": []},
        "targets": [
            {"refId": chr(65 + i), "datasource": PROM, "expr": e, "legendFormat": leg}
            for i, (e, leg) in enumerate(p.exprs)
        ],
    }
    if p.kind == "timeseries":
        panel["options"] = {
            "legend": {
                "displayMode": "table",
                "placement": "right",
                "calcs": ["max", "lastNotNull"],
            },
            "tooltip": {"mode": "multi", "sort": "desc"},
        }
    if p.kind == "table":
        for t in panel["targets"]:
            t["instant"] = True
            t["format"] = "table"
        panel["transformations"] = [{"id": "merge"}]
    return panel


def _row(title: str, pid: int, y: int) -> dict[str, Any]:
    return {
        "id": pid,
        "type": "row",
        "title": title,
        "collapsed": False,
        "gridPos": {"x": 0, "y": y, "w": 24, "h": 1},
        "panels": [],
    }


def dashboard(
    uid: str,
    title: str,
    description: str,
    sections: list[tuple[str, list[Panel]]],
    variables: list[dict[str, Any]],
) -> dict[str, Any]:
    panels: list[dict[str, Any]] = []
    pid, y = 1, 0
    for section, items in sections:
        panels.append(_row(section, pid, y))
        pid, y = pid + 1, y + 1
        x, row_h = 0, 0
        for p in items:
            if x + p.w > 24:
                x, y = 0, y + row_h
                row_h = 0
            panels.append(_panel(p, pid, x, y))
            pid, x, row_h = pid + 1, x + p.w, max(row_h, p.h)
        y += row_h
    return {
        "uid": uid,
        "title": title,
        "description": description,
        "tags": ["lab"],
        "editable": False,
        "graphTooltip": 1,  # shared crosshair: the same instant on every panel
        "refresh": "10s",
        "time": {"from": "now-30m", "to": "now"},
        "timezone": "utc",
        "schemaVersion": 41,
        "templating": {"list": variables},
        "annotations": {
            "list": [
                {
                    "name": "k6 run phases",
                    "datasource": {"type": "grafana", "uid": "-- Grafana --"},
                    "enable": True,
                    "iconColor": "rgba(255, 152, 48, 0.6)",
                    "target": {"type": "tags", "tags": ["k6"], "matchAny": True, "limit": 200},
                }
            ]
        },
        "links": [
            {"title": "Lab dashboards", "type": "dashboards", "tags": ["lab"], "asDropdown": True},
            {
                "title": "Traces in this time range (Jaeger)",
                "type": "link",
                "url": JAEGER_SEARCH,
                "targetBlank": True,
            },
        ],
        "panels": panels,
    }


def _query_var(name: str, label: str, query: str, include_all: bool = True) -> dict[str, Any]:
    return {
        "name": name,
        "label": label,
        "type": "query",
        "datasource": PROM,
        "query": {"query": query, "refId": "v"},
        "definition": query,
        "refresh": 2,  # on time range change
        "includeAll": include_all,
        "multi": True,
        "allValue": ".*",
        "current": {"text": "All", "value": "$__all"} if include_all else {},
        "sort": 2,
    }


RUN_VAR = _query_var("run_id", "k6 run", "label_values(k6_http_reqs_total, run_id)")
SERVICE_VAR = _query_var(
    "service", "service", "label_values(traces_span_metrics_calls_total, service_name)"
)
CONTAINER_VAR = _query_var(
    "container", "container", "label_values(container_memory_usage_total_bytes, container_name)"
)

# ---- shared expressions -------------------------------------------------------------------------

K6_RPS = f"sum(rate(k6_http_reqs_total{{{K6}}}[{W}]))"
# `or ... * 0`: show 0, not "no data", while nothing has failed (the failure series doesn't exist yet).
K6_ALL = f"sum(rate(k6_http_req_failed_total{{{K6}}}[{W}]))"
K6_ERR = (
    f'(sum(rate(k6_http_req_failed_total{{{K6}, condition="nonzero"}}[{W}])) or {K6_ALL} * 0)'
    f" / {K6_ALL}"
)


def _k6_quantile(q: float, by: str, ok: str) -> str:
    return (
        f"histogram_quantile({q}, sum by (le{', ' + by if by else ''}) "
        f'(rate(k6_http_req_duration_milliseconds_bucket{{{K6}, expected_response="{ok}"}}[{W}])))'
    )


SERVER = 'span_kind=~"SPAN_KIND_SERVER|SPAN_KIND_CONSUMER"'
SVC = 'service_name=~"$service"'
SPAN_RATE = f"sum by (service_name) (rate(traces_span_metrics_calls_total{{{SERVER}, {SVC}}}[{W}]))"
MIN_SPAN_RATE = (
    1  # spans/s; below this one error span reads as 100% (accounting, a stalled frontend)
)
SPAN_ERR = (
    f"(sum by (service_name) (rate(traces_span_metrics_calls_total{{{SERVER}, {SVC}, "
    f'status_code="STATUS_CODE_ERROR"}}[{W}])) or {SPAN_RATE} * 0) / ({SPAN_RATE} > {MIN_SPAN_RATE})'
)


def _span_quantile(q: float) -> str:
    return (
        f"histogram_quantile({q}, sum by (le, service_name) "
        f"(rate(traces_span_metrics_duration_milliseconds_bucket{{{SERVER}, {SVC}}}[{W}])))"
    )


CPU_CORES = f'sum by (container_name) (rate(container_cpu_usage_nanoseconds_total{{container_name=~"$container"}}[{W}])) / 1e9'
MEM_PCT = 'max by (container_name) (container_memory_percent_ratio{container_name=~"$container"})'
RESTARTS = (
    'sum by (container_name) (increase(container_restarts_total{container_name=~"$container"}[1m]))'
)


# ---- dashboards ---------------------------------------------------------------------------------


def load_test() -> dict[str, Any]:
    d = INTERVAL_NOTE["k6"]
    return dashboard(
        "lab-k6",
        "Lab: k6 load test",
        "What k6 sent and saw, per run. Filter by run with the k6 run variable.",
        [
            (
                "Load",
                [
                    Panel(
                        "Sessions completed and dropped (per min)",
                        [
                            (f"sum(rate(k6_iterations_total{{{K6}}}[{W}])) * 60", "completed"),
                            (
                                f"sum(rate(k6_dropped_iterations_total{{{K6}}}[{W}])) * 60",
                                "dropped (no free VU)",
                            ),
                        ],
                        "short",
                        d
                        + " Dropped sessions mean the open model couldn't start a session on time.",
                    ),
                    Panel(
                        "Virtual users",
                        [
                            (f"sum(k6_vus{{{K6}}})", "active"),
                            (f"sum(k6_vus_max{{{K6}}})", "allocated"),
                        ],
                        "short",
                        d,
                    ),
                    Panel(
                        "Requests per second by group",
                        [
                            (
                                f"sum by (endpoint_group) (rate(k6_http_reqs_total{{{K6}}}[{W}]))",
                                "{{endpoint_group}}",
                            ),
                        ],
                        "reqps",
                        d,
                        stack=True,
                    ),
                    Panel(
                        "Error rate (failed / all requests)",
                        [(K6_ERR, "error rate")],
                        "percentunit",
                        d
                        + " A request fails when its status isn't the one declared as success (k6/lib/http.ts).",
                        thresholds=[(0.01, "red")],
                        max=1,
                    ),
                ],
            ),
            (
                "Latency (successes and failures separately)",
                [
                    Panel(
                        "Success latency p50 / p95 / p99",
                        [
                            (_k6_quantile(0.5, "", "true"), "p50"),
                            (_k6_quantile(0.95, "", "true"), "p95"),
                            (_k6_quantile(0.99, "", "true"), "p99"),
                        ],
                        "ms",
                        d + BUCKET_NOTE,
                    ),
                    Panel(
                        "Success p95 by group",
                        [
                            (_k6_quantile(0.95, "endpoint_group", "true"), "{{endpoint_group}}"),
                        ],
                        "ms",
                        d
                        + BUCKET_NOTE
                        + " Limits (docs/thresholds.md): page 300 ms, api 200, flags 100.",
                        thresholds=[(100, "orange"), (300, "red")],
                    ),
                    Panel(
                        "Failure latency p50 / p95",
                        [
                            (_k6_quantile(0.5, "", "false"), "p50"),
                            (_k6_quantile(0.95, "", "false"), "p95"),
                        ],
                        "ms",
                        d
                        + BUCKET_NOTE
                        + " Fast failures (refused, 500) and slow ones (10 s timeouts) "
                        "look very different here; that's why they're never mixed with successes.",
                    ),
                    Panel(
                        "Success p95 by endpoint",
                        [
                            (_k6_quantile(0.95, "name", "true"), "{{name}}"),
                        ],
                        "ms",
                        d + BUCKET_NOTE,
                    ),
                ],
            ),
            (
                "Errors",
                [
                    Panel(
                        "Failures per second by status and k6 error code",
                        [
                            (
                                f'sum by (status, error_code) (rate(k6_http_reqs_total{{{K6}, expected_response="false"}}[{W}]))',
                                "{{status}} / {{error_code}}",
                            ),
                        ],
                        "reqps",
                        d
                        + " Status 0 means no HTTP response: 1050 timeout, 1212 connection refused, "
                        "1220 connection reset.",
                        stack=True,
                        links=[
                            {
                                "title": "Failed traces in this range (Jaeger)",
                                "url": JAEGER_SEARCH + "&tags=%7B%22error%22%3A%22true%22%7D",
                                "targetBlank": True,
                            }
                        ],
                    ),
                    Panel(
                        "Timeouts per second (10 s, error code 1050)",
                        [
                            (
                                f'sum(rate(k6_http_reqs_total{{{K6}, error_code="1050"}}[{W}]))',
                                "timeouts",
                            ),
                        ],
                        "reqps",
                        d + " The request timeout is 10 s (ADR 0008).",
                    ),
                    Panel(
                        "Failed checks per second by check",
                        [
                            (
                                f'sum by (check) (rate(k6_checks_total{{{K6}, condition="zero"}}[{W}]))',
                                "{{check}}",
                            ),
                        ],
                        "short",
                        d + " A check fails when a response is wrong even with a success status.",
                        w=24,
                    ),
                ],
            ),
            (
                "Load generator health (Phase 4.6)",
                [
                    Panel(
                        "k6 container CPU (cores)",
                        [
                            (
                                f'sum by (container_name) (rate(container_cpu_usage_nanoseconds_total{{container_name=~"k6-.*"}}[{W}])) / 1e9',
                                "{{container_name}}",
                            ),
                        ],
                        "short",
                        INTERVAL_NOTE["docker"]
                        + " If k6 saturates its CPU, its own timing is wrong.",
                    ),
                    Panel(
                        "k6 container memory",
                        [
                            (
                                'max by (container_name) (container_memory_usage_total_bytes{container_name=~"k6-.*"})',
                                "{{container_name}}",
                            ),
                        ],
                        "bytes",
                        INTERVAL_NOTE["docker"],
                    ),
                ],
            ),
        ],
        [RUN_VAR],
    )


def red() -> dict[str, Any]:
    d = INTERVAL_NOTE["span"]
    return dashboard(
        "lab-red",
        "Lab: RED per service",
        "Rate, errors and duration of every traced service, from span metrics (server and consumer spans).",
        [
            (
                "Rate, errors, duration",
                [
                    Panel("Rate (spans per second)", [(SPAN_RATE, "{{service_name}}")], "reqps", d),
                    Panel(
                        "Error rate (error spans / all)",
                        [(SPAN_ERR, "{{service_name}}")],
                        "percentunit",
                        d
                        + " A span counts as an error when its status is ERROR. Only services with"
                        f" at least {MIN_SPAN_RATE} span/s are shown, so a lone error isn't 100%.",
                        thresholds=[(0.01, "red")],
                        max=1,
                        links=[
                            {
                                "title": "Error traces in this range (Jaeger)",
                                "url": JAEGER_SEARCH + "&tags=%7B%22error%22%3A%22true%22%7D",
                                "targetBlank": True,
                            }
                        ],
                    ),
                    Panel(
                        "Duration p95",
                        [(_span_quantile(0.95), "{{service_name}}")],
                        "ms",
                        d + BUCKET_NOTE,
                    ),
                    Panel(
                        "Duration p50",
                        [(_span_quantile(0.5), "{{service_name}}")],
                        "ms",
                        d + BUCKET_NOTE,
                    ),
                ],
            ),
            (
                "Now",
                [
                    Panel(
                        "Services right now",
                        [
                            (SPAN_RATE, "rate"),
                            (SPAN_ERR, "errors"),
                            (_span_quantile(0.95), "p95 ms"),
                        ],
                        "short",
                        d + " Instant values over the last rate window.",
                        kind="table",
                        w=24,
                        h=10,
                    ),
                ],
            ),
        ],
        [SERVICE_VAR],
    )


def use() -> dict[str, Any]:
    d = INTERVAL_NOTE["docker"]
    return dashboard(
        "lab-use",
        "Lab: USE per container",
        "Utilisation, saturation and errors per container, including k6. No container has a CPU limit "
        "unless an experiment sets one; memory limits are what failed in Phase 2.",
        [
            (
                "Memory (the Phase 2 failure mode)",
                [
                    Panel(
                        "Memory, % of limit",
                        [(MEM_PCT, "{{container_name}}")],
                        "percent",
                        d
                        + " A container at 100% is about to be OOM-killed (or have a process killed).",
                        thresholds=[(80, "orange"), (95, "red")],
                        max=100,
                    ),
                    Panel(
                        "Restarts (per minute)",
                        [(RESTARTS, "{{container_name}}")],
                        "short",
                        d + " Each restart here was a kill at the memory limit in Phase 2.",
                        stack=True,
                    ),
                    Panel(
                        "Memory used",
                        [
                            (
                                'max by (container_name) (container_memory_usage_total_bytes{container_name=~"$container"})',
                                "{{container_name}}",
                            ),
                        ],
                        "bytes",
                        d,
                    ),
                    Panel(
                        "Uptime (resets on restart)",
                        [
                            (
                                'min by (container_name) (container_uptime_seconds{container_name=~"$container"})',
                                "{{container_name}}",
                            ),
                        ],
                        "s",
                        d,
                    ),
                ],
            ),
            (
                "CPU",
                [
                    Panel(
                        "CPU (cores)",
                        [(CPU_CORES, "{{container_name}}")],
                        "short",
                        d + " The Docker VM has 16 vCPUs, shared by every container and k6.",
                    ),
                    Panel(
                        "CPU throttled time (s per s)",
                        [
                            (
                                'sum by (container_name) (rate(container_cpu_throttling_data_throttled_time_nanoseconds_total{container_name=~"$container"}['
                                + W
                                + "])) / 1e9",
                                "{{container_name}}",
                            ),
                        ],
                        "short",
                        d + " Zero unless a CPU limit is set (Phase 4.6, Phase 5).",
                    ),
                ],
            ),
            (
                "Network",
                [
                    Panel(
                        "Network received",
                        [
                            (
                                'sum by (container_name) (rate(container_network_io_usage_rx_bytes_total{container_name=~"$container"}['
                                + W
                                + "]))",
                                "{{container_name}}",
                            ),
                        ],
                        "Bps",
                        d,
                    ),
                    Panel(
                        "Packets dropped",
                        [
                            (
                                'sum by (container_name) (rate(container_network_io_usage_rx_dropped_total{container_name=~"$container"}['
                                + W
                                + ']) + rate(container_network_io_usage_tx_dropped_total{container_name=~"$container"}['
                                + W
                                + "]))",
                                "{{container_name}}",
                            ),
                        ],
                        "short",
                        d,
                    ),
                ],
            ),
        ],
        [CONTAINER_VAR],
    )


def overview() -> dict[str, Any]:
    return dashboard(
        "lab-overview",
        "Lab: load vs system",
        "Load and server-side behaviour on one time axis (shared crosshair). Start here; the other "
        "lab dashboards have the detail.",
        [
            (
                "What k6 did and saw",
                [
                    Panel(
                        "Requests per second (k6)",
                        [(K6_RPS, "requests/s")],
                        "reqps",
                        INTERVAL_NOTE["k6"],
                        w=8,
                    ),
                    Panel(
                        "Error rate (k6)",
                        [(K6_ERR, "error rate")],
                        "percentunit",
                        INTERVAL_NOTE["k6"],
                        w=8,
                        thresholds=[(0.01, "red")],
                        max=1,
                    ),
                    Panel(
                        "Success p95 (k6)",
                        [(_k6_quantile(0.95, "", "true"), "p95")],
                        "ms",
                        INTERVAL_NOTE["k6"] + BUCKET_NOTE,
                        w=8,
                    ),
                ],
            ),
            (
                "What the system did",
                [
                    Panel(
                        "Server error rate by service (top 5)",
                        [
                            (
                                f"topk(5, {SPAN_ERR.replace(SVC, 'service_name=~".*"')})",
                                "{{service_name}}",
                            ),
                        ],
                        "percentunit",
                        INTERVAL_NOTE["span"]
                        + f" Services with at least {MIN_SPAN_RATE} span/s only.",
                        w=8,
                        max=1,
                    ),
                    Panel(
                        "Memory, % of limit (top 5)",
                        [
                            (
                                "topk(5, max by (container_name) (container_memory_percent_ratio{"
                                + APP
                                + "}))",
                                "{{container_name}}",
                            ),
                        ],
                        "percent",
                        INTERVAL_NOTE["docker"],
                        w=8,
                        thresholds=[(80, "orange"), (95, "red")],
                        max=100,
                    ),
                    Panel(
                        "Container restarts (per minute)",
                        [
                            (
                                "sum by (container_name) (increase(container_restarts_total[1m])) > 0",
                                "{{container_name}}",
                            ),
                        ],
                        "short",
                        INTERVAL_NOTE["docker"],
                        w=8,
                        stack=True,
                    ),
                    Panel(
                        "CPU (cores, top 8)",
                        [
                            (
                                "topk(8, sum by (container_name) (rate(container_cpu_usage_nanoseconds_total["
                                + W
                                + "])) / 1e9)",
                                "{{container_name}}",
                            ),
                        ],
                        "short",
                        INTERVAL_NOTE["docker"],
                        w=12,
                    ),
                    Panel(
                        "Server p95 by service (top 5)",
                        [
                            (
                                f"topk(5, {_span_quantile(0.95).replace(SVC, 'service_name=~".*"')})",
                                "{{service_name}}",
                            ),
                        ],
                        "ms",
                        INTERVAL_NOTE["span"] + BUCKET_NOTE,
                        w=12,
                    ),
                ],
            ),
        ],
        [RUN_VAR],
    )


ALL = {
    "lab-overview.json": overview,
    "lab-k6.json": load_test,
    "lab-red.json": red,
    "lab-use.json": use,
}


def render() -> dict[str, str]:
    return {name: json.dumps(fn(), indent=2, sort_keys=True) + "\n" for name, fn in ALL.items()}


def write(out_dir: Path = OUT_DIR) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = []
    for name, text in render().items():
        (out_dir / name).write_text(text)
        paths.append(out_dir / name)
    return paths


def stale(out_dir: Path = OUT_DIR) -> list[str]:
    """Dashboards whose committed JSON doesn't match this module."""
    return [
        name
        for name, text in render().items()
        if not (out_dir / name).exists() or (out_dir / name).read_text() != text
    ]
