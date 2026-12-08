# Dossier Builder (eBOX) — Engine Map: what it does and where

> **الغرض (بالعربي):** دي خريطة البرنامج — بتعمل إيه وكل حاجة فين. تُقرأ **قبل** أي حكم على قدرات البرنامج، عشان محدش (ولا Claude في جلسة جديدة) يتفاجأ بحاجة موجودة أصلاً. دي خريطة مش مصدر الحقيقة: لو فيه شك، ارجع للكود وتأكّد، وحدِّث الورقة دي لو شكل البرنامج اتغيّر.

**Scope:** this maps `apps/dossier-builder/` (v1, eBOX), the engine under
`engine/dossier_engine/`. It is an index, not a spec. Last mapped: 2026-12-08.

## 0. How to use this file (read first)

- Read this before concluding "the program does / doesn't do X." The engine is ~100 modules;
  judging the whole from one file is how wrong conclusions happen.
- **Trap that already bit us:** `combined/decide/store.py` decides only `new` / `renewal`
  submission types — but that is just the Claude-decide helper for a *new registration*.
  **Variations, lifecycle, follow-on sequences, and the full submission-type catalogue live
  elsewhere** (§8, §13). Do not read one decision helper and conclude the program "can't do variations."
- It is a map, not the source of truth. Verify against the code before acting, and update this
  file when the engine's shape changes.

## 1. What the program is (one paragraph)

A local-first (also cloud) regulatory **dossier platform** for the EDA — and for EU / GCC / ASEAN / US
Module 1. It ingests a company's documents in almost any format, reads and classifies them, computes
what each dossier **requires** (product profile × authority rule-pack), prepares / checks / corrects the
documents, lets **Claude make the human-judgment decisions** inside the program, generates the missing
authored documents, **builds the output in several formats** (CTD One-Submission soft copy, eCTD 3.2.2,
eCTD 4.0, NeeS, ACTD; Egyptian / EU / GCC regional Module 1), **validates** the output the way a portal
would, runs a **regulatory review** the way EDA departments and assessors do, and manages the submission
**lifecycle** (sequences, variations, responses to the authority).

## 2. The pipeline — the "combined" / eBOX stages (in order)

CLI entry: `python3 -m dossier_engine.combined <stage> <work folder>` (`combined/__main__.py`).

