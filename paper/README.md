# JAES Audio for Extended Reality — working manuscript (v1, 30 Nov 2026)

Compile `main.tex` using `pdflatex`, `bibtex`, `pdflatex`, `pdflatex`, or upload this directory to Overleaf and set `main.tex` as the main document. The `aes2e.cls` and `aes2e.bst` files came from the provided JAES v0 archive. A compiled PDF is not included: this workspace lacks local TeX format/packages, so final compilation must be checked in Overleaf or a complete TeX installation.

This manuscript extends Carlet et al., *Augmented Auditory Reality for Noise Reduction in Hearing Aids* (SOBRAC 2026). The old amplifier paper, its images and its bibliography have been removed. The revised research question is whether a separator's apparent gain survives binaural spatial errors, latency, and superposition with the direct acoustic path under head-guided object reinforcement.

**Evidence labels.** Published conference measurements are explicitly identified as such. The EARS/KEMAR numbers are reported only as exploratory observations communicated during research; they are not journal results. Sections marked `To be completed` contain no invented outcomes.

**Before submission (14 Dec 2026):** agree on author list/order and contributions; freeze a speaker-disjoint EARS test set and HRIR file; archive results and hashes; assess AuxIVA, causal TCN and spatial-mask control on the same scenes; measure actual audio-path latency and missed deadlines; complete binaural and direct-path AAR evaluation; regenerate results and figures; obtain any applicable human-subject approvals before listening tests; verify bibliography and current JAES formatting and AI disclosure. The old class is included for project compatibility and should be checked against current JAES author instructions before submission.

The statement `source-estimate delays >=20 ms exceeded the adopted STOI-loss criterion` refers to the *SOBRAC simulated impairment study*, not a universal 20 ms hearing-aid limit. BLE orientation telemetry is a **control path**, not a measured interaural audio link. A 2026 conference extension needs a different title and substantial new analysis; the call's explicit 30% threshold concerns expanded *AVARIG2026* papers, not a general safe harbor for this SOBRAC extension.

Related working repository: https://github.com/BrianLahr/jaes-special-issue-nov26 — see `docs/EVIDENCE.md` and `docs/EXPERIMENTAL_PLAN.md` for pilot provenance and experimental gates. This archive is a stand-alone writing project and does not overwrite that repository.
