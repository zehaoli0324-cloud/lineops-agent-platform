# Third-Party Materials and Rights

## Biological Images and Derived Data

See [DATA.md](DATA.md) for the full attribution, source DOI, CC BY 4.0 license link and modifications. That attribution also applies to source-image derivatives embedded in historical tool responses and candidate artifacts. Redistribution does not imply endorsement by the original dataset authors.

## Bundled Python Wheels

The frozen deployment includes these third-party binaries:

| Distribution | Version | Main declared license |
| --- | --- | --- |
| NumPy | 2.2.6 | BSD-3-Clause; bundled components carry additional notices |
| SciPy | 1.15.3 | BSD-3-Clause; bundled components carry additional notices |
| Pillow | 11.3.0 | MIT-CMU / historical PIL terms, with bundled component notices |
| SimPy | 4.1.1 | MIT |

Full notices are embedded in the respective `.whl` ZIP archives, typically under `*.dist-info/LICENSE*` or `*.dist-info/licenses/`. Preserve those notices when redistributing the wheels. The pinned requirements files contain their content hashes. The optional native build obtains the same distribution versions for the selected architecture rather than using the frozen ARM64 binaries.

Python and its slim container base are supplied by the Python/Docker image maintainers and downloaded during Docker builds. Their licenses and bundled component notices remain applicable. No base image tarball is distributed in this repository.

## Project Code and Historical Model Output

This publication does not select or grant a blanket open-source license for the original project code or model transcripts. A public repository alone does not grant unrestricted reuse rights. Contact the repository owner for a code license or broader redistribution permission. Third-party data and dependency licenses remain independent of that decision.

Historical responses are research reproduction artifacts. Their inclusion does not grant rights to a model, its weights, a provider's service, or an API account. No model weights or service credentials are included.

## Earlier Repository Contents

The previous LineOps project and its submodule references remain in older Git commits. They are not dependencies of this replacement task package. Refer to those commits for their own provenance and usage conditions.