| Stage | File | What it does |
|---|---|---|
| 1 Read | `combined/read.py` | What was received, page by page |
| 2 Repeats | `combined/repeats.py` | Pages received twice |
| 3 OCR | `combined/ocr.py` | Kept pages made searchable |
| 4 Split | `combined/split.py` | Cut combined files into documents (proposal + the dossier's decisions) |
| 5 Assemble | `combined/assemble.py` | The CTD folder, every page checked against its source |
| 6 Checks | `combined/checks.py` | Findings: what the documents say vs each other, and what is missing |
| (decide) | `combined/decide/` | **Claude** makes the by-hand decisions (5 tasks) — see §9 |
| 7 Fix | `combined/fix.py` | Corrections the dossier itself can make (from `dossier.json`) |
| build | `combined/build.py` | Missing company-issued documents, written (before the eCTD) |
| 8 eCTD | `combined/ectd.py` | **eCTD v3.2.2** sequence (EG provisional profile v0) + validation |
| 9b eCTD4 | `combined/ectd40.py` | The same sequence as **eCTD 4.0** (EG provisional v4 profile) + validation |
| 9c CTD zip | `combined/ctdzip.py` | **CTD One-Submission package (ctd.zip)** = what EDA receives *today* (NP.CAPP.065 v5) |
| 9 Report | `combined/report.py` | The reports, formal Arabic, Word + PDF |
| 11 eBOX | `combined/ebox.py` | The dossier handed to eBOX's full program, for any country it serves |
| 12 Assess | `combined/assess.py` | The assessor's review + what is missing, by issuing party |
| — Respond | `combined/respond.py` | After submission: the authority's questions answered in the next sequence (0001, 0002 …) |
| — Supplied | `combined/supplied.py` | A late document for an open item, taken through the program's steps |

## 3. Output formats (writers — `engine/dossier_engine/writers/`)

| File | Output |
|---|---|
| `ctd.py` | CTD One-Submission package (soft copy), NP.CAPP.065 v5 — **the current EDA format** |
| `ectd32.py` | eCTD 3.2.2 sequence, EG provisional regional profile |
| `ectd32_eu.py` | EU eCTD 3.2.2 — EU Module 1 v3.1.1 on the EMA DTD |
| `ectd32_gcc.py` | GCC eCTD 3.2.2 — GCC Module 1 v1.5 (SFDA, Nov 2015) |
| `ectd40.py` | eCTD 4.0 submission unit (HL7 RPS PORP_IN000001UV), EG provisional v4 |
| `actd.py` | ASEAN Common Technical Dossier |
| `nees.py` | NeeS (Non-eCTD electronic Submission) |
| `stf.py` | Study Tagging Files (ICH STF v2.6.1) |
| `dtd.py` | Tiny DTD reader (content models → child/parent) |

## 4. Validators (read an exported output back from disk — `engine/dossier_engine/validators/`)

| File | Checks |
|---|---|
| `ectd32.py` | eCTD 3.2.2 vs EG provisional profile (Pass/Fail + Best-Practice rules) |
| `ectd32_eu.py` | EU eCTD 3.2.2 — EU M1 v3.1.1 + EU Validation Criteria v8.2, word for word |
| `ectd32_gcc.py` | GCC eCTD 3.2.2 |
| `ectd40.py` | eCTD 4.0 — ICH eCTD v4.0 IG v1.7 + EG provisional v4 |
| `global_ectd.py` | eCTD 3.2.2 for any country, two layers |
| `package.py` | Any eCTD 3.2.2 package (ZIP), whoever made it |
| `compare_report.py` | Another validator's report beside ours (EXTEDO / LORENZ / portal) |
| `report.py` | Bilingual HTML validation report (kept OUTSIDE the submission) |

## 5. Requirements engine (what a dossier needs)

| File | Role |
|---|---|
| `profile.py` | Product **profile** — the facts that drive requirements. Enum `activity` includes `new / re_registration / renewal / variation / preliminary_reregistration`; 6 `licence` kinds; `column()` → the NP.CAPP.065 matrix column (I / G_IMP / G_LOC) |
| `resolver.py` | profile × pack → the required slots, with reasons |
| `packs.py` | Rule-pack loading + linting |
| `materials.py` | The product's materials classified, and what each class requires |
| `conditions.py` | What each document must be (form + content) before upload |
| `crosschecks.py` | 11 dossier-level cross-checks on structured data |
| `rules_catalogue.py` | Catalogue of every rule checked, with source + version + status |
| `expr.py` | Safe boolean expression language used inside rule-packs |
| `qualification.py` | Install qualification — IQ / OQ / PQ |

## 6. Regulatory knowledge — rule-packs (`apps/dossier-builder/rulepacks/`)

| Pack | What it carries |
|---|---|
| `eda.ctd.nta065.v5` | **EDA CTD content** — NP.CAPP.065 **v5 (in force, from 2025-11-01)**, matrix I / G_IMP / G_LOC |
| `eda.bio.gl004.v5` | EDA biological products (GL.Bioinn.004 v5) |
| `eda.variations.gl026.v6` | **EDA variations** — GL.CAPP.026 **v6**: classes PAC-N/A/B/II, grouping rule, eCTD submission type/mode |
| `eda.doc-validity.v1` | Document validity (expiry) rules |
| `eda.review.v1` | Assessor knowledge pack (the Regulatory Reviewer) |
| `eu.ctd.m1.v1` / `gcc.ctd.m1.v1` / `us.ctd.m1.v1` / `intl.ctd.m1.v1` | Regional Module 1 content |
| `ich.ctd.m4.v1` | ICH M4 (Module 4 titles / structure) |
| `ich.ectd.v322` / `ich.ectd.v40` | ICH eCTD backbone (3.2.2 and 4.0) |
| `countries.yaml`, `vocab`, `schema` | Country list, shared vocab, pack schema |

## 7. Regional eCTD profiles (`docs/ctd/ectd/`)

| Profile | What it is |
|---|---|
| `EG-PROVISIONAL-PROFILE-v0` | **EG eCTD 3.2.2** provisional profile — **in use**. Holds `folders.csv` (M1 tree), `validation-criteria.csv`, util. No `cv/` folder. |
| `EG-PROVISIONAL-PROFILE-v4-v0` | **EG eCTD 4.0** provisional profile — **future baseline**. Holds the full `cv/` catalogue (§8). |
| `EU-M1-3.1.1-PROFILE` / `GCC-M1-1.5-PROFILE` / `US-M1-PROFILE` | Regional M1 profiles |
| `EG-M1-eCTD-Specification-DRAFT-v1.0-reference.md`, `ICH-eCTD-*-reference.md`, `EU-M1-3.1.1-reference-model-for-EG.md` | Source references |

**Everything EG is PROVISIONAL** — EDA has not published the official DTD, OIDs or CV lists, so codes are
`EG-DRAFT` / `ASSUMPTION` and the UI flags them. This is intentional.

## 8. Controlled vocabularies — where they live (important nuance)

The **full EDA submission catalogue is already captured**, with source-page citations, in the **v4 profile**:

| File (`EG-PROVISIONAL-PROFILE-v4-v0/cv/`) | Contents |
|---|---|
| `eg-submission-types.yaml` | **50 submission (regulatory-activity) types** from TG Annex 6 — maa, var-pac-n/a/b/ii, renewal, asmf, cep, none, preass, pacstab/paccadc/paci/pacqr, 5yr, appeal, preappinq, PMF, withdrawal, maa-inn, ipv-*, imv-*, ibv-*, maa-nt/ft/sb/rl1/rl2/bios, np-*, rp-*, rl-pilc, not-* — each with administration, which need a `mode`, and source page |
| `eg-submission-units.yaml` | 7 submission-unit types (TG Annex 6) |
| `eg-application-types.yaml` | Application (legal-basis) types **+** mode, **registration type** (6), **marketing type** (local/tender/export/hospital), territory, contact-party role, org-id |
| `eg-m1-context-of-use.yaml` | 151 EG M1 Context-of-Use codes (one per M1 element) |
| `eg-keyword-definitions.yaml` | EG keyword vocabularies + where each v3.2.2 envelope/leaf attribute goes in v4 |

**Wiring nuance (this is where the real gaps are):**
- The **live v3.2.2 path** (in-use profile v0) has **no `cv/` folder**. For an EG dossier the app does
  not offer a submission-type picker from a CV (`app/api.py` `_authority`: `ectd_values` is `None` for EG;
  only EU/GCC read their lists from the DTD). The submission type is set by the decide flow
  (`store.py` → `maa`/`renewal`/`maa-nt|ft|rl1|rl2|bios`) or passed in for a follow-on sequence
  (`app/exporter.py`, e.g. `var-pac-b`).
- The **validator accepts all variation prefixes** (`validators/ectd32.py:522`: `var-`, `ipv`, `imv`,
  `ibv`, `np-`, `rp-`, `rl-`, `not-`) and enforces the `mode` pairing (`EG-PF-E04` / `EG-BP-E07`).
- The **variations picker** (`variations.py` + `eda.variations.gl026.v6`) produces only `var-pac-*`
  (PAC-N/A/B/II). The ipv/imv/ibv/np/rp/rl/not families are in the catalogue but the picker does not
  classify them yet.

Marketing type `tender`/`export`/`hospital`: EDA's SPEC prints "Tender and Export" and has **not** published the CV;
the program split them per HPG p.52 (documented ASSUMPTION), not a bug.

## 9. Claude inside the program

- **Decide stage** (`combined/decide/`): `run.py` drives it; `tasks.py` = the 5 tasks in order
  (documents; product & EG Module 1; product information; reviewer findings; eCTD). `brain.py` = one
  task's conversation; `case.py` = what Claude may read; `store.py` = decisions written to `dossier.json`
  (checked before each write); `tool.py` = a cloud-session Claude taking the same decisions via the same tools.
- **Assistant** (`assistant/`): "المساعد" — a background agentic loop (`runner.py`) whose tools
  (`tools.py`) are the program's own operations, with approvals, persistence, settings (API key never
  leaves the server), storage.

