from __future__ import annotations

import argparse
from pathlib import Path
import json
import sys
from typing import Callable, Mapping, Sequence

from .models import PROTOCOL_VERSION, Operation, SchemaError, SyncPlan
from .pdf_extract import extract_document
from .plugin_client import PluginClient, PluginError
from .prepare import parse_snapshot, prepare_sync
from .resolve import ResolutionError, resolve_plan


EXIT_ERROR = 1
EXIT_NEEDS_CONFIRMATION = 2
EXIT_BLOCKED = 3


def _write_json(path: str | None, payload: Mapping[str, object]) -> None:
    if not path:
        return
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_suffix(target.suffix + ".tmp")
    temporary.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    temporary.replace(target)


def _emit(payload: Mapping[str, object]) -> None:
    print(json.dumps(payload, ensure_ascii=False, separators=(",", ":")))


def _load_json(source: str) -> Mapping[str, object]:
    path = Path(source)
    raw = path.read_text(encoding="utf-8") if path.exists() else source
    value = json.loads(raw)
    if not isinstance(value, Mapping):
        raise ValueError("JSON input must be an object")
    return value


def _plan_exit(plan: SyncPlan) -> int:
    if plan.status == "blocked":
        return EXIT_BLOCKED
    if plan.status == "needs_confirmation":
        return EXIT_NEEDS_CONFIRMATION
    return 0


def _resolve_keys(client: PluginClient, source_key: str | None, target_key: str | None) -> tuple[str, str]:
    if source_key and target_key:
        return source_key, target_key
    selection = client.selection()
    contexts = selection.get("contexts", [])
    if isinstance(contexts, (list, tuple)):
        for context in contexts:
            if not isinstance(context, Mapping):
                continue
            candidate_source = source_key or context.get("sourceKey")
            candidate_target = target_key or context.get("targetKey")
            if candidate_source and candidate_target:
                return str(candidate_source), str(candidate_target)
    candidate_source = source_key or selection.get("sourceKey")
    candidate_target = target_key or selection.get("targetKey")
    if candidate_source and candidate_target:
        return str(candidate_source), str(candidate_target)
    raise ValueError("source and target attachments are ambiguous; provide --source-key and --target-key")


def operation_to_plugin_wire(operation: Operation) -> dict[str, object]:
    payload = operation.payload
    wire: dict[str, object] = {"type": operation.type}
    if operation.item_key is not None:
        wire["key"] = operation.item_key
    if operation.expected_fingerprint is not None:
        wire["expectedFingerprint"] = operation.expected_fingerprint
    if operation.type in {"create_annotation", "update_annotation"}:
        wire["annotation"] = _jsonable(payload.get("annotation", {}))
        wire["sourceKey"] = payload.get("sourceKey")
        wire["sourceFingerprint"] = payload.get("sourceFingerprint")
    elif operation.type == "delete_annotation":
        wire["sourceKey"] = payload.get("sourceKey")
        wire["targetKey"] = payload.get("targetKey", operation.item_key)
    elif operation.type == "link_annotations":
        wire["sourceKey"] = payload.get("sourceKey")
        wire["targetKey"] = payload.get("targetKey", operation.item_key)
        wire["mode"] = payload.get("mode", "link")
    elif operation.type == "update_note":
        wire["html"] = payload.get("html", "")
    return wire


def _jsonable(value: object) -> object:
    if isinstance(value, Mapping):
        return {str(key): _jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(item) for item in value]
    return value


def plan_to_plugin_wire(plan: SyncPlan) -> dict[str, object]:
    if plan.status != "ready":
        raise ValueError("only a ready plan can be committed")
    return {
        "protocolVersion": PROTOCOL_VERSION,
        "sourceKey": plan.source_key,
        "targetKey": plan.target_key,
        "parentKey": plan.parent_key,
        "batchId": plan.plan_id,
        "snapshotFingerprint": plan.snapshot_fingerprint,
        "operations": [operation_to_plugin_wire(operation) for operation in plan.operations],
    }


