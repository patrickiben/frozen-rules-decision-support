# PLOS ONE upload bundle

Rebuilt 2026-11-10 in `submission_bundle/` after the final text was adopted (G12 read-log rows 75 to 152, including the DOI pass, the ten fixes from the author's protocol review, and the six wording fixes and S1 File repair from Codex's final-bundle QC). The state before the protocol fixes is in `_pre_adoption_backup_2026-11-10/before_protocol_fixes/`. These 12 files are the complete upload set. The bundle of 2026-11-08 and the canonical files before this adoption are in `_pre_adoption_backup_2026-11-10/`. On 2026-11-11, after the seven G18 fixes (read-log row 156), `Manuscript.pdf`, `Cover_Letter.pdf` (its date only), and `S1_File.zip` were rebuilt; the state before them is in `harness_2026-11-09/backup_before_E01-E32/before_row156_g18_fixes/`.

| File | Bytes | SHA-256 |
| --- | ---: | --- |
| `Manuscript.pdf` (22 pp) | 360831 | 5c984ac151e9751486bc5fcce03a5b8333524a2dcffd10b02b9a4fe1fc613130 |
| `Fig1.tif` | 83536 | 3bed822f85ece50d4f43564bc875cbe0214df872f8a1d2465e8308d0f6504972 |
| `Fig2.tif` | 94760 | 05fa793fd3b1eef5eb73aa91e9b274265cbde3608342403943dc302f863f80ef |
| `S1_Appendix.pdf` (4 pp) | 196547 | 20fdaa408df958e3c899bf48f06a46f99982fc84e8e0d0195479ce1a3b5df4ac |
| `S2_Appendix.pdf` (4 pp) | 202695 | 85ce27c0db85e9ed0a26d369a59026d8f4beb61ada12d5df71d7cd97a12a796d |
| `S3_Appendix.pdf` (6 pp) | 239034 | 33f910552717fc374aa038e5f7a1ddaccfe31b7903d1f39c1f8fc1d6c9ae8464 |
| `S4_Appendix.pdf` (2 pp) | 144214 | c674c3047d8f7a17a8df8ec50eeea5b6c4634603da4a4338f117a33d678974f8 |
| `S5_Appendix.pdf` (2 pp) | 180007 | 985408604fce342832b8595e7749a2bbdef65bf1063fd9b93ea3e030711e3f22 |
| `S6_Appendix.pdf` (2 pp) | 137565 | 833d013a7f9e280b43686da820424b1a73f5dae1367c710b62ff43d2aa6acc31 |
| `S7_Appendix.pdf` (10 pp) | 290574 | 5ac324e37b70eff35d63b3813a15c3e4672391a4822f896ba131360d225ba93a |
| `S1_File.zip` (704 files) | 4596469 | 45d9b9582c6bd72f4d4c1d1162a00d7cafa2239fe05374fc1b19452a16148614 |
| `Cover_Letter.pdf` (1 p) | 85874 | 4b1b1311ff274c5d1c3ae8794961412ed5bfc80172d0ed7ed2655e5bc2d2cb19 |

**How each file was made**
- The canonical sources (`anchored_nested_learning_plos.tex`, `cover_letter.tex`, `s1_appendix.tex` to `s7_appendix.tex`, and `S1_FILE_README.md`) are copies of the `PROPOSED_*_after_deposit` files (and `PROPOSED_S1_FILE_README.md`). Each PDF was built with `latexmk`: no box warnings, no undefined references, all fonts embedded. The rendered text of every PDF is identical, line for line, to the PROPOSED build. Do not run `make_si_from_parent.py` or `PROPOSED_make_si_from_parent.py`: they would overwrite `s*_appendix.tex` with older text.
- `Fig1.tif` is `figures_plos/learning_path_plos.pdf` (the PLOS-only figure with "as designed" and "as released") rendered at 300 dpi (`pdftoppm -r 300`), saved as RGB TIFF with LZW compression. `Fig2.tif` is unchanged: a fresh 300 dpi render of `../figures/gate_power.pdf` matches it pixel for pixel.
- `S1_File.zip` is built by `build_s1_file.py` from commit `d9362b7` plus the Experiment I, J, and K files, the escape-room files, the sweep files, `make_plos_numbers.py` with its output, and (new on 2026-11-10) the PLOS-only table and figure producers with their outputs: `make_plos_tables.py`, the four `*_plos.tex` tables, `make_plos_figure1.py`, `PROPOSED_make_s3_figure_plos.py`, `figures_plos/`, and `make_plos_redraw_table.py` with `table_redraw_plos.tex` (S7 Appendix Table 2); and (from Codex's QC) the replay adapter `prepare_replay.py` and Experiment J's `PROTOCOL.md` at the top-level path its producer reads.

**Checks of S1 File**
- File by file against the archive of 2026-11-08: 15 files added (the PLOS-only producers and outputs, the replay adapter, and the J protocol copy), `README.md`, `MANIFEST.json`, and `verify_minimal_data.py` changed (the checker now fails if any of its 62 required values is missing), nothing removed, and no study code or data changed. Against Codex's repaired archive, only `README.md` (which keeps "Deposited separately at Zenodo") and `MANIFEST.json` differ.
- From a fresh extraction: `verify_minimal_data.py` (62 of 62), `make_plos_tables.py --check`, `make_plos_numbers.py --check`, and `make_plos_redraw_table.py --check` pass; `prepare_replay.py`'s preparation step verifies 699 members, the source freeze, and the J protocol; and `README.md` cites both Zenodo DOIs. The 240-decision smoke replays need the pinned environment with PyTorch; Codex ran all three (I, J, K) and all eight history-level metrics matched exactly.
- Rerun on 2026-11-10 by Codex's QC from a fresh extraction of its repaired archive, in a fresh pinned Python environment, each with exit 0: `run_tests.py` (86 registry checks), the 16 escape-room tests, `verify_minimal_data.py` (62 values), and `make_trace.py --check` (`qc_2026-11-10/reports/archive/candidate_validation/EXECUTION.json`). The adopted archive differs from that one only in `README.md` and `MANIFEST.json`. Codex's follow-up review reran the 62-value check and nine lightweight commands on the adopted S1 File (`qc_followup_2026-11-10/REVIEW.md`).
- Rebuilt on 2026-11-11 after the Table 1 wording change: file by file against the archive of 2026-11-10, only `MANIFEST.json`, `make_plos_tables.py`, and `table_trace_plos.tex` changed. From a fresh extraction, 703 of 703 member hashes match, `verify_minimal_data.py` reproduces 62 of 62 values, `make_plos_tables.py --check`, `make_plos_numbers.py --check`, and `make_plos_redraw_table.py --check` pass, and `prepare_replay.py --study J --mode prepare-confirmation` passes.

**Zenodo records cited by the text** (published 2026-11-10, open access; read-log row 136): record A, data, 10.5281/zenodo.24117501; record B, checkpoint, 10.5281/zenodo.24117596.
