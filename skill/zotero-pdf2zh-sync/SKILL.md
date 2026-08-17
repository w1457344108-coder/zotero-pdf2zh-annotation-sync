---
name: zotero-pdf2zh-sync
description: Prepare, review, and commit one-way synchronization of Zotero-native annotations and annotation links from a PDF2zh mono or dual translated attachment to the matching English original. Use whenever the user asks to sync, copy, mirror, transfer, or undo PDF2zh/translated-paper highlights, underlines, comments, tags, notes, area annotations, handwriting, or text boxes back to an English PDF, including Chinese requests such as “把译文标注同步到英文原稿”“同步当前 mono/dual 的笔记”或“撤销上次 PDF2zh 标注同步”. Do not use for translating a PDF, ordinary Zotero search, or exporting unrelated notes.
compatibility: Windows, Zotero 9 with the PDF2zh Annotation Sync companion add-on, and local Python with pypdf and pdfplumber.
---

# Zotero PDF2zh Annotation Sync

Move annotations from one translated PDF2zh attachment to its English sibling without editing either PDF. The helper prepares a version-checked plan; the Zotero add-on alone performs native Zotero writes.

## Required workflow

1. Read [references/workflow.md](references/workflow.md) before invoking the helper. Read [references/decisions.md](references/decisions.md) whenever a plan needs confirmation.
2. Run `scripts/run_sync.ps1 status`. Stop if Zotero is unavailable or the protocol version is incompatible.
3. Resolve exactly one translated source and one English target under the same parent item. An explicitly named `mono` or `dual` source takes precedence over the current Zotero selection.
4. Run `prepare` or `dry-run` before any `commit`. Treat `prepare` as read-only.
5. Inspect the structured plan:
   - `ready`: commit unless the user requested preview only.
   - `needs_confirmation`: show each decision with the Chinese source text, proposed English range, page/context evidence, and available choices. Do not commit yet.
   - `blocked`: report the blocker and stop. Never override failed identity, permission, page, or geometry gates.
6. After the user answers every decision, run `resolve` into a new plan file. Commit only when the resolved plan reports `ready` and contains no decisions or blocked items.
7. Report a concise Chinese summary: created, updated, linked, skipped, deleted, pending, and failed counts. Expand only warnings and failures.

## Safety boundaries

- Keep synchronization one-way from the named PDF2zh attachment to the English original.
- Use the companion add-on through `http://127.0.0.1:23119/pdf2zh-sync/v1`; never write Zotero SQLite directly.
- Never modify or embed annotations into PDF files.
- Never send paper text, comments, or snippets to an external translation, embedding, or cloud service.
- Preserve Chinese user-authored comments, note text, tags, colors, and text-box content.
- Do not silently modify, link, duplicate, or delete an existing English annotation when the plan presents a conflict.
- Do not commit a stale plan. Let the helper recheck Zotero item state and both PDF hashes immediately before writing.
- A source deletion, concurrent edit, manual English overlap, or mono/dual overlap always requires the user's explicit choice.
- Undo only through the guarded `undo` command. If the target changed after the batch, present the per-item conflicts instead of forcing restoration.

## Annotation behavior

- Highlights and underlines map to English word ranges. A unique verified range may write automatically; ambiguous text requires confirmation.
- Notes/pins, image areas, ink paths, and text boxes use page-aware affine transforms. Invalid or out-of-page geometry is blocked at item scope.
- Standalone notes are not duplicated. Preserve translated-annotation links and add adjacent English-annotation links only through recognized Zotero links.
- Normal reruns are incremental and idempotent. A no-change plan performs no write.

## Commands

Run commands from this Skill directory:

```powershell
powershell -ExecutionPolicy Bypass -File scripts/run_sync.ps1 status
powershell -ExecutionPolicy Bypass -File scripts/run_sync.ps1 selection
powershell -ExecutionPolicy Bypass -File scripts/run_sync.ps1 prepare --source-key SOURCE --target-key TARGET --out PLAN.json
powershell -ExecutionPolicy Bypass -File scripts/run_sync.ps1 resolve --plan PLAN.json --choices CHOICES.json --out RESOLVED.json
powershell -ExecutionPolicy Bypass -File scripts/run_sync.ps1 commit --plan RESOLVED.json
powershell -ExecutionPolicy Bypass -File scripts/run_sync.ps1 undo
```

Use task-local temporary files for plans and choices. Do not place synchronization artifacts in the Zotero data directory.

Read [references/troubleshooting.md](references/troubleshooting.md) only when status, extraction, prepare, commit, or undo fails.
