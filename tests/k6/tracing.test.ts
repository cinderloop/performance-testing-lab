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

  it("refuses all-zero or malformed ids", () => {
    assert.throws(() => newTraceContext((n) => "00".repeat(n)), /all-zero/);
    assert.throws(() => newTraceContext((n) => "ZZ".repeat(n)), /invalid id/);
    assert.throws(() => newTraceContext(() => "abcd"), /invalid id/);
  });
});