## 10. Regulatory Reviewer (`engine/dossier_engine/review/`)

Reviews a dossier the way EDA departments and international assessors do: `run.py` (pipeline: resolve →
completeness → technical → data gates → text evidence → aggregate → clock → diff), `ai.py` (JSON-only AI
assessor, suggestions wait for human confirmation), `checks.py` (named data checks), `docreview.py` (one
document per the rules), `evidence.py`, `letters.py` (deficiency letter + assessment report), `pack.py`
(knowledge pack = `eda.review.v1`), `storage.py`.

## 11. Document intake & PDF engine

Reading: `extract.py` (the intake — "upload and the forms fill themselves"), `intake_eda.py` (EDA forms),
`officefiles.py` (every Office format via stdlib + lxml), `msdoc.py` (.doc), `imagefiles.py`,
`archives.py` (zips), `drive.py` (Google Drive source), `arabic.py`, `search.py`, `pages.py` (split/merge),
`sheet.py`, `textlayer.py` / `paddle_rec.py` (OCR). **PDF engine:** `pdfcraft.py` (the program's own PDF
engine) + `checks/pdf.py` (technical checks) + `fixes.py` (allowed technical fixes). `importer.py` =
import an existing eCTD 3.2.2 application's sequences into a dossier (feeds lifecycle).

