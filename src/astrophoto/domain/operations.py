"""Persistent media-operation vocabularies shared by ORM and services."""

from typing import Literal, get_args

type StorageOperationKind = Literal["migration", "backup", "restore", "archive"]
STORAGE_OPERATION_KINDS = get_args(StorageOperationKind.__value__)
type MediaOperationKind = Literal["import", "export", "delete", "delete_frame", "repair", "publish", "migration", "backup", "restore", "archive"]
type OperationCallerScope = Literal["workbench", "agent"]
type OperationStatusKind = Literal["queued", "running", "completed", "partial", "failed", "paused", "blocked", "cancelled", "unconfirmed"]
type OperationPhaseKind = Literal[
    "queued", "preparing", "copying", "converting", "verifying", "publishing", "committing", "committed", "cleaning", "finished"
]

MEDIA_OPERATION_KINDS = get_args(MediaOperationKind.__value__)
OPERATION_CALLER_SCOPES = get_args(OperationCallerScope.__value__)
OPERATION_STATUS_KINDS = get_args(OperationStatusKind.__value__)
OPERATION_PHASE_KINDS = get_args(OperationPhaseKind.__value__)
