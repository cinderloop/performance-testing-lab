/**
 * Pass/fail thresholds from the lab's example SLOs (docs/thresholds.md, ADR 0013). Latency
 * thresholds apply to successful requests only; failures are covered by the error-rate threshold.
 *
 * The tighter "slower than usual" limits only warn, and k6 can't warn without failing the run, so
 * `perflab report` checks those (src/analysis/criteria.py).
 */

export const SLO_THRESHOLDS: Readonly<Record<string, string[]>> = {
  // Errors and checks
  http_req_failed: ["rate<0.001"],
  checks: ["rate>0.99"],
  // Latency of successes, per endpoint group (ms)
  "http_req_duration{endpoint_group:page,expected_response:true}": ["p(95)<300"],
  "http_req_duration{endpoint_group:api,expected_response:true}": ["p(95)<200"],
  "http_req_duration{endpoint_group:flags,expected_response:true}": ["p(95)<100"],
  // Checkout does the most work per request (payment, shipping, email, Kafka), so it gets its own.
  "http_req_duration{name:api_checkout,expected_response:true}": ["p(95)<1000"],
};