## 12. The app layer (`engine/dossier_engine/app/`) + entry points

HTTP API on localhost, D1 local-first (`api.py`, ~2276 lines; `store.py` workspace, ~2015 lines). Modules:
`auth.py` (cloud mode), `draft_api.py`, `drive_api.py`, `intake_api.py`, `review_api.py`,
`assistant_api.py`, `suite.py` (RIM product file — suite module 1), `suite_m2.py` (authority letters,
questions, commitments with deadlines — suite module 2), `exporter.py` (**lifecycle-aware export**, P1+P3).
Notable endpoints: `/api/variations`, `/api/variations/plan`, `/api/dossiers/{id}/export`,
`/api/dossiers/{id}/submissions`, `/api/dossiers/{id}/import-ectd`, `/api/package/validate`,
`/api/package/compare`, `/api/capabilities`, `/api/generators`, `/api/rules`, `/api/conditions`.
Mac desktop edition: `combined/mac/` (one local page + selftest).

## 13. Variations & lifecycle (the part most easily missed)

- `variations.py` — the variation picker: search the EDA variation list, plan a submission (grouping by
  highest class, submission type, mode). Pack = `eda.variations.gl026.v6`.
- `lifecycle.py` — the **lifecycle planner** (P3): folds every submitted sequence into a "current view",
  then per location decides **new / replace / delete** for the next sequence — for **both** eCTD 3.2.2
  (`to_ectd32`) and 4.0 (`to_ectd40`).
- `app/exporter.py` — lifecycle-aware export: a follow-on sequence takes its submission type (e.g.
  `var-pac-b`); the first sequence defaults to `maa`.
- `combined/respond.py` — the response submission unit (answering the authority in sequence 0001, 0002…).
- `importer.py` — ingest a prior eCTD application so a follow-on can be built on top of it.

## 14. Notes / traps

1. Do not judge a capability from one file. Submission types, variations, lifecycle and the CV catalogue
   are spread across §8 and §13 — not in `store.py`.
2. EG output is **provisional** by design until EDA publishes the official DTD / OIDs / CV. The v4 profile
   is the migration baseline for eCTD 4.0.
3. The program already produces **both** the current EDA format (CTD One-Submission, NP.CAPP.065 v5) and
   the provisional eCTD 3.2.2 / 4.0 — plus EU, GCC, ASEAN, NeeS.
4. Rule-packs carry the regulatory knowledge (versioned, with sources); the Python computes, the packs decide.
5. When you change the engine's shape, update this map.
