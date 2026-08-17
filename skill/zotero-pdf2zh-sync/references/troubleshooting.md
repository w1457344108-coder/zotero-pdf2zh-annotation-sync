# Troubleshooting

## Add-on unavailable

- Confirm Zotero is running.
- Confirm `PDF2zh Annotation Sync` is enabled in Zotero Add-ons.
- Retry `status` after Zotero has fully opened its library window.
- A `404` indicates the add-on did not register its loopback routes; restart Zotero once.

## Protocol mismatch

The Skill and add-on must both report protocol version `1`. Stop and reinstall matching versions. Never send a plan to a different protocol version.

## Source or target ambiguous

Run `selection`, then present candidate attachment titles and keys. An explicit user choice overrides selection. Require both attachments under the same parent item.

## PDF identity blocked

Page counts may differ, including untranslated trailing pages. A block means content anchors and monotonic page evidence were still insufficient. Ask the user to select the correct English attachment; never lower the identity threshold for that run.

## Text mapping blocked

If the English target lacks a usable text layer, text highlights and underlines cannot be created safely. Coordinate annotations may continue only when page identity and geometry pass.

## Stale plan

Any changed Zotero item version, annotation fingerprint, note fingerprint, or PDF hash invalidates the plan. Rerun `prepare`, repeat required decisions, and commit the new plan.

## Read-only group library

Return the dry-run preview and state that the group is not writable. Do not attempt to copy the result into the personal library unless the user asks for that separate operation.

## Undo conflict

Show each item edited after the batch. Restore only keys explicitly approved by the user. Unapproved items remain unchanged.
