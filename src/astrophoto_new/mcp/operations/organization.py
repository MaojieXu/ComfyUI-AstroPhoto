"""Bind typed organization operations to the current storage lifetime."""

from collections.abc import Callable
from typing import TYPE_CHECKING

from ...core.receipts import Committed
from ...schemas.common import InputModel, OutputModel
from ..discovery import Operation

if TYPE_CHECKING:
    from ...app import Application
    from ...services import Services


def organization_operation[S](app: "Application[Services]", category: str, resolve: Callable[["Services"], S]):
    def op[T: InputModel](
        name: str,
        description: str,
        parameters: type[T],
        output: type[OutputModel],
        action: Callable[[S, T], OutputModel | Committed],
        *,
        read: bool = False,
    ) -> Operation[T]:
        def execute(data: T) -> OutputModel | Committed:
            with app.storage.acquire() as binding:
                return action(resolve(binding.services), data)

        return Operation(
            name=name,
            category=category,
            description=description,
            parameters=parameters,
            output=output,
            execute=execute,
            read_only=read,
            visible=lambda: True,
            allowed=lambda: app.runtime.trusted_local,
        )

    return op
