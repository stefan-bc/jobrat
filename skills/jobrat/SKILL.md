---
name: jobrat
description: How to use the JobRat job-application tracker through its MCP server (tools add_job, find_job, update_job, set_note, add_stage, update_stage, list_cvs, get_cv, stats and the rest). Use whenever logging a job application, updating one after an email, call, interview, rejection or offer, recording interview stages or questions, researching a company, or reviewing which CV, route or source gets interviews. Also use when the user mentions JobRat, their job tracker, or asks "did I apply to X".
---

# JobRat

JobRat tracks job applications. Everything goes through its MCP server (`jobrat`). The user's own job-hunt procedure (where to search, form answers, which CV for which role) lives in their own notes; this skill covers only how to record things so the app's pages and stats stay right.

## Before adding anything

1. `find_job` with `jobUrl`, and again with `company` + `jobTitle`. It returns matches of any age and status. URLs vary (tracking parameters, aggregator links), so never rely on the URL alone.
2. Already there: update it (`update_job`) instead of adding. Re-running a batch: pass `upsert: true` to `add_job`, which updates a match (same URL, or company + title within 60 days) and keeps its status.
3. A different posting at the same company with the same title (new requisition): `allowDuplicate: true`.

## Logging an application

`add_job` (or `add_jobs_batch`, up to 50):

| Field | Rule |
|---|---|
| `jobTitle`, `company` | As on the posting. Use the same company spelling every time; it is what links jobs to the company profile. |
| `status`, `applied`, `appliedDate` | `applied`, `true`, ISO-8601 with offset. A job saved but not sent: `new` or `draft`, `applied: false`. |
| `source` | **Where the job was found**, one short clean name: `LinkedIn`, `Indeed`, `hiring.cafe`, `Himalayas`, the agency's name, or `Company site`. No IDs, no brackets, no "via". Stats group sources, but clean values keep the Jobs filter readable. |
| `tags` | Exactly one `route-*` and one `cv-*` (below), plus any free topic tags. `update_job` **replaces** the whole tag set: read the job's tags first and send them all back. |
| `cvVersion` | Optional CV revision label or date (e.g. `v2` or `2026-03-02`). If omitted, the server auto-stamps the linked Reactive Resume's `updatedAt` date so rewrites are tracked separately in CV stats. |
| `jobDescription` | The full posting text, never summarised. If you also record what was sent (answers, CV version, salary asked), put it first under `## WHAT I SENT THEM`, then the posting under `## JOB SPEC`. `N/A` only if there really is no text. |
| `jobUrl`, `location`, `workplaceType` (`Remote`/`Hybrid`/`Onsite`), `jobType` (`Full-time`/`Part-time`/`Contract`), `salaryRange` | Fill in whatever the posting gives. |
| `dueDate` | Leave out unless there is a real deadline (closing date, follow-up the user asked for). |

### Tags that drive the stats

- **Route**: how the application was sent. `route-company-ats` (the employer's own careers page or ATS: Greenhouse, Ashby, Lever, Workday …), `route-easy-apply` (LinkedIn Easy Apply or similar one-click), `route-agency` (through a recruitment agency). Without a tag the app guesses from `source` and company name, and guesses wrong for ATS links found on LinkedIn.
- **CV**: which CV variant was sent, `cv-<name>`. With Reactive Resume connected, **names must match**: the resume "CV Support Lead" is the tag `cv-support-lead` (drop the leading "CV ", lowercase, spaces to hyphens), and the app links them by name. `list_cvs` shows every tag and its linked resume, including resumes not used yet. A new variant: create the resume in Reactive Resume as "CV <Name>", then use its tag; `update_cv` sets label, target role and notes. Renaming a resume means renaming its tag on every job too. `get_cv` with `includeContent: true` returns the CV text.
- **Company industry**: when adding a job for a company with no `industry` yet (`get_company`), call `update_company` with a short, consistent `industry` label (e.g. `Fintech`, `Enterprise SaaS`, `AI & Automation`, `Banking & Finance`, `Consulting & IT Services`, `Crypto & Web3`, `Healthcare & Life Sciences`, `Insurance`, `Public Sector`, `Recruitment`) so the Jobs table's Industry column and Stats stay populated.

## After something happens

Set the status first; a status change adds a stage to the timeline by itself. Then add the detail.

| Event | Do |
|---|---|
| Interview or assessment invite | `update_job` status `interview`; `add_stage` with `type` (e.g. `1st Screening Interview`, `Technical Assessment`), `occurredAt` (ISO-8601, local time unless the user says otherwise), `format` (e.g. `Video (Teams)`), `durationMins`, `location` (address or meeting link), `outcome: pending`. A `type` containing interview, assessment, screen or call shows on the Interviews page. |
| Interview done | `update_stage` (`stageId` from `get_job`) `outcome: passed` or `failed`, plus notes. |
| Rejection | `update_job` status `rejected`. If the job had interview stages, also `update_stage` each still-pending one to `outcome: failed`; otherwise the Interviews page shows them as open. |
| Withdrawn, expired, offer | status `withdrawn`, `expired`, `offer`, then `offer-accepted` or `offer-declined`. Cancelled interview: `update_stage` `outcome: cancelled`. |
| Any news (email, call, figures, next step) | `set_note` with `mode: append` and a dated line: `YYYY-MM-DD: who, what, figures, next step`. Never `replace` unless rewriting the note deliberately. |

Ghosted is computed (status still `applied` 21 days after `appliedDate`); never set it. A correct `appliedDate` matters for this.

## Interview prep and the question bank

- Before a call: `get_job` (spec, notes, past stages, linked questions) and `get_company`. If the profile is thin, research the company and fill it in with `update_company` (website, LinkedIn, industry, size, HQ, description; `appendNote` for findings).
- After a call: save each question asked with `add_question` (or `add_questions_batch`, up to 20), 1–5 topic tags, and the answer given or a better one. Similar questions come back for confirmation: then pass `mergeInto` (append or replace the existing one) or `notSameAs` with the IDs shown.

## Cover letters and form answers

The Cover letters page holds snippets: tagged paragraphs about the user's real experience. Before drafting a cover letter or free-text answer, `list_snippets` (filter by tag, e.g. `teamwork`, `reporting`, `support`), reuse the facts and adapt the wording to the ad's terms. Never add facts a snippet doesn't hold. Save a new or improved paragraph the user approves with `add_snippet` or `update_snippet`.

## Reviewing what works

- `stats`: applied, interviews, rejected, waiting, ghosted, broken down by route, CV and source.
- `list_cvs` / `get_cv`: per-CV conversion, split by route and source, and its jobs. With `includeContent: true`, compare the CV text against the specs of jobs that reached interview versus ones that were ignored.
- `list_interviews`: every interview stage, newest first.
- Quote counts with their date ("5 interviews as of 2026-03-02"); they change daily.

## Don'ts

- Don't add without `find_job` first.
- Don't summarise or trim the job description.
- Don't send a partial tag list to `update_job`.
- Don't put IDs, URLs or notes in `source`.
- Don't invent dates: if the user didn't give a time, ask or leave `occurredAt` out.
