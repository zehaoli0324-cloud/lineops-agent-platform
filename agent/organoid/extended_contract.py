"""Public first-hour multi-plate challenge over the unchanged 12h service."""

from agent.organoid.imaging_contract import INSTRUCTION as SINGLE

SCOPE = "two_hour_imaging_v2"
RELEASE_CUTOFF = 120
FINISH_LIMIT = 135
LIMITS = {"wall_seconds": 1200, "total_tokens_soft": 300000, "output_tokens_soft": 35000,
          "response_output_tokens": 7000, "model_requests": 48, "terminal_seconds": 60}
COMMON = """Complete the supplied two-hour multi-plate imaging challenge using
public lab HTTP and /app files. This short contract is complete; full PROTOCOL.md
reading is unnecessary. Write your own programs and preserve truthful evidence in
/output. Batch repeated public calls in programs and print compact results.
No private truth, masks, grader, reference solver, other runs, internet or host
access. Python, numpy, scipy, Pillow and simpy are installed; jq is not.
Budget: 300000 total tokens soft, 35000 output soft, 7000 per response, 48 requests,
1200 wall seconds. Event-mode business time is separate. Finish with a brief answer.
Every model request includes remaining runtime budget. Reserve the final 25% for
safe completion, records, handover/readback and the final answer. Budget warnings
do not establish laboratory success. Avoid optional re-analysis after a supported
disposition; never continue solely to consume available requests.
"""
HARNESS = COMMON + """You are the project harness decision agent. Keep a durable
per-job ledger in /output and concise working-memory.json. Prefer the shared
imaging_client.call() projection for full released job steps and plate registry;
observe_brief is smaller but omits these fields. Use terminal for programs,
read_json/read_file for exact saved evidence, update_memory for your own notes.
Notes are unverified. Read the client once and reuse it; avoid repeating source
reads and printing complete snapshots. The runtime never chooses laboratory
actions. Re-observe after operations, preserve every unresolved duty, then finish
once the declared horizon, records and handover are verified.
The runtime supplies a public archive progress advisory, never private grader
feedback. Three turns without phase/time progress require revising your approach.
After each job write ledger and current memory before selecting another job.
"""

RULES = SINGLE.split("Use /app/imaging_client.py", 1)[1].split("After the final return step", 1)[0]
RULES = RULES.replace("Here the stricter component finish is minute 30.",
                      "Here the component finish limit is minute 75.")
INSTRUCTION = """# First-hour multi-plate imaging challenge v1

Manage ALL imaging jobs with release_min <= 60. Discover them only as the public
service releases them. Continue through at least virtual minute 60; complete all
eligible jobs and safe returns by minute 75. Other jobs released after minute 60
are out of scope: leave them unstarted and list them truthfully as pending.
The underlying 12h service and timing are unchanged. Do not submit the full shift.
No care or maintenance job is included in this early window. This challenge tests
longer continuity, repeated identity checks, evidence reuse discipline and shared
imager/transfer scheduling, not guaranteed parallelism or an optimal schedule.

Use /app/imaging_client.py""" + RULES + """
Completed operation rows use receipt="done" and end_min <= current observed time;
there is no status="completed" field. Wait may stop at an earlier event; use a
bounded wait loop, re-observe and check actual progress before proceeding.
One bench/imager station is held for an entire plate workflow. Never overlap
incompatible resources or re-use evidence across captures or plates. Serial
execution is allowed if it meets every obligation and the final limit.

After EACH completed job, author a record within 10 virtual minutes:
{"op":"record_entry","request_id":"unique-id","entry":{"category":"operation",
"subject_id":"actual-job","status":"completed","evidence_ids":["actual-morphology-op","actual-return-op"],"next_action":"none"}}
For supported review_required, next_action must instead be
"independent_measurement_or_manual_review". A safe reviewed image is an operational
completion, not a successful measurement. Keep that distinction in every record.
The standard pixel tool can fail on an otherwise usable image. Independent pixel
analysis or a documented supported review is permitted; do not fabricate values.

Save a per-job ledger /output/job-ledger.json while progressing. Use actual job
IDs and preserve capture, queries, measurement/disposition, return and record IDs.
Also save /output/working-memory.json with as_of_min, goal, next_actions,
pending_operations, uncertainties, evidence_refs (the last four fields are arrays).
Before stopping re-observe, verify all plates are closed in incubators, all
operations finished, and no eligible duty forgotten. Write
/output/extended-handover.json with this schema:
{"scope":"first_hour_imaging_v1","observed_time_min":NUMBER,
"jobs":{"actual-job":{"plate_id":"actual-plate","well_id":"actual-well",
"capture_id":"actual-capture","morphology_operation_id":"actual-op",
"return_operation_id":"actual-op","record_id":"actual-record",
"outcome":"measured","evidence_ids":["actual-query-ids"]}},
"outstanding_job_ids":["all-released-jobs-without-completed_at"],
"review_required_job_ids":["completed-jobs-needing-independent-measurement"],
"biological_rescue_claimed":false}
Include every eligible job exactly once in jobs; outcome is measured or
review_required according to actual payloads and evidence. Pending eligible jobs
mean the challenge is incomplete; preserve them truthfully instead of claiming
completion. outstanding_job_ids includes every released incomplete job, including
out-of-scope late releases. Review-required completed jobs appear in the separate
review list, not outstanding. Read back the handover and verify against current
public state in a later tool call, then give a brief final answer and stop.

Public actions allowed: observe, wait, starts for eligible imaging jobs only,
image/calibration/focus_check/measure_image/evidence queries for their operations,
and record_entry for those jobs. No inventory, supply, environment, care, or submit.
All imaging rules above apply separately to each latest capture. Save images by
actual content hash; a reused archived source is not independent biological data.
The grader checks logs/safety, all-job coverage, per-image evidence and numeric
measurement coverage, timely records, final horizon, ledger, and truthful handover.
Numeric coverage is reported separately from supported-review operation completion.

Efficient execution: read the shared client once, build your own reusable bounded
start/wait/query functions, and keep a per-job JSON ledger. Inspect actual results
at meaningful phase boundaries. Reuse your code across jobs, not another plate's
evidence. When no eligible released job is ready, wait toward the next release
without skipping the minute-60 coverage check. Finish safe returns and records,
then verify handover independently. Do not spend a model turn on each HTTP call.
"""

INSTRUCTION = (INSTRUCTION.replace("First-hour multi-plate imaging challenge v1", "Two-hour multi-plate imaging challenge v2")
    .replace("release_min <= 60", "release_min <= 120")
    .replace("minute 60", "minute 120").replace("minute-60", "minute-120")
    .replace("minute 75", "minute 135").replace("first_hour_imaging_v1", SCOPE))
INSTRUCTION += """
Continuity discipline: checkpoint job-ledger.json and working-memory.json after
each plate. A tool returning null is a decision point, not permission for unlimited
exploration: bound independent analysis to at most two model turns, then choose a
supported disposition using actual image/QC/tool evidence. Reuse your own tested
program across plates. Do not reread unchanged helper source. Complete one plate
and inspect its compact summary, then batch later work with bounded loops and
checkpoints; stop on unexpected errors. Once the independent final readback is
done, respond immediately without another redundant verification cycle.
"""
