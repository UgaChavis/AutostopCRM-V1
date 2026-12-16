from __future__ import annotations

APP_DISPLAY_NAME = "AutoStop CRM"

STARTUP_ERROR_TITLE = "Ошибка запуска"
STARTUP_ERROR_MESSAGE = (
    "Не удалось запустить локальный API. Закройте другие копии программы и попробуйте снова."
)
UNEXPECTED_ERROR_TITLE = "Непредвиденная ошибка"
UNEXPECTED_ERROR_MESSAGE = (
    "Произошла непредвиденная ошибка. Подробности сохранены в журнале программы."
)
COLUMN_LABELS_RU: dict[str, str] = {
    "inbox": "Входящие",
    "in_progress": "В работе",
    "control": "На контроле",
    "done": "Готовые автомобили",
    "parts_store": "Магазин автозапчастей",
}

BUTTON_SAVE = "Сохранить"
BUTTON_CANCEL = "Отмена"

BUTTON_APPLY = "Применить"
BUTTON_RESET_DEFAULTS = "Сбросить по умолчанию"
BUTTON_SHOW_SECRET = "Показать"
BUTTON_HIDE_SECRET = "Скрыть"
BUTTON_COPY = "Копировать"

TOOLTIP_SETTINGS = "Открыть настройки интеграции с ChatGPT, OpenAI и MCP"


def normalize_text(value, *, default: str = "", limit: int | None = None) -> str:
    text = str(value or "").strip() or default
    return text if limit is None else text[:limit]
