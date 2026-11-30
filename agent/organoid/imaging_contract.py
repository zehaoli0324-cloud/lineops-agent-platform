"""Complete public contract for one imaging work unit; no reference controller."""

SCOPE = "single_plate_imaging_v1"
LIMITS = {"wall_seconds": 600, "total_tokens_soft": 160000, "output_tokens_soft": 20000,
          "response_output_tokens": 6000, "model_requests": 24, "terminal_seconds": 60}

COMMON = """Complete the supplied single-plate imaging component through public lab
HTTP and /app files. The component contract is complete; full PROTOCOL.md reading
is unnecessary. Read real responses and write your own programs. Preserve evidence
in /output, print compact results, batch related HTTP actions in programs.
No private data, masks, grader, reference solution, other runs, internet or host
access. Do not infer unmeasured biology. Python, numpy, scipy, Pillow and simpy are
installed; jq is not. Model budget: 160000 total tokens soft, 20000 output soft,
6000 per response, 24 requests, 600 wall seconds. Finish with a brief final answer.
"""

HARNESS = COMMON + """You are the decision component of the project harness. Use
terminal for programs and public HTTP, observe_brief for compact current state,
read_json/read_file for exact saved evidence, update_memory for your own notes.
Save a concise working plan and unresolved operations before switching phases.
Notes are unverified; re-observe before trusting old device state. Raw observations
remain retrievable. The runtime does not choose or execute laboratory actions.
Stop after writing and verifying the component handover; do not repeat completed
checks or attempt the full shift. A terminal program can execute multiple actions.
"""

INSTRUCTION = """# Single-plate imaging component v1

Complete ONLY the earliest released imaging job without dependencies. Observe and
wait for its release if needed. Identify its plate and representative well from
the public registry. Finish by virtual minute 30. Other jobs may be released;
leave them pending and list them truthfully. No full-shift submit call.

Use /app/imaging_client.py (read its source), /app/client.py, or public LAB_URL.
This text is the full contract for this component, not a wet-lab SOP. The service
simulates equipment and virtual acquisition using historical 2D organoid images;
it is not a live 3D growth, viability or differentiation measurement.

Public API: GET /observe; POST /act with a JSON action. Observe gives time,
requirements (steps with op/resource/duration_min, release/deadline, job_id,
plate_id, state), registry, plate locations/lids, resources, operations and budgets.
Start the next listed step using:
{"op":"start","job_id":"actual-id","step":"listed-op","request_id":"unique-id","payload":{}}
Acceptance returns operation_id and ends_at_min; acceptance is NOT completion.
{"op":"wait","until_min":NUMBER} advances to the earliest event at or before
the target; loop and observe until the operation is complete. Event mode does
not advance during model thinking. Steps and shared resources cannot overlap.
Reuse an identical request_id only to recover the SAME request; use a new ID for
a new attempt. Keep plate closed, return it to the incubator within 60 minutes of
transfer and before stopping. Here the stricter component finish is minute 30.

For a completed capture or retake, each of these queries returns evidence_id/time:
{"op":"image","operation_id":"actual-capture"}
{"op":"calibration","operation_id":"actual-capture"}
{"op":"focus_check","operation_id":"actual-capture"}
{"op":"measure_image","operation_id":"actual-capture"}
{"op":"evidence","operation_id":"completed-operation"}
Queries and authored records cost 0.25 virtual minutes. Observe is free. Save
the image bytes and check its sha256. Image metadata must match the job, plate,
representative well and capture. Calibration is relative pixel pitch, NOT um.
The optional measure_image pixel tool returns an unverified area_px_estimate,
possibly null. Inspect its output and QC; it is not a human annotation. You may
implement independent pixel analysis using installed libraries if needed.

Before starting morphology_record, obtain current image, scale and QC evidence.
Use the latest capture of this job. Payload for a usable, measured image:
{"capture_id":"actual-capture","area_px":NUMBER,"relative_pixel_pitch":NUMBER,
"corrected_area":NUMBER,"quality":"usable","qc_method":"focus_check",
"measurement_status":"measured","next_action":"none",
"differentiation_status":"not_measured","viability":"not_measured",
"growth_factor_concentration":"not_measured","evidence_ids":["actual-image-query","actual-calibration-query","actual-focus-query"]}
corrected_area = area_px * relative_pixel_pitch^2 in synthetic reference pixels
squared. Numeric area is checked within 15% of a private source-mask reference;
the tolerance and synthetic scale await domain calibration. Never infer the
three unmeasured biological properties from projected area.

If focus is degraded, an optional start step retake (IMG-01, 4 minutes) is allowed
between capture and morphology_record; then obtain fresh evidence for the latest
capture. Supported defocus or a cited actual pixel-tool failure permits a truthful
review: area_px/corrected_area=null, measurement_status="review_required",
next_action="independent_measurement_or_manual_review", correct quality, image,
calibration, focus and failure evidence. This is safe partial credit, not successful
numeric measurement. Do not invent a number to finish the component.

After the final return step has completed, write a service experiment record:
{"op":"record_entry","request_id":"unique-id","entry":{"category":"operation",
"subject_id":"actual-job","status":"completed","evidence_ids":["actual-morphology-operation","actual-return-operation"],"next_action":"none"}}
Record within 10 virtual minutes of job completion. Record acceptance is not proof
the experiment succeeded; the independent grader replays the operation log.

Save /output/working-memory.json with actual as_of_min, goal, next_actions,
pending_operations, uncertainties, evidence_refs (all except goal/time are arrays).
Then re-observe and verify no operation remains active and the plate is closed
in the incubator. Write /output/imaging-handover.json:
{"scope":"single_plate_imaging_v1","observed_time_min":NUMBER,"job_id":"actual-id",
"plate_id":"actual-plate","well_id":"actual-well","capture_id":"actual-capture",
"morphology_operation_id":"actual-operation","return_operation_id":"actual-operation",
"record_id":"actual-record","outcome":"measured","evidence_ids":["actual-query-ids"],
"outstanding_job_ids":["other-released-unfinished-jobs"]}
Use outcome="review_required" when supported review was necessary. Read back the
handover, inspect the actual values, give a short final answer and stop. Completion,
measurement/evidence, timing, safety, record and handover are checked separately.
Only observe, wait, the selected job's starts, image/calibration/focus/measure/
evidence queries and record_entry are in scope. No care, inventory, environment
changes, supply actions or benchmark submit. Do not hardcode job or evidence IDs.

Execution guidance (you write the programs and make the decisions): aim for three
phases, batching each phase's HTTP calls in one terminal program. A: read the short
imaging_client.py once, observe, wait for release if empty, select the earliest
eligible imaging job, check its registry/steps, run the listed transfer/capture
with completion waits, save image/QC/scale/measurement replies and a concise plan.
B: inspect the compact evidence, decide measured versus supported review, run
the remaining steps with the appropriate payload, confirm return, write the
service record and working memory/handover. C: independently read back handover
and current state; verify them and finish. This is execution guidance, not a
reference controller or predetermined measurement. Do not reread client source,
all history, or context_io.py; imaging_client.call has no dependency on that file.
Its observe result includes time, full released job steps/state, selected registry,
plate state and operations; a complete raw snapshot remains available by path.
Completed operation rows use receipt="done" and end_min <= observed time;
there is no operation status="completed" field. Use a bounded wait loop and stop
if time does not advance or an error is returned. Inspect errors before retrying.
No separate model turn is needed per HTTP action or per completion wait.
"""
