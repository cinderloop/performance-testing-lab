# Out of scope

Five things a performance-testing setup often includes are deliberately left out of this lab: distributed load generation, Kubernetes, autoscaling, cloud services and browser-level load testing. Each needs more than one machine, or a different kind of machine, to show anything true. A version squeezed onto a laptop would look like a demonstration and teach the wrong lesson. They are covered conceptually in Part 3 of the article series, not here.

## Distributed load generation

Running k6 from several machines is how real tests reach loads one generator can't produce, and how they come from more than one network location.
- **On one laptop, more generators don't add capacity.** They share the same CPUs as each other and as the system under test. [Experiment 06](experiments/06-load-generator-saturation.md) showed what happens when the load generator runs short of CPU: wrong latencies first, then a damaged system. Several generators on one machine make that more likely, not less.
- **There is no network between them.** Everything here talks over one Docker bridge, so the latency, loss and bandwidth limits that distributed tests exist to include are absent.
- What this lab does instead: one k6 container, its own CPU and memory recorded in every manifest, and the load kept well within what it can drive.

## Kubernetes

The demo is also published for Kubernetes (as a Helm chart, outside this repo), and Kubernetes is where many such systems run.
- **A local cluster (kind, minikube, k3d) is one more layer on the same VM.** Its scheduler, networking and control plane compete with the app for the same cores, and none of the behaviour that matters in production (scheduling across nodes, node pressure, eviction, network policies between hosts) can happen on one node.
- **It would add noise without adding truth.** [Experiment 07](experiments/07-run-to-run-variance.md) found that the lab's own monitoring was the largest source of run-to-run variation; a control plane would be another.
- What this lab does instead: Docker Compose with pinned images, explicit limits and a reset protocol, so every run starts from a known state.

## Autoscaling

Scaling out under load (Kubernetes' HPA, cloud auto-scaling groups) is a common thing to load-test.
- **On one laptop there is nowhere to scale to.** A new replica takes CPU and memory from the replicas already running, so "scaling out" can make things worse while looking like it helps.
- **The interesting parts are about time and money:** how long new capacity takes to arrive and absorb load, and what it costs. A single machine shows neither.
- What this lab does instead: it changes resources by hand (CPU limits and pauses, recorded as interventions, [ADR 0012](decisions/0012-overlays-and-interventions.md)) and measures the effect, which is the question autoscaling tries to answer automatically.

## Cloud services

Hosted load-testing services, managed databases and cloud monitoring are excluded by the plan, and would also break ground rule 3 (load only to the local demo).
- **The results would depend on someone else's machines,** shared with other customers, and couldn't be reproduced by a reader.
- **It costs money,** which a free, local lab shouldn't need.
- What this lab does instead: everything runs locally with free, pinned tools. The one exception, the [manual smoke workflow](decisions/0017-load-free-ci-and-smoke.md), runs on GitHub's free runners against the runner's own copy of the demo, and only checks that the stack and scripts work.

## Browser-level load testing

Driving real browsers (k6's browser module, Playwright) measures what users see: rendering, JavaScript, images, Core Web Vitals.
- **Each browser needs a large share of a CPU core and hundreds of megabytes.** A few dozen would saturate this laptop, and their own slowness would be indistinguishable from the shop's.
- **It answers a different question.** Front-end performance under load is mostly about the browser and the network; this lab is about the back end.
- What this lab does instead: k6 sends the same HTTP requests a browser sends for each page, documents and API calls included, recorded from a real browser session ([ADR 0002](decisions/0002-realistic-traffic.md)). Static assets are left out, and images are opt-in.