def _preflight(client: PluginClient, plan: SyncPlan) -> None:
    current = parse_snapshot(client.snapshot(plan.source_key, plan.target_key))
    if current.snapshot_fingerprint != plan.snapshot_fingerprint:
        raise ValueError("Zotero items changed after prepare; regenerate the plan")
    source_hash = extract_document(current.source.file_path).sha256
    target_hash = extract_document(current.target.file_path).sha256
    if source_hash != plan.evidence.get("sourcePDFSHA256") or target_hash != plan.evidence.get("targetPDFSHA256"):
        raise ValueError("a PDF file changed after prepare; regenerate the plan")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="pdf2zh-sync")
    parser.add_argument("--base-url", default="http://127.0.0.1:23119/pdf2zh-sync/v1")
    subparsers = parser.add_subparsers(dest="command", required=True)
    subparsers.add_parser("status")
    subparsers.add_parser("selection")
    for name in ("prepare", "dry-run"):
        command = subparsers.add_parser(name)
        command.add_argument("--source-key")
        command.add_argument("--target-key")
        command.add_argument("--out")
    resolve = subparsers.add_parser("resolve")
    resolve.add_argument("--plan", required=True)
    resolve.add_argument("--choices", required=True, help="JSON object or path to a JSON file")
    resolve.add_argument("--out")
    commit = subparsers.add_parser("commit")
    commit.add_argument("--plan", required=True)
    undo = subparsers.add_parser("undo")
    undo.add_argument("--batch-id")
    undo.add_argument("--choices", default="{}")
    return parser


def main(argv: Sequence[str] | None = None, *, client_factory: Callable[..., PluginClient] = PluginClient) -> int:
    args = build_parser().parse_args(argv)
    client = client_factory(base_url=args.base_url)
    try:
        if args.command == "status":
            _emit(client.status())
            return 0
        if args.command == "selection":
            _emit(client.selection())
            return 0
        if args.command in {"prepare", "dry-run"}:
            source_key, target_key = _resolve_keys(client, args.source_key, args.target_key)
            plan = prepare_sync(parse_snapshot(client.snapshot(source_key, target_key)))
            payload = plan.to_dict()
            if args.command == "prepare":
                _write_json(args.out, payload)
            _emit(payload)
            return _plan_exit(plan)
        if args.command == "resolve":
            plan = SyncPlan.from_dict(_load_json(args.plan))
            choices = {str(key): str(value) for key, value in _load_json(args.choices).items()}
            resolved = resolve_plan(plan, choices)
            payload = resolved.to_dict()
            _write_json(args.out, payload)
            _emit(payload)
            return _plan_exit(resolved)
        if args.command == "commit":
            plan = SyncPlan.from_dict(_load_json(args.plan))
            if plan.status != "ready":
                raise ValueError("plan still contains unresolved decisions or blocked items")
            if not plan.operations:
                _emit({"status": "no_changes", "counts": {"created": 0, "updated": 0, "deleted": 0, "linked": 0, "notes": 0}})
                return 0
            client.status()
            _preflight(client, plan)
            result = client.commit(plan_to_plugin_wire(plan))
            _emit({"status": "committed", **result})
            return 0
        if args.command == "undo":
            client.status()
            decisions = {str(key): str(value) for key, value in _load_json(args.choices).items()}
            result = client.undo(batch_id=args.batch_id, decisions=decisions)
            _emit({"status": "undone" if result.get("undone") else "needs_confirmation", **result})
            return EXIT_NEEDS_CONFIRMATION if result.get("conflicts") else 0
    except (PluginError, ResolutionError, SchemaError, OSError, ValueError, json.JSONDecodeError) as exc:
        _emit({"status": "error", "error": str(exc)})
        return EXIT_ERROR
    return EXIT_ERROR


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
