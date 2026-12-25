"""Persistent media-operation vocabularies shared by ORM and services."""

from typing import Literal, TypeAlias, get_args

MediaOperationKind: TypeAlias = Literal["import", "export", "delete", "delete_frame", "repair", "publish"]
OperationCallerScope: TypeAlias = Literal["workbench", "agent"]
OperationStatusKind: TypeAlias = Literal["queued", "running", "completed", "partial", "failed", "paused", "blocked", "cancelled", "unconfirmed"]
OperationPhaseKind: TypeAlias = Literal[
    "queued", "preparing", "copying", "converting", "verifying", "publishing", "committing", "committed", "cleaning", "finished"
]

MEDIA_OPERATION_KINDS = get_args(MediaOperationKind)
OPERATION_CALLER_SCOPES = get_args(OperationCallerScope)
OPERATION_STATUS_KINDS = get_args(OperationStatusKind)
OPERATION_PHASE_KINDS = get_args(OperationPhaseKind)
