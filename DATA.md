# Data Provenance and Attribution

## Source and Permission

Schroeter, Julian; Deininger, Luca; Richter, Petra; Syrbe, Steffen; Lupse, Blaz; Mikut, Ralf; Jung-Klawitter, Sabine. **A large and diverse brain organoid dataset of 1,400 cross-laboratory images of 64 trackable brain organoids from four different clones** (2023). Zenodo. DOI: [10.5281/zenodo.10301912](https://doi.org/10.5281/zenodo.10301912).

The source record identifies the dataset license as [Creative Commons Attribution 4.0 International](https://creativecommons.org/licenses/by/4.0/). Redistributed source images and image derivatives in this repository remain subject to that license. Retain this attribution and disclose further modifications. No endorsement by the original authors is implied.

The source archive is `data.zip`, 973,563,674 bytes; its publisher lists MD5 `53e6b41af957ac33c03b927e0fbe69aa`. The project acquired selected members rather than the entire archive; do not describe that whole-file MD5 as locally verified.

## What Is Included

- `task/environment/service/data/assets/history/`: 18 historical images of three objects (`org04_wt2D`, `org24_TH2-7`, `org62_B2A-2`), source days 2, 8 and 16, from LabA and LabB. These retain their archive filenames.
- `task/environment/service/data/assets/shift_frames/`: 9 synthetic optical frames based on day-16 LabA images of those objects. Frames are PNG conversions with simulation-defined scaling, translation and blur as declared individually in `case.json` under `assets`.
- `task/environment/service/data/case.json`: per-asset source IDs, source hashes, output hashes, license and transformations. It also contains the synthetic scenario and is not visible to the candidate container.
- `task/tests/truth.json`: source-mask-derived reference measurements and simulation expectations, restricted to the grader during execution. These are not independently commissioned expert labels.
- `run/harness/submission/`: historical candidate images and embedded public-response image bytes derived from the same source. Their data attribution follows the original dataset as well.

All distributed file hashes are recorded in the manifests. These validate local content identity, not biological validity. Archive member paths, output hashes and transformations can be inspected directly in the case. For attribution alongside extracted files, preserve this document and the matching case entries.

## Real Images, Synthetic Time and Operations

Only the archived biological images are real observations. The following are constructed for the benchmark: plate identities and assignments, task releases, equipment resources, station occupancy, durations, operation receipts, optical calibration, focus disturbances, telemetry streams, notifications, inventory, faults and action outcomes.

The 8 simulated plates reuse 3 archived biological objects. Synthetic changes in apparent scale or focus are not observed growth. Historical source days are not virtual shift timestamps. Neither the current 2h component nor the underlying 12h environment is a real synchronous time series of images, robot operations and culture responses.

The supplied relative pixel pitch is synthetic, not a qualified micrometre calibration. Corrected area is in synthetic reference pixel units. The 15% area tolerance and operational assumptions still require domain calibration. LabB/3D modalities are not part of a demonstrated multimodal biological-quality pipeline. The archived brain-organoid dataset is not evidence of a specific midbrain protocol or differentiation state.

No claim of measured viability, neural differentiation, growth-factor concentration, infection status, functional maturation or true 3D growth is supported. The virtual action contract is not a wet-lab SOP and does not operate physical equipment.

## Evaluation Separation

This is a public development instance. True reference areas, full future scenario and example solution programs are intentionally available to repository readers, but not to the running solver. The host grades after collecting the protected lab record. Do not mount the repository root into the candidate container or reuse the published instance as an undisclosed hidden test.

For a formal held-out benchmark, create new unpublished instances, preserve the public interface, validate source permission and retain provenance for every added data source. The public result here cannot establish generalization across laboratories or biological specimens.
