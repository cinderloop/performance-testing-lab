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
 *
 * Parent-based also means the services obey an unsampled parent: with flags `00` no service
 * records a span (checked against Jaeger). `TRACE_SAMPLE_RATIO` uses this to turn tracing down
 * or off without touching the shop (experiment 10). The default, 1, samples every request.
 */

/** `traceparent` version 00, sampled. */
export const TRACE_FLAGS_SAMPLED = "01";
/** `traceparent` version 00, not sampled. */
export const TRACE_FLAGS_NOT_SAMPLED = "00";

export interface TraceContext {
  traceId: string;
  sampled: boolean;
  header: string;
}

const HEX = /^[0-9a-f]+$/;

/**
 * Build a trace context from a source of random hex (`randomHex(bytes)` → 2×bytes hex chars).
 * The W3C spec forbids all-zero trace and span IDs; the chance is 2^-128, but it's checked anyway.
 *
 * `sampleRatio` (0–1) decides from the trace ID, like OpenTelemetry's ratio sampler: the request is
 * sampled if the ID's first 32 bits, as a fraction of 2^32, are below the ratio.
 */
export function newTraceContext(
  randomHex: (bytes: number) => string,
  sampleRatio = 1,
): TraceContext {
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
  const sampled = parseInt(traceId.slice(0, 8), 16) / 2 ** 32 < sampleRatio;
  const flags = sampled ? TRACE_FLAGS_SAMPLED : TRACE_FLAGS_NOT_SAMPLED;
  return { traceId, sampled, header: `00-${traceId}-${spanId}-${flags}` };
}
