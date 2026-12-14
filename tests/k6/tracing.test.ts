import assert from "node:assert/strict";
import { randomBytes } from "node:crypto";
import { describe, it } from "node:test";

import { newTraceContext } from "../../k6/lib/tracing.ts";

const hex = (bytes: number): string => randomBytes(bytes).toString("hex");

describe("newTraceContext", () => {
  it("builds a W3C traceparent whose trace id is the one returned", () => {
    const t = newTraceContext(hex);
    assert.match(t.header, /^00-[0-9a-f]{32}-[0-9a-f]{16}-01$/);
    assert.equal(t.header.split("-")[1], t.traceId);
  });

  it("gives every request its own trace", () => {
    const ids = new Set(Array.from({ length: 1000 }, () => newTraceContext(hex).traceId));
    assert.equal(ids.size, 1000);
  });

  it("samples every request by default and none at ratio 0", () => {
    for (let i = 0; i < 200; i++) {
      assert.match(newTraceContext(hex).header, /-01$/);
      const off = newTraceContext(hex, 0);
      assert.equal(off.sampled, false);
      assert.match(off.header, /-00$/);
    }
  });

  it("decides from the trace id at ratios in between", () => {
    const fixed = (first: string) => (n: number) =>
      n === 16 ? first + "1".repeat(24) : "ab".repeat(n);
    assert.equal(newTraceContext(fixed("19999999"), 0.1).sampled, true); // just under 0.1
    assert.equal(newTraceContext(fixed("1a000000"), 0.1).sampled, false);
    assert.equal(newTraceContext(fixed("ffffffff"), 1).sampled, true);
    const share = Array.from({ length: 20000 }, () => newTraceContext(hex, 0.1).sampled);
    const p = share.filter(Boolean).length / share.length;
    assert.ok(p > 0.09 && p < 0.11, String(p));
  });

  it("refuses all-zero or malformed ids", () => {
    assert.throws(() => newTraceContext((n) => "00".repeat(n)), /all-zero/);
    assert.throws(() => newTraceContext((n) => "ZZ".repeat(n)), /invalid id/);
    assert.throws(() => newTraceContext(() => "abcd"), /invalid id/);
  });
});
