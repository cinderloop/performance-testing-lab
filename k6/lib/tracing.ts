/**
 * W3C trace context for k6 requests (ADR 0011).
 *
 * Every request carries a `traceparent` header with a fresh trace ID, and the same ID is written to
 * the sample's metadata, so k6's raw output (`metadata.trace_id`) points at the request's trace in
 * Jaeger. This is the approach of Grafana's `http-instrumentation-tempo` jslib (v1.0.1), written out
 * here so it's typed, unit-tested and doesn't monkey-patch `k6/http`.
 *
 * The demo's SDKs sample parent-based, always on, so a sampled parent changes nothing on the server:
 * every request was already traced, with Envoy starting the trace. Now k6 chooses the trace ID.
 */

/** `traceparent` version 00, sampled. */
export const TRACE_FLAGS_SAMPLED = "01";

export interface TraceContext {
  traceId: string;
  header: string;
}

const HEX = /^[0-9a-f]+$/;

/**
 * Build a trace context from a source of random hex (`randomHex(bytes)` → 2×bytes hex chars).
 * The W3C spec forbids all-zero trace and span IDs; the chance is 2^-128, but it's checked anyway.
 */
export function newTraceContext(randomHex: (bytes: number) => string): TraceContext {
  const traceId = randomHex(16);
  const spanId = randomHex(8);
  for (const [id, len] of [
    [traceId, 32],
    [spanId, 16],
  ] as const) {
    if (id.length !== len || !HEX.test(id)) {
      throw new Error(`randomHex returned an invalid id: ${JSON.stringify(id)}`);
    }
    if (/^0+$/.test(id)) {
      throw new Error("all-zero trace or span id");
    }
  }
  return { traceId, header: `00-${traceId}-${spanId}-${TRACE_FLAGS_SAMPLED}` };
}
