from __future__ import annotations

from dataclasses import replace
from typing import Mapping

from .models import Operation, SchemaError, SyncPlan


class ResolutionError(ValueError):
    pass


NO_OPERATION_CHOICES = frozenset({"skip", "keep_target"})


def resolve_plan(plan: SyncPlan, resolutions: Mapping[str, str]) -> SyncPlan:
    """Resolve every decision by index or stable `kind:sourceKey` identifier."""
    if plan.blocked:
        raise ResolutionError("blocked plans cannot be resolved for commit")
    operations = list(plan.operations)
    unresolved = []
    for index, decision in enumerate(plan.decisions):
        stable_key = f"{decision.kind}:{decision.source_key or ''}"
        choice = resolutions.get(str(index), resolutions.get(stable_key))
        if choice is None:
            unresolved.append(decision)
            continue
        if choice not in decision.choices:
            raise ResolutionError(f"invalid choice {choice!r} for decision {index}")
        if choice == "cancel":
            raise ResolutionError("synchronization cancelled by decision")
        if choice in NO_OPERATION_CHOICES:
            continue
        templates = decision.context.get("operationTemplates", {})
        if not isinstance(templates, Mapping) or choice not in templates:
            raise ResolutionError(f"choice {choice!r} requires a more specific follow-up decision")
        try:
            operations.append(Operation.from_dict(templates[choice]))
        except (SchemaError, TypeError) as exc:
            raise ResolutionError(f"decision {index} contains an invalid operation template") from exc
    return replace(plan, operations=tuple(operations), decisions=tuple(unresolved))
