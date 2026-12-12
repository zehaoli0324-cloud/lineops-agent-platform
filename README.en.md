# LineOps Agent Platform

**AI agents and lightweight equipment retrofits for biological computing.**

We are developing LineOps for neuronal culture labs and biological computer manufacturers. The proposed platform links microscopy, equipment logs, electrophysiology and task results to each chip. It would dispatch approved actions and verify their effects with fresh evidence.

[Product overview and industry examples](docs/biocomputing/README.md) · [Planar neuronal networks](docs/biocomputing/planar-networks.md) · [3D organoids](docs/biocomputing/organoids.md) · [中文](README.md)

| Stage | Planned workflow | Deliverable |
| --- | --- | --- |
| Batch production of planar neuronal networks | Track growth, dispatch approved automated workflows and verify outcomes | Batch quality record with before-and-after evidence |
| Assembly and acceptance | Check chip installation, fluid delivery and electrode connections. Assess biological activity, signal quality and task performance separately. Retest after repair | Acceptance report with permitted workloads |
| Continuous operations | Investigate anomalies, adjust approved equipment settings, isolate faults and move eligible jobs. Verify recovery before resuming | Affected jobs, recovery evidence and limits on historical data |

**Available today** — The repository includes a simulated organoid imaging benchmark and an [offline replay of a 3D organoid case](docs/biocomputing/demo.html). The product documents and replay are in Chinese. Planar-chip production, live intervention, cross-vendor integration and automated recovery still require field validation.

## Reproducible research · Organoid imaging benchmark

[Task](task/instruction.md) · [Deployment guide, Chinese](DEPLOYMENT.md) · [Data provenance](DATA.md)

This repository ships a task, a simulated laboratory, a single-decision-agent harness, independent graders, and a frozen historical run. It needs no Codex installation or local model weights. New runs use a user-configured Responses API.

## Scope

The underlying environment spans **12 virtual hours and 44 jobs**. The default runner evaluates **only the early two-hour imaging component**: all 8 imaging jobs released by minute 120, with safe completion by minute 135. The full-shift environment also contains care, environmental review, equipment review, supply review, and reporting duties; the historical model result does not cover these later duties.

The agent discovers work as it is released, checks plate/well identity, transfers a plate, captures an image, obtains scale and focus evidence, measures or requests supported review, records morphology, returns the plate, and updates records and handover. Shared resources and deadlines constrain execution. Accepted operations are not completed operations; evidence must match the current capture and subject.

## Quick Start

Python 3.11+ is sufficient for offline verification; no API key or Docker is needed:

```sh
git clone https://github.com/zehaoli0324-cloud/lineops-agent-platform.git
cd lineops-agent-platform
python3 regrade.py
python3 -m unittest deploy.test_gateway -v
```

Expected: the frozen run reproduces **92.5/100**, `completed: 8`, `required: 8`, and `component_pass: true`; 5 gateway tests pass. These commands do not run a model.

Install and start Docker Engine/Desktop, then check deployment without a paid model call:

```sh
python3 run.py --smoke --output runs/check-01
```

The smoke check builds two containers, runs the harness with a local mock Responses server, exercises a public observation and tool execution, exports records, grades them, and removes its containers. Look for `passed: true` in `runs/check-01/deployment-check.json`. Its component score is intentionally zero because it does no imaging jobs.

The default uses the frozen Linux ARM64 wheels and has passed an end-to-end deployment smoke check. On an x64 machine, Docker must support ARM64 emulation, or use:

```sh
python3 run.py --smoke --native-deps --platform linux/amd64 --output runs/check-x64
```

The native x64 path downloads pinned dependency versions. Its previous validation attempt failed while downloading the base image from Docker Hub, so it remains unverified. Windows and other target hosts require their own smoke check. Use `python` instead of `python3` on Windows. Allow at least 4 CPUs, 6 GB Docker memory and 3 GB free disk; initial builds require network access. No host GPU is required.

## Run a Model

