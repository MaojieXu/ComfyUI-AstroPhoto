"""Persistent media-operation vocabularies shared by ORM and services."""

from typing import Literal, get_args

MediaOperationKind = Literal["import", "export", "delete", "delete_frame", "repair", "publish"]
OperationCallerScope = Literal["workbench", "agent"]
OperationStatus = Literal[
    "queued", "running", "completed", "partial", "failed", "paused", "blocked", "cancelled", "unconfirmed"
]
OperationPhase = Literal[
    "queued", "preparing", "copying", "converting", "verifying", "publishing", "committing", "committed", "cleaning", "finished"
]

MEDIA_OPERATION_KINDS = get_args(MediaOperationKind)
OPERATION_CALLER_SCOPES = get_args(OperationCallerScope)
OPERATION_STATUSES = get_args(OperationStatus)
OPERATION_PHASES = get_args(OperationPhase)
