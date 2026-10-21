# Editable sources and reproduction boundaries

## Authoritative files

`hardware/rev-e/` contains the portable, validated KiCad release snapshot. Open its `.kicad_pro`; do not run a generator merely to view or edit it. `source/design.json` is the explicit electrical contract. The package checksum file records the original release snapshot; the repository also adds scripts and assembly documentation around that snapshot.

`hardware/rev-e/assembly/Companion_REV_E_CaseFree_DRAFT.FCStd` is the editable native assembly. `assembly/exports/Companion_REV_E_STEP_DRAFT.zip` contains its full neutral STEP. Extract it to the `exports` directory to use downstream CAD software. The separate native model, renders, reference drawings, provenance and validation reports remain directly browsable in the repository.

## Generator scripts

The KiCad and FreeCAD generation scripts are preserved as engineering source, not as an independently qualified one-command build system. They use KiCad 9 Python bindings and Debian/Ubuntu FreeCAD Python bindings, and some scripts are exploratory revision-transition utilities. In particular:

- `scripts/mechanical_manifest.py` derives a transition from the prior REV D manifest.
- `assembly/scripts/preflight_amplifier.py` was an exploratory test against the prior REV D assembly.
- `assembly/scripts/prepare_pi_reference.py` uses the original workspace-relative Pi source path; the equivalent official source is now retained at `assembly/reference/raspberry-pi-5-official-step.zip`.
- The FreeCAD build workflow generates intermediate BREP caches and meshes. Those can be regenerated from the preserved official source and are deliberately not duplicated in Git.
- Re-running KiCad generators can replace the portable footprint table with references to the locally installed KiCad libraries. Use a separate copy and re-run ERC/DRC, physical pin-contract, model-path and geometry checks before accepting generated results.

The final editable CAD is preserved byte-for-byte from the validated snapshot. Generator portability was not silently represented as completed; future automation should parameterize the remaining source paths and preserve original output hashes.

## Included historical work

`archive/` includes the delivered A/B/C/D board packages, early enclosure package and C/D case-free CAD packages. Earlier script and source-contract checkpoints are under `archive/generation-sources/`. All are superseded, explicitly marked prototypes.

## Intentionally not uploaded

Temporary BREP caches, per-component duplicate rendering STL exports, lock files, local UI preferences, editor backups, repeated archive versions, raw tool response JSON, internal coordination notes and private execution logs are omitted. These are not the authoritative design outputs. Source/license metadata, checks and published user/assistant conversation documents are retained. No secret credential material or new character reference image is included.

## Split CAD archives

Three larger ZIPs are stored as numbered `.partNN` files for reliable transfer. No source bytes were omitted. Run `python docs/restore_archives.py` from the repository to restore their original paths. SHA-256 and byte counts are checked before writing; see `SPLIT_ARCHIVES.json`.
