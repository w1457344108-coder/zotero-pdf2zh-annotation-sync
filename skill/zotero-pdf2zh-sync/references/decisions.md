# Decision Guide

Present decisions in Chinese and keep the exact choice identifiers available for `resolve`.

| Kind | Show | Allowed action |
| --- | --- | --- |
| `ambiguous_mapping` | Chinese source text, each English candidate, page index, score, and evidence | Select `candidate:N`, `skip`, or `cancel` |
| `source_deleted` | Deleted source key and linked English annotation | `delete_target`, `keep_target_unlinked`, `skip`, or `cancel` |
| `concurrent_edit` | Source and target comments, tags, colors, and text differences | `use_source`, `keep_target`, field-specific merge follow-up, `skip`, or `cancel` |
| `existing_target_overlap` | Existing manual English annotation and proposed mapped range | `link_existing`, `create_separate`, `skip`, or `cancel` |
| `translated_source_overlap` | Existing target plus its other mono/dual source relation | `link_existing`, `create_separate`, `skip`, or `cancel` |
| `linked_content_mismatch` | Linked pair without a trusted prior baseline | `use_source`, `keep_target`, `skip`, or `cancel` |
| `target_only_edit` | English-side edit and unchanged translated source | Prefer `keep_target`; use `use_source` only when explicitly requested |

Do not reduce uncertainty by using page proximity alone. Page identity, continuous English word ranges, column boundaries, and geometry must remain valid. Codex may compare the displayed short Chinese and English snippets to explain candidates, but the user's explicit choice is still required for a `needs_confirmation` result.

For `merge_fields`, ask which individual fields to take from each side. Do not automatically concatenate comments or union tags when both sides changed.
