# Notes: 20261201T153458Z-spike-4907

**Valid. This is the spike baseline.**

- **Recovered in 10 s.** The surge (3708 sessions/min, 1.25 × B) ended at 370 s. The window at 370 s still had 14% errors, and from 380 s onwards every window had 0% errors and p95 within baseline.
- The spike phase (1 min) had a 2.51% error rate, and the drop phase 13.96%. **Every failure was an HTTP 500** from catalogue-backed endpoints. `astronomy-db` restarted 6 times (its 80 MiB limit, as in the breakpoint and stress runs).
- frontend-proxy and frontend did **not** restart: one minute at 1.25 × B wasn't enough to exhaust their memory limits, unlike the three minutes in the stress run.
- No sessions were dropped. k6 peaked at 0.97 cores and 1.1 GB.
- The worst 10 s window (370 s) had a success p95 of 980 ms.
