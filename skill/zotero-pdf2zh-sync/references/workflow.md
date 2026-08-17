# Workflow

## 1. Check the local add-on

Run:

```powershell
powershell -ExecutionPolicy Bypass -File scripts/run_sync.ps1 status
```

Require `protocolVersion: 1`. Record the reported Zotero version and capabilities. Status is read-only.

## 2. Resolve one source and target

Explicit attachment keys are strongest. If the user names `mono` or `dual` but not an item key, inspect `selection` and match the attachment title under the selected parent. If more than one source or English target remains plausible, show titles and keys and ask the user to choose.

The source and target must:

- be PDF attachments;
- share the same Zotero parent and library;
- represent the same paper content;
- be writable for commit, although a read-only library may still be previewed.

Do not infer identity from filenames or page counts alone.

## 3. Prepare

Use a task-local absolute plan path:

```powershell
powershell -ExecutionPolicy Bypass -File scripts/run_sync.ps1 prepare `
  --source-key SOURCE_KEY `
  --target-key TARGET_KEY `
  --out C:\path\to\prepared-plan.json
```

Exit codes:

- `0`: ready;
- `2`: decisions remain;
- `3`: blocked;
- `1`: execution or protocol error.

The JSON written to stdout is authoritative. `prepare` makes no Zotero changes.

## 4. Resolve decisions

Create a choices object keyed by decision index or by `kind:sourceKey`:

```json
{
  "0": "candidate:1",
  "existing_target_overlap:ABCD1234": "link_existing"
}
```

Then run:

```powershell
powershell -ExecutionPolicy Bypass -File scripts/run_sync.ps1 resolve `
  --plan C:\path\to\prepared-plan.json `
  --choices C:\path\to\choices.json `
  --out C:\path\to\resolved-plan.json
```

If any decisions remain, continue presenting them. Do not invent a choice or remove a decision from JSON manually.

## 5. Commit

Commit only a `ready` resolved plan:

```powershell
powershell -ExecutionPolicy Bypass -File scripts/run_sync.ps1 commit `
  --plan C:\path\to\resolved-plan.json
```

The helper fetches a fresh snapshot and re-hashes both PDFs. A stale check failure means rerun prepare; do not patch the old plan.

## 6. Undo

Undo the most recent active local batch:

```powershell
powershell -ExecutionPolicy Bypass -File scripts/run_sync.ps1 undo
```

For a named batch use `--batch-id`. If conflicts are returned, ask whether each changed target may be restored, then pass the approved key choices in a JSON object. Undo journals remain local; mapping relations sync with Zotero.
