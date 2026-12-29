from typing import TYPE_CHECKING, Any

__all__ = ["PrintModuleService"]

if TYPE_CHECKING:
    from .service import PrintModuleService


def __getattr__(name: str) -> Any:
    # The PDF worker runs printing.pdf directly. Importing the service here
    # would load the full CRM document model and execute the PDF module twice.
    if name == "PrintModuleService":
        from .service import PrintModuleService

        return PrintModuleService
    raise AttributeError(name)