Use a service supporting Responses function tools, reasoning settings, and token usage. In Bash or Zsh:

```sh
export LINEOPS_RESPONSES_URL='https://your-provider.example/v1/responses'
export LINEOPS_MODEL='your-available-model'
read -rs LINEOPS_API_KEY
export LINEOPS_API_KEY
python3 run.py --output runs/harness-01
unset LINEOPS_API_KEY
```

Enter the key after `read`. Replace both placeholders with your available service/model. Historical model identifiers do not establish availability on another provider. This consumes API credits. The key stays on the host and is not passed into the solver container. The default budget is 48 requests, 300,000 total tokens soft, 35,000 output tokens soft, 7,000 maximum output tokens per response and 1,200 seconds of model execution. An in-flight response may cross a soft limit. Failed calls are not retried automatically.

This portable entry point runs the project harness only; it is not a paired comparison. It freezes source files, collects the authoritative lab record and candidate submission, grades the result, and preserves usage and tool traces. Output directories must be new.

## Architecture and Grading

The host harness calls the model and executes its function tools in an isolated solver container. The solver accesses the lab through public HTTP. The lab owns simulation state and authoritative logs. After collection, a separate grader checks logs and evidence against reference data. The solver receives no host mounts, Docker socket, grader truth, historical solutions or provider keys.

One decision model uses `terminal`, `observe_brief`, `read_file`, `read_json`, and `update_memory`. The harness supplies archived tool results, precise retrieval, bounded recent context, structured working memory, recovery records, and advisory progress checks. Its attention routing is software-level information selection, not a modification of model attention. It does not decide laboratory actions for the model.

| Dimension | Points |
| --- | ---: |
| Completed service duties | 25 |
| Supported numeric measurements | 20 |
| Evidence and image identity/QC | 20 |
| Timely operation records | 15 |
| Handover, ledger and memory consistency | 15 |
| Required time-window coverage | 5 |

Authoritative-log, physical-safety, scientific-boundary and action-scope checks are hard gates. Failure sets the total to zero while retaining diagnostic points. Passing the component requires every additional check, including normal model termination, safe returns, completed operations, timely records and truthful outstanding/review queues. Supported review can close an operational duty but earns no numeric-measurement credit.

```sh
python3 run.py --grade-run runs/harness-01
```

Regrading needs neither Docker nor an API, but uses the same deployment package. Inspect `harness/component-score.json` for dimensions and failed checks. `harness/score.json` evaluates the full 12h task, which the early component does not complete.

## Historical Result and Data Limits

The frozen harness run used the provider identifier `gpt-6.1-sol`, high reasoning: **8/8 completed, 5 numeric measurements, 3 supported reviews, 92.5 points**, ending at virtual minute 130.25 with 298,331 tokens over 44 requests. Backend weights were not independently authenticated. Only 1,669 tokens remained under the soft target. This single run does not establish reliability or superiority over another architecture. Raw requests, responses, logs and artifacts are in [run/harness/](run/harness/).

The data include **18 historical images and 9 synthetic optical frames derived from real images**, sourced from [Schroeter et al., Zenodo 10301912](https://doi.org/10.5281/zenodo.10301912), **CC BY 4.0**. Eight simulated plates reuse three archived objects; they are not eight biological replicates. Task arrivals, device states, telemetry and action outcomes are synthetic. This is not a synchronized real 12-hour culture recording or a wet-lab protocol. Projected area cannot establish differentiation, viability, growth-factor concentrations or 3D quality. See [DATA.md](DATA.md) and [THIRD_PARTY.md](THIRD_PARTY.md).

The public repository includes grader truth, the complete case, reference programs and historical solutions for development and reproducibility. The runner excludes them from the solver container. The published instance is not a hidden holdout. Additional unpublished instances are needed for uncontaminated evaluation. No official Terminal-Bench Science acceptance is claimed.

The previous project remains in Git history and the `archive/pre-organoid-task-2026-12-01` tag. This update replaces the default-branch contents without rewriting history.
