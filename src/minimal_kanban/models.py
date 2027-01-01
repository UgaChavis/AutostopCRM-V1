from __future__ import annotations

import hashlib
import json
import math
import os
import re
import uuid
from collections.abc import Collection
from copy import deepcopy
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from decimal import Decimal, InvalidOperation, localcontext
from functools import lru_cache
from pathlib import PurePath
from typing import Any, Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from .json_safety import json_safe_value as _json_safe_value
from .repair_order import RepairOrder
from .texts import normalize_text
from .vehicle_profile import VehicleProfile, build_vehicle_display, normalize_license_plate

ColumnId = str
Indicator = Literal["green", "yellow", "red"]
TagColor = Literal["green", "yellow", "red"]
Status = Literal["ok", "warning", "critical", "expired"]
TimerState = Literal["inactive", "running"]
AuditSource = Literal["ui", "api", "mcp", "system"]
CashDirection = Literal["income", "expense"]
ClientType = Literal["person", "ip", "ooo", "company"]
InventoryUnit = Literal["шт", "л"]
InventoryMovementKind = Literal["incoming", "adjustment", "write_off", "return"]

DEFAULT_COLUMN_IDS: tuple[str, ...] = ("inbox", "in_progress", "control", "done", "parts_store")
VALID_INDICATORS: tuple[Indicator, ...] = ("green", "yellow", "red")
VALID_TAG_COLORS: tuple[TagColor, ...] = ("green", "yellow", "red")
VALID_STATUSES: tuple[Status, ...] = ("ok", "warning", "critical", "expired")
VALID_TIMER_STATES: tuple[TimerState, ...] = ("inactive", "running")
VALID_AUDIT_SOURCES: tuple[AuditSource, ...] = ("ui", "api", "mcp", "system")
VALID_CASH_DIRECTIONS: tuple[CashDirection, ...] = ("income", "expense")
VALID_CLIENT_TYPES: tuple[ClientType, ...] = ("person", "ip", "ooo", "company")
VALID_INVENTORY_UNITS: tuple[InventoryUnit, ...] = ("шт", "л")
VALID_INVENTORY_MOVEMENT_KINDS: tuple[InventoryMovementKind, ...] = (
    "incoming",
    "adjustment",
    "write_off",
    "return",
)
DEFAULT_INDICATOR: Indicator = "green"
DEFAULT_TAG_COLOR: TagColor = "green"
DEFAULT_DEADLINE_TOTAL_SECONDS = 24 * 3600
MAX_DEADLINE_TOTAL_SECONDS = 365 * 24 * 3600
WARNING_THRESHOLD_RATIO = 0.6
CRITICAL_THRESHOLD_RATIO = 0.15
BLINK_THRESHOLD_RATIO = 0.05
DEADLINE_HEAT_BUCKET_STEP_PERCENT = 5
DEADLINE_HEAT_BUCKET_COUNT = 100 // DEADLINE_HEAT_BUCKET_STEP_PERCENT
DEADLINE_HEAT_START_RGB = (83, 191, 122)
DEADLINE_HEAT_END_RGB = (212, 98, 98)
COLUMN_LABEL_LIMIT = 40
CARD_TITLE_LIMIT = 120
CARD_VEHICLE_LIMIT = 60
CARD_DESCRIPTION_LIMIT = 20000
CARD_BOARD_SUMMARY_LIMIT = 560
CARD_BOARD_SUMMARY_LINE_LIMIT = 5
CARD_MANUAL_TAG_LIMIT = 3
CARD_CREATE_RECEIPTS_SETTING = "card_create_receipts"
TAG_LIMIT = 4
TAG_LABEL_LIMIT = 24
STICKY_TEXT_LIMIT = 1000
STICKY_DEFAULT_TOTAL_SECONDS = 24 * 3600
ACTOR_NAME_LIMIT = 40
ATTACHMENT_FILE_NAME_LIMIT = 240
CASHBOX_NAME_LIMIT = 80
CASH_REGISTRATION_SEQUENCE_SETTING = "_cash_transaction_registration_seq"
CASHTRANSACTION_NOTE_LIMIT = 240
INVENTORY_ITEM_NAME_LIMIT = 180
INVENTORY_CATALOG_NUMBER_LIMIT = 120
INVENTORY_MOVEMENT_NOTE_LIMIT = 240
CLIENT_NAME_LIMIT = 120
CLIENT_FIELD_LIMIT = 160
CLIENT_NOTE_LIMIT = 2000
CLIENT_PHONE_LIMIT = 80
CLIENT_PHONES_LIMIT = 3
CLIENT_EMAILS_LIMIT = 3
CLIENT_VEHICLES_LIMIT = 50
CLIENT_VEHICLE_YEAR_LIMIT = 16
ARCHIVE_PREVIEW_LIMIT = 30
ARCHIVED_CARD_RETENTION_LIMIT = 300
AUDIT_EVENT_RETENTION_DAYS = 60
AUDIT_EVENT_RETENTION_LIMIT = 5000
REPAIR_ORDER_FILE_RETENTION_LIMIT = 300
MAX_ATTACHMENT_SIZE_BYTES = 15 * 1024 * 1024
CARD_AI_AUTOFILL_LOG_LIMIT = 24
DEFAULT_BUSINESS_TIMEZONE = "Asia/Krasnoyarsk"
POSITION_MAX_VALUE = 1_000_000
COUNTER_MAX_VALUE = 1_000_000
NORMALIZE_INT_ABS_MAX = 1_000_000_000_000
MONEY_MINOR_ABS_MAX = 100_000_000_000_000
REPAIR_ORDER_ROW_INDEX_MAX = 100_000
_COLUMN_ID_PATTERN = re.compile(r"[^a-z0-9_]+")
_SPACES_PATTERN = re.compile(r"\s+")
_CARD_COMPACT_VIN_LABEL_PATTERN = re.compile(r"(?i)\bVIN\s*[:=]?\s*[A-Z0-9-]{6,24}\b")
_CARD_COMPACT_VIN_PATTERN = re.compile(r"\b[A-HJ-NPR-Z0-9]{17}\b", re.IGNORECASE)
_CARD_COMPACT_PHONE_PATTERN = re.compile(
    r"(?:\+7|8)\s*(?:\(\s*\d{3}\s*\)|\d{3})\s*[\- ]?\s*\d{3}\s*[\- ]?\s*\d{2}\s*[\- ]?\s*\d{2}"
)
_CARD_COMPACT_EMAIL_PATTERN = re.compile(r"\b[\w.+-]+@[\w.-]+\.\w+\b", re.IGNORECASE)
_CARD_DESCRIPTION_UNDERLINE_PATTERN = re.compile(r"\+\+([\s\S]+?)\+\+")
_CARD_DESCRIPTION_BOLD_PATTERN = re.compile(r"\*\*([\s\S]+?)\*\*")
_CARD_DESCRIPTION_ITALIC_PATTERN = re.compile(r"(^|[^*])\*([^*\n]+?)\*(?!\*)")


def utc_now() -> datetime:
    return datetime.now(UTC)


def utc_now_iso() -> str:
    return utc_now().isoformat()


@lru_cache(maxsize=8)
def _business_timezone_for_name(timezone_name: str):
    try:
        return ZoneInfo(timezone_name)
    except (ValueError, ZoneInfoNotFoundError):
        return datetime.now().astimezone().tzinfo or UTC


def _business_timezone_name() -> str:
    timezone_name = (
        os.environ.get("AUTOSTOPCRM_BUSINESS_TIMEZONE")
        or os.environ.get("AUTOSTOPCRM_TIMEZONE")
        or DEFAULT_BUSINESS_TIMEZONE
    )
    return str(timezone_name).strip() or DEFAULT_BUSINESS_TIMEZONE


def clear_business_timezone_cache() -> None:
    _business_timezone_for_name.cache_clear()
    _parse_business_datetime_cached.cache_clear()
    _parse_aware_iso_datetime_cached.cache_clear()


def business_timezone():
    return _business_timezone_for_name(_business_timezone_name())


def _parse_business_datetime(raw: str, timezone_name: str) -> datetime | None:
    business_tz = _business_timezone_for_name(timezone_name)
    for date_format in ("%d.%m.%Y %H:%M", "%d.%m.%y %H:%M", "%d.%m.%Y", "%d.%m.%y"):
        try:
            return datetime.strptime(raw, date_format).replace(tzinfo=business_tz)
        except ValueError:
            continue
    try:
        parsed = datetime.fromisoformat(raw)
    except (TypeError, ValueError):
        return parse_datetime(raw)
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=business_tz)
    return parsed


@lru_cache(maxsize=8192)
def _parse_business_datetime_cached(raw: str, timezone_name: str) -> datetime | None:
    return _parse_business_datetime(raw, timezone_name)


@lru_cache(maxsize=8192)
def _parse_aware_iso_datetime_cached(raw: str) -> datetime | None:
    """Explicit ISO offsets do not depend on the configured business timezone."""
    try:
        parsed = datetime.fromisoformat(raw)
    except ValueError:
        return None
    return parsed if parsed.tzinfo is not None else None


def parse_business_datetime(value: str | None) -> datetime | None:
    if not value:
        return None
    raw = str(value).strip()
    if not raw:
        return None
    if len(raw) <= 128:
        aware = _parse_aware_iso_datetime_cached(raw)
        if aware is not None:
            return aware
    timezone_name = _business_timezone_name()
    if len(raw) > 128:
        return _parse_business_datetime(raw, timezone_name)
    return _parse_business_datetime_cached(raw, timezone_name)


def _parse_repair_order_seconds(value: str) -> datetime | None:
    for date_format in ("%d.%m.%Y %H:%M:%S", "%d.%m.%y %H:%M:%S"):
        try:
            local = datetime.strptime(value.strip().replace(",", " "), date_format)
        except ValueError:
            continue
        return parse_business_datetime(local.isoformat())
    return None


def parse_datetime(value: str | None) -> datetime | None:
    if not value:
        return None
    raw = str(value).strip()
    try:
        parsed = datetime.fromisoformat(raw)
    except (TypeError, ValueError):
        for date_format in ("%d.%m.%Y %H:%M", "%d.%m.%Y"):
            try:
                parsed = datetime.strptime(raw, date_format)
                local_tz = datetime.now().astimezone().tzinfo or UTC
                return parsed.replace(tzinfo=local_tz)
            except ValueError:
                continue
        return None
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=UTC)
    return parsed


def normalize_bool(value, *, default: bool = False) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, int) and value in (0, 1):
        return bool(value)
    if isinstance(value, str):
        normalized = value.strip().lower()
        if normalized in {"true", "1", "yes", "y"}:
            return True
        if normalized in {"false", "0", "no", "n"}:
            return False
    return default


def normalize_int(
    value,
    *,
    default: int = 0,
    minimum: int | None = None,
    maximum: int | None = None,
) -> int:
    if isinstance(value, bool):
        parsed = default
    else:
        try:
            numeric = float(value)
        except (OverflowError, TypeError, ValueError):
            numeric = float(default)
        if not math.isfinite(numeric) or not numeric.is_integer():
            numeric = float(default)
        if minimum is not None and numeric < minimum:
            return minimum
        if maximum is not None and numeric > maximum:
            return maximum
        if maximum is None and abs(numeric) > NORMALIZE_INT_ABS_MAX:
            numeric = float(default)
        parsed = int(numeric)
    if minimum is not None:
        parsed = max(minimum, parsed)
    if maximum is not None:
        parsed = min(maximum, parsed)
    return parsed


def normalize_indicator(value) -> Indicator:
    indicator = str(value or "").strip().lower()
    if indicator not in VALID_INDICATORS:
        return DEFAULT_INDICATOR
    return indicator


def normalize_timer_state(value, *, default: TimerState = "running") -> TimerState:
    timer_state = str(value or "").strip().lower()
    if timer_state not in VALID_TIMER_STATES:
        return default
    return timer_state


def normalize_source(value, *, default: AuditSource = "api") -> AuditSource:
    source = str(value or "").strip().lower()
    if source not in VALID_AUDIT_SOURCES:
        return default
    return source  # type: ignore[return-value]


def normalize_cash_direction(value, *, default: CashDirection = "income") -> CashDirection:
    direction = str(value or "").strip().lower()
    if direction not in VALID_CASH_DIRECTIONS:
        return default
    return direction  # type: ignore[return-value]


def normalize_inventory_unit(value, *, default: InventoryUnit = "шт") -> InventoryUnit:
    raw = str(value or "").strip().lower().replace(".", "")
    aliases = {
        "шт": "шт",
        "ш": "шт",
        "pcs": "шт",
        "piece": "шт",
        "pieces": "шт",
        "unit": "шт",
        "units": "шт",
        "л": "л",
        "лt": "л",
        "l": "л",
        "liter": "л",
        "litre": "л",
        "liters": "л",
        "litres": "л",
        "литр": "л",
        "литра": "л",
        "литров": "л",
    }
    normalized = aliases.get(raw, raw)
    if normalized not in VALID_INVENTORY_UNITS:
        return default
    return normalized  # type: ignore[return-value]


def normalize_inventory_movement_kind(
    value, *, default: InventoryMovementKind = "incoming"
) -> InventoryMovementKind:
    raw = str(value or "").strip().lower()
    aliases = {
        "приход": "incoming",
        "in": "incoming",
        "income": "incoming",
        "корректировка": "adjustment",
        "adjust": "adjustment",
        "writeoff": "write_off",
        "write-off": "write_off",
        "списание": "write_off",
        "списание_зн": "write_off",
        "возврат": "return",
        "back": "return",
    }
    normalized = aliases.get(raw, raw)
    if normalized not in VALID_INVENTORY_MOVEMENT_KINDS:
        return default
    return normalized  # type: ignore[return-value]


def normalize_decimal_text(
    value,
    *,
    default: str = "0",
    minimum: Decimal | None = None,
    maximum: Decimal | None = None,
) -> str:
    raw = str(value if value is not None else "").strip().replace(",", ".")
    if not raw:
        raw = default
    try:
        parsed = Decimal(raw)
    except (InvalidOperation, ValueError):
        parsed = Decimal(default or "0")
    if not parsed.is_finite():
        parsed = Decimal(default)
    if minimum is not None and parsed < minimum:
        parsed = minimum
    if maximum is not None and parsed > maximum:
        parsed = maximum
    if parsed == 0:
        return "0"
    # Normalization must not round stored quantities to the ambient precision.
    with localcontext() as context:
        context.prec = max(context.prec, len(parsed.as_tuple().digits))
        normalized = parsed.normalize()
    text = format(normalized, "f")
    return text.rstrip("0").rstrip(".") if "." in text else text


def normalize_client_type(value, *, default: ClientType = "person") -> ClientType:
    if type(value) is str and value in VALID_CLIENT_TYPES:
        return value
    raw = str(value or "").strip().lower()
    aliases = {
        "фл": "person",
        "физлицо": "person",
        "person": "person",
        "individual": "person",
        "ип": "ip",
        "ooo": "ooo",
        "ооо": "ooo",
        "llc": "ooo",
        "company": "company",
        "organization": "company",
        "организация": "company",
        "юрлицо": "company",
    }
    normalized = aliases.get(raw, raw)
    if normalized not in VALID_CLIENT_TYPES:
        return default
    return normalized  # type: ignore[return-value]


def normalize_column(
    value, *, valid_columns: Collection[str] | None = None, default: str = "inbox"
) -> ColumnId:
    column = str(value or "").strip().lower()
    if not column:
        return default
    if valid_columns is not None and column not in set(valid_columns):
        return default
    return column


def normalize_column_id(value) -> str:
    column_id = str(value or "").strip().lower()
    column_id = _COLUMN_ID_PATTERN.sub("_", column_id)
    column_id = re.sub(r"_+", "_", column_id).strip("_")
    return column_id[:64]


def _normalize_card_description(value: Any) -> str:
    """Keep authored Markdown whitespace and tolerate legacy non-text values."""
    if isinstance(value, str):
        return str(value)[:CARD_DESCRIPTION_LIMIT]
    return normalize_text(value, limit=CARD_DESCRIPTION_LIMIT)


def normalize_entity_id(value) -> str:
    return normalize_text(value, default="", limit=128) or str(uuid.uuid4())


def _profile_contacts(primary, values, normalize, normalize_all) -> list[str]:
    # Stored single contacts repeat the primary value. Still check its
    # canonical form and return a detached list, even for an empty profile.
    if type(primary) is str and type(values) is list:
        if not primary and not values:
            return []
        if (
            primary
            and len(values) == 1
            and type(values[0]) is str
            and values[0] == primary
            and normalize(primary) == primary
        ):
            return [primary]
    return normalize_all([normalize(primary), *list(values or [])])


def normalize_client_phone(value) -> str:
    text = normalize_text(value, default="", limit=CLIENT_PHONE_LIMIT)
    return _SPACES_PATTERN.sub(" ", text)


def _client_phone_dedupe_key(value: str) -> str:
    digits = re.sub(r"\D+", "", value)
    if len(digits) >= 10:
        return "7" + digits[-10:]
    return digits or value.casefold()


def normalize_client_phones(value) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        raw_items = re.split(r"[\n,;]+", value)
    elif isinstance(value, list):
        raw_items = [str(item) for item in value]
    else:
        return []
    phones: list[str] = []
    seen: set[str] = set()
    for raw in raw_items:
        phone = normalize_client_phone(raw)
        if not phone:
            continue
        dedupe_key = _client_phone_dedupe_key(phone)
        if dedupe_key in seen:
            continue
        seen.add(dedupe_key)
        phones.append(phone)
        if len(phones) >= CLIENT_PHONES_LIMIT:
            break
    return phones


def normalize_client_email(value) -> str:
    text = normalize_text(value, default="", limit=CLIENT_FIELD_LIMIT)
    return re.sub(r"\s+", "", text)


def normalize_client_emails(value) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        raw_items = re.split(r"[\n,;]+", value)
    elif isinstance(value, list):
        raw_items = [str(item) for item in value]
    else:
        return []
    emails: list[str] = []
    seen: set[str] = set()
    for raw in raw_items:
        email = normalize_client_email(raw)
        if not email:
            continue
        dedupe_key = email.casefold()
        if dedupe_key in seen:
            continue
        seen.add(dedupe_key)
        emails.append(email)
        if len(emails) >= CLIENT_EMAILS_LIMIT:
            break
    return emails


@dataclass(slots=True)
class ClientVehicle:
    id: str = ""
    vehicle: str = ""
    brand: str = ""
    model: str = ""
    vin: str = ""
    license_plate: str = ""
    year: str = ""
    mileage: str = ""
    body_number: str = ""
    chassis_number: str = ""
    engine_code: str = ""
    engine_model: str = ""
    gearbox_type: str = ""
    gearbox_model: str = ""
    drivetrain: str = ""
    notes: str = ""
    manual_fields: list[str] = field(default_factory=list)
    autofilled_fields: list[str] = field(default_factory=list)
    tentative_fields: list[str] = field(default_factory=list)
    field_sources: dict[str, str] = field(default_factory=dict)
    source_summary: str = ""
    source_confidence: float = 0.0
    source_links_or_refs: list[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        self.id = normalize_entity_id(self.id)
        self.brand = normalize_text(self.brand, default="", limit=CLIENT_FIELD_LIMIT)
        self.model = normalize_text(self.model, default="", limit=CLIENT_FIELD_LIMIT)
        generated_vehicle = " ".join(part for part in (self.brand, self.model) if part).strip()
        self.vehicle = normalize_text(
            self.vehicle, default=generated_vehicle, limit=CLIENT_FIELD_LIMIT
        )
        self.vin = normalize_text(self.vin, default="", limit=CLIENT_FIELD_LIMIT).upper()
        self.license_plate = normalize_license_plate(self.license_plate, limit=CLIENT_FIELD_LIMIT)
        self.year = normalize_text(self.year, default="", limit=CLIENT_VEHICLE_YEAR_LIMIT)
        self.mileage = normalize_text(self.mileage, default="", limit=CLIENT_FIELD_LIMIT)
        self.body_number = normalize_text(self.body_number, default="", limit=CLIENT_FIELD_LIMIT)
        self.chassis_number = normalize_text(
            self.chassis_number, default="", limit=CLIENT_FIELD_LIMIT
        )
        self.engine_code = normalize_text(self.engine_code, default="", limit=CLIENT_FIELD_LIMIT)
        self.engine_model = normalize_text(self.engine_model, default="", limit=CLIENT_FIELD_LIMIT)
        self.gearbox_type = normalize_text(self.gearbox_type, default="", limit=CLIENT_FIELD_LIMIT)
        self.gearbox_model = normalize_text(
            self.gearbox_model, default="", limit=CLIENT_FIELD_LIMIT
        )
        self.drivetrain = normalize_text(self.drivetrain, default="", limit=CLIENT_FIELD_LIMIT)
        self.notes = normalize_text(self.notes, default="", limit=CLIENT_NOTE_LIMIT)
        empty_lists = (
            "manual_fields",
            "autofilled_fields",
            "tentative_fields",
            "source_links_or_refs",
        )
        if (
            type(self) is ClientVehicle
            and all(
                type(getattr(self, name)) is list and not getattr(self, name)
                for name in empty_lists
            )
            and type(self.field_sources) is dict
            and not self.field_sources
            and type(self.source_summary) is str
            and not self.source_summary
            and type(self.source_confidence) is float
            and self.source_confidence == 0.0
        ):
            # Preserve detached collections without constructing an empty VehicleProfile.
            for name in empty_lists:
                setattr(self, name, [])
            self.field_sources = {}
            self.source_confidence = 0.0
        else:
            metadata = VehicleProfile.from_dict(self.source_metadata())
            if metadata.tentative_fields:
                metadata.autofilled_fields = sorted(
                    set(metadata.autofilled_fields) | set(metadata.tentative_fields)
                )
                metadata.manual_fields = sorted(
                    set(metadata.manual_fields) - set(metadata.tentative_fields)
                )
            for name in CLIENT_VEHICLE_METADATA_FIELDS:
                setattr(self, name, getattr(metadata, name))

    def source_metadata(self) -> dict[str, Any]:
        """Use VehicleProfile field names for provenance on both representations."""
        # Empty lists and maps are common and still need independent containers.
        data = {}
        for name in CLIENT_VEHICLE_METADATA_FIELDS:
            value = getattr(self, name)
            if type(value) in (list, dict) and not value:
                value = value.copy()
            elif type(value) not in (str, float):
                value = deepcopy(value)
            data[name] = value
        return data

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "vehicle": self.vehicle,
            "brand": self.brand,
            "model": self.model,
            "vin": self.vin,
            "license_plate": self.license_plate,
            "year": self.year,
            "mileage": self.mileage,
            "body_number": self.body_number,
            "chassis_number": self.chassis_number,
            "engine_code": self.engine_code,
            "engine_model": self.engine_model,
            "gearbox_type": self.gearbox_type,
            "gearbox_model": self.gearbox_model,
            "drivetrain": self.drivetrain,
            "notes": self.notes,
            **self.source_metadata(),
        }

    @classmethod
    def from_value(cls, value: Any) -> ClientVehicle | None:
        if isinstance(value, ClientVehicle):
            return cls(**value.to_dict())
        if isinstance(value, dict):
            vehicle = cls(
                id=value.get("id") or value.get("client_vehicle_id") or "",
                vehicle=value.get("vehicle") or value.get("name") or value.get("title") or "",
                brand=value.get("brand") or value.get("make") or "",
                model=value.get("model") or "",
                vin=value.get("vin") or "",
                license_plate=(
                    value.get("license_plate")
                    or value.get("plate")
                    or value.get("registration_plate")
                    or ""
                ),
                year=value.get("year") or "",
                mileage=value.get("mileage") or "",
                body_number=value.get("body_number") or "",
                chassis_number=value.get("chassis_number") or "",
                engine_code=value.get("engine_code") or "",
                engine_model=value.get("engine_model") or "",
                gearbox_type=value.get("gearbox_type") or "",
                gearbox_model=value.get("gearbox_model") or "",
                drivetrain=value.get("drivetrain") or value.get("drive_type") or "",
                notes=value.get("notes") or value.get("comment") or "",
                **{
                    name: value.get(name)
                    for name in CLIENT_VEHICLE_METADATA_FIELDS
                    if name in value
                },
            )
        else:
            vehicle = cls(vehicle=value)
        if not any(
            (
                vehicle.vehicle,
                vehicle.brand,
                vehicle.model,
                vehicle.vin,
                vehicle.license_plate,
                vehicle.body_number,
                vehicle.chassis_number,
            )
        ):
            return None
        return vehicle


CLIENT_VEHICLE_METADATA_FIELDS = (
    "manual_fields",
    "autofilled_fields",
    "tentative_fields",
    "field_sources",
    "source_summary",
    "source_confidence",
    "source_links_or_refs",
)


def normalize_client_vehicles(value) -> list[ClientVehicle]:
    if value is None:
        return []
    raw_items = value if isinstance(value, list) else [value]
    vehicles: list[ClientVehicle] = []
    seen: set[str] = set()
    for raw in raw_items:
        vehicle = ClientVehicle.from_value(raw)
        if vehicle is None:
            continue
        key = "|".join(
            part.casefold()
            for part in (
                vehicle.vehicle,
                vehicle.brand,
                vehicle.model,
                vehicle.vin,
                vehicle.license_plate,
                vehicle.year,
            )
            if part
        )
        if not key or key in seen:
            continue
        seen.add(key)
        vehicles.append(vehicle)
        if len(vehicles) >= CLIENT_VEHICLES_LIMIT:
            break
    return vehicles


def _sanitize_card_compact_text(value: str) -> str:
    text = " ".join(_strip_card_description_formatting(value).split())
    if not text:
        return ""
    text = _CARD_COMPACT_VIN_LABEL_PATTERN.sub("VIN: [VIN]", text)
    text = _CARD_COMPACT_VIN_PATTERN.sub("[VIN]", text)
    if "8" in text or "+7" in text:
        text = _CARD_COMPACT_PHONE_PATTERN.sub("[PHONE]", text)
    if "@" in text:
        text = _CARD_COMPACT_EMAIL_PATTERN.sub("[EMAIL]", text)
    return text


def _strip_card_description_formatting(value: str) -> str:
    text = str(value or "")
    if "*" not in text and "++" not in text:
        return text
    for _ in range(4):
        previous = text
        text = _CARD_DESCRIPTION_UNDERLINE_PATTERN.sub(r"\1", text)
        text = _CARD_DESCRIPTION_BOLD_PATTERN.sub(r"\1", text)
        text = _CARD_DESCRIPTION_ITALIC_PATTERN.sub(r"\1\2", text)
        if text == previous:
            break
    return text


def normalize_ai_autofill_log(value) -> list[dict[str, str]]:
    if not isinstance(value, list):
        return []
    items: list[dict[str, str]] = []
    for entry in value:
        if not isinstance(entry, dict):
            continue
        level = normalize_text(entry.get("level"), default="INFO", limit=8).upper()
        if level not in {"INFO", "RUN", "WAIT", "DONE", "WARN"}:
            level = "INFO"
        message = normalize_text(entry.get("message"), default="", limit=240)
        timestamp = normalize_text(entry.get("timestamp"), default="", limit=64)
        task_id = normalize_text(entry.get("task_id"), default="", limit=64)
        if not message:
            continue
        items.append(
            {
                "level": level,
                "message": message,
                "timestamp": timestamp,
                "task_id": task_id,
            }
        )
    if len(items) > CARD_AI_AUTOFILL_LOG_LIMIT:
        items = items[-CARD_AI_AUTOFILL_LOG_LIMIT:]
    return items


def normalize_money_minor(value, *, default: int = 0, minimum: int | None = None) -> int:
    parsed = _parse_money_minor_value(value, default=default)
    if parsed > MONEY_MINOR_ABS_MAX:
        parsed = MONEY_MINOR_ABS_MAX
    elif parsed < -MONEY_MINOR_ABS_MAX:
        parsed = -MONEY_MINOR_ABS_MAX
    if minimum is not None:
        parsed = max(minimum, parsed)
    return parsed


def _parse_money_minor_value(value, *, default: int = 0) -> int:
    if isinstance(value, bool):
        parsed = default
    elif isinstance(value, int):
        parsed = value
    elif isinstance(value, float):
        if not math.isfinite(value):
            parsed = default
        else:
            try:
                parsed = int(round(value * 100))
            except (OverflowError, ValueError):
                parsed = default
    else:
        text = "" if value is None else str(value).strip().replace(" ", "").replace(",", ".")
        if not text:
            parsed = default
        else:
            try:
                parsed_float = float(text)
                parsed = int(round(parsed_float * 100)) if math.isfinite(parsed_float) else default
            except (OverflowError, TypeError, ValueError):
                parsed = default
    return parsed


def format_money_minor(value: int) -> str:
    normalized = normalize_int(
        value,
        default=0,
        minimum=-MONEY_MINOR_ABS_MAX,
        maximum=MONEY_MINOR_ABS_MAX,
    )
    sign = "-" if normalized < 0 else ""
    amount = abs(normalized) / 100
    return sign + f"{amount:,.2f}".replace(",", " ").replace(".", ",") + " ₽"


def split_legacy_card_title(value) -> tuple[str, str]:
    title = normalize_text(value, default="Без названия", limit=CARD_TITLE_LIMIT)
    if " / " not in title:
        return "", title
    vehicle_part, task_part = title.split(" / ", 1)
    vehicle = normalize_text(vehicle_part, default="", limit=CARD_VEHICLE_LIMIT)
    task_title = normalize_text(task_part, default="", limit=CARD_TITLE_LIMIT)
    if vehicle and task_title:
        return vehicle, task_title
    return "", title


def normalize_actor_name(value, *, default: str = "СИСТЕМА") -> str:
    actor = normalize_text(value, default=default, limit=ACTOR_NAME_LIMIT)
    return _SPACES_PATTERN.sub(" ", actor)


def normalize_tag_label(value) -> str:
    normalized = normalize_text(value, limit=TAG_LABEL_LIMIT)
    normalized = normalized.replace(",", " ")
    normalized = _SPACES_PATTERN.sub(" ", normalized)
    return normalized.upper()


def normalize_tag_color(value) -> TagColor:
    color = str(value or "").strip().lower()
    if color not in VALID_TAG_COLORS:
        return DEFAULT_TAG_COLOR
    return color  # type: ignore[return-value]


def normalize_seen_by_users(value) -> dict[str, str]:
    if not isinstance(value, dict):
        return {}
    normalized: dict[str, str] = {}
    for raw_actor, raw_seen_at in value.items():
        actor_name = normalize_actor_name(raw_actor, default="")
        seen_at = parse_datetime(raw_seen_at)
        if not actor_name or seen_at is None:
            continue
        normalized[actor_name] = seen_at.isoformat()
    return normalized


@dataclass(slots=True)
class CardTag:
    label: str
    color: TagColor = DEFAULT_TAG_COLOR

    def __post_init__(self) -> None:
        self.label = normalize_tag_label(self.label)
        self.color = normalize_tag_color(self.color)

    def to_dict(self) -> dict[str, str]:
        return {"label": self.label, "color": self.color}

    @classmethod
    def from_value(cls, value) -> CardTag | None:
        if isinstance(value, CardTag):
            return cls(label=value.label, color=value.color)
        if isinstance(value, dict):
            label = normalize_tag_label(value.get("label") or value.get("name"))
            if not label:
                return None
            return cls(label=label, color=normalize_tag_color(value.get("color")))
        label = normalize_tag_label(value)
        if not label:
            return None
        return cls(label=label, color=DEFAULT_TAG_COLOR)


def normalize_tags(value) -> list[CardTag]:
    if value is None:
        return []
    if not isinstance(value, list):
        return []
    tags_by_label: dict[str, CardTag] = {}
    for raw in value:
        tag = CardTag.from_value(raw)
        if tag is None:
            continue
        tags_by_label[tag.label] = tag
        if len(tags_by_label) >= TAG_LIMIT:
            break
    return list(tags_by_label.values())


def normalize_file_name(value) -> str:
    raw_name = normalize_text(value)
    if not raw_name:
        return ""
    safe_name = re.split(r"[\\/]+", raw_name)[-1]
    safe_name = safe_name.replace("\x00", "")
    safe_name = re.sub(r'[<>:"/\\\\|?*]+', "_", safe_name)
    safe_name = re.sub(r"\s+", " ", safe_name).strip(" .")
    if not safe_name:
        return ""
    if len(safe_name) <= ATTACHMENT_FILE_NAME_LIMIT:
        return safe_name.rstrip(" .")
    suffix = PurePath(safe_name).suffix
    if suffix and len(suffix) < ATTACHMENT_FILE_NAME_LIMIT:
        stem_limit = ATTACHMENT_FILE_NAME_LIMIT - len(suffix)
        stem = safe_name[: -len(suffix)].rstrip(" .")
        stem = stem[:stem_limit].rstrip(" .")
        if stem:
            return f"{stem}{suffix}".rstrip(" .")
    return safe_name[:ATTACHMENT_FILE_NAME_LIMIT].rstrip(" .")


def indicator_from_status(status: Status) -> Indicator:
    if status == "warning":
        return "yellow"
    if status in {"critical", "expired"}:
        return "red"
    return "green"


def _clamp_ratio(value: object) -> float:
    if isinstance(value, bool):
        return 0.0
    try:
        numeric = float(value)
    except (OverflowError, TypeError, ValueError):
        return 0.0
    if not math.isfinite(numeric):
        return 0.0
    return max(0.0, min(1.0, numeric))


def _normalize_positive_seconds(value: object, *, default: int) -> int:
    return normalize_int(
        value,
        default=default,
        minimum=1,
        maximum=MAX_DEADLINE_TOTAL_SECONDS,
    )


def _normalize_non_negative_seconds(value: object) -> int:
    return normalize_int(value, default=0, minimum=0, maximum=MAX_DEADLINE_TOTAL_SECONDS)


def _normalize_deadline_heat_bucket(bucket: object) -> int:
    return normalize_int(
        bucket,
        default=0,
        minimum=0,
        maximum=DEADLINE_HEAT_BUCKET_COUNT,
    )


def _interpolate_channel(start: int, end: int, ratio: float) -> int:
    return max(0, min(255, round(start + ((end - start) * ratio))))


def _interpolate_rgb(
    start: tuple[int, int, int], end: tuple[int, int, int], ratio: float
) -> tuple[int, int, int]:
    bounded_ratio = _clamp_ratio(ratio)
    return (
        _interpolate_channel(start[0], end[0], bounded_ratio),
        _interpolate_channel(start[1], end[1], bounded_ratio),
        _interpolate_channel(start[2], end[2], bounded_ratio),
    )


def _rgb_to_hex(rgb: tuple[int, int, int]) -> str:
    return "#{:02x}{:02x}{:02x}".format(*rgb)


def _rgb_to_rgba(rgb: tuple[int, int, int], alpha: float) -> str:
    bounded_alpha = _clamp_ratio(alpha)
    return f"rgba({rgb[0]}, {rgb[1]}, {rgb[2]}, {bounded_alpha:.3f})"


def calculate_deadline_progress_ratio(remaining_seconds: int, total_seconds: int) -> float:
    total = _normalize_positive_seconds(total_seconds, default=DEFAULT_DEADLINE_TOTAL_SECONDS)
    remaining = normalize_int(
        remaining_seconds,
        default=0,
        minimum=0,
        maximum=MAX_DEADLINE_TOTAL_SECONDS,
    )
    return _clamp_ratio(1.0 - (remaining / total))


def calculate_deadline_progress_bucket(progress_ratio: float) -> int:
    return max(
        0,
        min(
            DEADLINE_HEAT_BUCKET_COUNT,
            math.floor(_clamp_ratio(progress_ratio) * DEADLINE_HEAT_BUCKET_COUNT),
        ),
    )


def deadline_heat_rgb_for_bucket(bucket: int) -> tuple[int, int, int]:
    bounded_bucket = _normalize_deadline_heat_bucket(bucket)
    ratio = bounded_bucket / DEADLINE_HEAT_BUCKET_COUNT
    return _interpolate_rgb(DEADLINE_HEAT_START_RGB, DEADLINE_HEAT_END_RGB, ratio)


def deadline_heat_color_for_bucket(bucket: int) -> str:
    return _rgb_to_hex(deadline_heat_rgb_for_bucket(bucket))


def deadline_heat_border_color_for_bucket(bucket: int) -> str:
    bounded_bucket = _normalize_deadline_heat_bucket(bucket)
    ratio = bounded_bucket / DEADLINE_HEAT_BUCKET_COUNT
    return _rgb_to_rgba(deadline_heat_rgb_for_bucket(bounded_bucket), 0.34 + (ratio * 0.54))


def deadline_heat_ring_color_for_bucket(bucket: int) -> str:
    bounded_bucket = _normalize_deadline_heat_bucket(bucket)
    ratio = bounded_bucket / DEADLINE_HEAT_BUCKET_COUNT
    return _rgb_to_rgba(deadline_heat_rgb_for_bucket(bounded_bucket), 0.08 + (ratio * 0.26))


def deadline_heat_glow_color_for_bucket(bucket: int) -> str:
    bounded_bucket = _normalize_deadline_heat_bucket(bucket)
    ratio = bounded_bucket / DEADLINE_HEAT_BUCKET_COUNT
    return _rgb_to_rgba(deadline_heat_rgb_for_bucket(bounded_bucket), 0.04 + (ratio * 0.24))


# The palette depends only on the 21 progress steps, never on a card or viewer.
_DEADLINE_PALETTE = tuple(
    (
        deadline_heat_color_for_bucket(bucket),
        deadline_heat_border_color_for_bucket(bucket),
        deadline_heat_ring_color_for_bucket(bucket),
        deadline_heat_glow_color_for_bucket(bucket),
    )
    for bucket in range(DEADLINE_HEAT_BUCKET_COUNT + 1)
)


def format_remaining_seconds(seconds: int) -> str:
    total_seconds = _normalize_non_negative_seconds(seconds)
    days, remainder = divmod(total_seconds, 24 * 3600)
    hours, remainder = divmod(remainder, 3600)
    minutes, secs = divmod(remainder, 60)
    return f"{days}д {hours:02d}:{minutes:02d}:{secs:02d}"


def short_entity_id(value, *, prefix: str) -> str:
    token = str(value or "").strip().split("-", 1)[0].upper()
    token = re.sub(r"[^A-Z0-9]+", "", token)[:8]
    if not token:
        token = "UNKNOWN"
    return f"{prefix}-{token}"


def split_seconds_to_days_hours(seconds: int) -> tuple[int, int]:
    total_seconds = _normalize_non_negative_seconds(seconds)
    if total_seconds == 0:
        return 0, 1
    rounded_hours = max(1, math.ceil(total_seconds / 3600))
    days, hours = divmod(rounded_hours, 24)
    return days, hours


@dataclass(slots=True)
class Column:
    id: str
    label: str
    position: int = 0

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "label": self.label,
            "position": self.position,
        }

    @classmethod
    def from_dict(cls, payload: dict, *, fallback_position: int = 0) -> Column:
        if not isinstance(payload, dict):
            raise TypeError("Column payload must be a dictionary.")
        column_id = normalize_column_id(payload.get("id"))
        label = normalize_text(payload.get("label"), limit=COLUMN_LABEL_LIMIT)
        position = normalize_int(
            payload.get("position"),
            default=fallback_position,
            minimum=0,
            maximum=POSITION_MAX_VALUE,
        )
        if not column_id or not label:
            raise ValueError("Column id and label are required.")
        return cls(id=column_id, label=label, position=position)


@dataclass(slots=True)
class Attachment:
    id: str
    file_name: str
    stored_name: str
    mime_type: str
    size_bytes: int
    created_at: str
    created_by: str
    removed: bool = False
    removed_at: str = ""
    removed_by: str = ""

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "file_name": self.file_name,
            "stored_name": self.stored_name,
            "mime_type": self.mime_type,
            "size_bytes": self.size_bytes,
            "created_at": self.created_at,
            "created_by": self.created_by,
            "removed": self.removed,
            "removed_at": self.removed_at,
            "removed_by": self.removed_by,
        }

    @classmethod
    def from_dict(cls, payload: dict) -> Attachment:
        if not isinstance(payload, dict):
            raise TypeError("Attachment payload must be a dictionary.")
        file_name = normalize_file_name(payload.get("file_name"))
        stored_name = normalize_file_name(payload.get("stored_name"))
        created_at = parse_datetime(payload.get("created_at")) or utc_now()
        if not file_name or not stored_name:
            raise ValueError("Attachment file_name and stored_name are required.")
        return cls(
            id=normalize_entity_id(payload.get("id")),
            file_name=file_name,
            stored_name=stored_name,
            mime_type=normalize_text(
                payload.get("mime_type"), default="application/octet-stream", limit=100
            ),
            size_bytes=normalize_int(
                payload.get("size_bytes"),
                default=0,
                minimum=0,
                maximum=MAX_ATTACHMENT_SIZE_BYTES,
            ),
            created_at=created_at.isoformat(),
            created_by=normalize_actor_name(payload.get("created_by"), default="СИСТЕМА"),
            removed=normalize_bool(payload.get("removed"), default=False),
            removed_at=(parse_datetime(payload.get("removed_at")) or "").isoformat()
            if parse_datetime(payload.get("removed_at"))
            else "",
            removed_by=normalize_actor_name(payload.get("removed_by"), default=""),
        )


@dataclass(slots=True)
class StickyNote:
    id: str
    text: str
    x: int
    y: int
    created_at: str
    updated_at: str
    deadline_timestamp: str
    deadline_total_seconds: int = STICKY_DEFAULT_TOTAL_SECONDS

    def deadline_datetime(self) -> datetime:
        deadline = parse_datetime(self.deadline_timestamp)
        if deadline is None:
            deadline = utc_now() + timedelta(
                seconds=_normalize_positive_seconds(
                    self.deadline_total_seconds, default=STICKY_DEFAULT_TOTAL_SECONDS
                )
            )
            self.deadline_timestamp = deadline.isoformat()
        return deadline

    def remaining_seconds(self, reference_time: datetime | None = None) -> int:
        if reference_time is None:
            reference_time = utc_now()
        return max(0, int((self.deadline_datetime() - reference_time).total_seconds()))

    def remaining_ratio(self, reference_time: datetime | None = None) -> float:
        total = _normalize_positive_seconds(
            self.deadline_total_seconds, default=STICKY_DEFAULT_TOTAL_SECONDS
        )
        return self.remaining_seconds(reference_time) / total

    def opacity(self, reference_time: datetime | None = None) -> float:
        ratio = _clamp_ratio(self.remaining_ratio(reference_time))
        return round(0.5 + (0.4 * ratio), 3)

    def to_dict(self, reference_time: datetime | None = None) -> dict:
        remaining = self.remaining_seconds(reference_time)
        ratio = self.remaining_ratio(reference_time)
        return {
            "id": self.id,
            "short_id": short_entity_id(self.id, prefix="S"),
            "text": self.text,
            "x": self.x,
            "y": self.y,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "deadline_timestamp": self.deadline_timestamp,
            "deadline_total_seconds": self.deadline_total_seconds,
            "remaining_seconds": remaining,
            "remaining_ratio": ratio,
            "opacity": self.opacity(reference_time),
            "is_expired": remaining <= 0,
        }

    def to_storage_dict(self) -> dict:
        return {
            "id": self.id,
            "text": self.text,
            "x": self.x,
            "y": self.y,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "deadline_timestamp": self.deadline_timestamp,
            "deadline_total_seconds": self.deadline_total_seconds,
        }

    @classmethod
    def from_dict(cls, payload: dict) -> StickyNote:
        if not isinstance(payload, dict):
            raise TypeError("Sticky note payload must be a dictionary.")
        created_at = parse_datetime(payload.get("created_at")) or utc_now()
        updated_at = parse_datetime(payload.get("updated_at")) or created_at
        deadline_total_seconds = normalize_int(
            payload.get("deadline_total_seconds"),
            default=STICKY_DEFAULT_TOTAL_SECONDS,
            minimum=1,
            maximum=MAX_DEADLINE_TOTAL_SECONDS,
        )
        deadline = parse_datetime(payload.get("deadline_timestamp"))
        if deadline is None:
            deadline = created_at + timedelta(seconds=deadline_total_seconds)
        return cls(
            id=normalize_entity_id(payload.get("id")),
            text=normalize_text(payload.get("text"), default="ЗАМЕТКА", limit=STICKY_TEXT_LIMIT),
            x=normalize_int(payload.get("x"), default=0, minimum=0, maximum=200_000),
            y=normalize_int(payload.get("y"), default=0, minimum=0, maximum=200_000),
            created_at=created_at.isoformat(),
            updated_at=updated_at.isoformat(),
            deadline_timestamp=deadline.isoformat(),
            deadline_total_seconds=deadline_total_seconds,
        )


@dataclass(slots=True)
class AuditEvent:
    id: str
    timestamp: str
    actor_name: str
    source: AuditSource
    action: str
    message: str
    details: dict[str, Any] = field(default_factory=dict)
    card_id: str | None = None

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "timestamp": self.timestamp,
            "actor_name": self.actor_name,
            "source": self.source,
            "action": self.action,
            "message": self.message,
            "details": dict(self.details),
            "card_id": self.card_id,
        }

    @classmethod
    def from_dict(cls, payload: dict) -> AuditEvent:
        if not isinstance(payload, dict):
            raise TypeError("Audit event payload must be a dictionary.")
        timestamp = parse_datetime(payload.get("timestamp")) or utc_now()
        details = payload.get("details")
        if not isinstance(details, dict):
            details = {}
        card_id = normalize_text(payload.get("card_id"), default="", limit=128) or None
        return cls(
            id=normalize_entity_id(payload.get("id")),
            timestamp=timestamp.isoformat(),
            actor_name=normalize_actor_name(payload.get("actor_name")),
            source=normalize_source(payload.get("source"), default="system"),
            action=normalize_text(payload.get("action"), default="unknown", limit=80),
            message=normalize_text(payload.get("message"), default="Событие", limit=300),
            details=details,
            card_id=card_id,
        )


@dataclass(slots=True)
class CashBox:
    id: str
    name: str
    order: int
    created_at: str
    updated_at: str

    def to_dict(self) -> dict[str, str]:
        return {
            "id": self.id,
            "short_id": short_entity_id(self.id, prefix="CB"),
            "name": self.name,
            "order": self.order,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }

    def to_storage_dict(self) -> dict[str, str]:
        return {
            "id": self.id,
            "name": self.name,
            "order": self.order,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }

    @classmethod
    def from_dict(cls, payload: dict) -> CashBox:
        if not isinstance(payload, dict):
            raise TypeError("Cash box payload must be a dictionary.")
        created_at = parse_datetime(payload.get("created_at")) or utc_now()
        updated_at = parse_datetime(payload.get("updated_at")) or created_at
        name = normalize_text(payload.get("name"), limit=CASHBOX_NAME_LIMIT)
        if not name:
            raise ValueError("Cash box name is required.")
        order = normalize_int(payload.get("order"), default=0, minimum=0, maximum=10_000)
        return cls(
            id=normalize_entity_id(payload.get("id")),
            name=name,
            order=order,
            created_at=created_at.isoformat(),
            updated_at=updated_at.isoformat(),
        )


@dataclass(slots=True)
class CashTransaction:
    id: str
    cashbox_id: str
    direction: CashDirection
    amount_minor: int
    note: str
    created_at: str
    actor_name: str
    source: AuditSource
    employee_id: str = ""
    employee_name: str = ""
    transaction_kind: str = ""
    transfer_group_id: str = ""
    related_transaction_id: str = ""
    registration_seq: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "short_id": short_entity_id(self.id, prefix="CT"),
            "cashbox_id": self.cashbox_id,
            "direction": self.direction,
            "amount_minor": self.amount_minor,
            "amount_display": format_money_minor(self.amount_minor),
            "note": self.note,
            "created_at": self.created_at,
            "actor_name": self.actor_name,
            "source": self.source,
            "employee_id": self.employee_id,
            "employee_name": self.employee_name,
            "transaction_kind": self.transaction_kind,
            "transfer_group_id": self.transfer_group_id,
            "related_transaction_id": self.related_transaction_id,
        }

    def to_storage_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "cashbox_id": self.cashbox_id,
            **({"registration_seq": self.registration_seq} if self.registration_seq else {}),
            "direction": self.direction,
            "amount_minor": self.amount_minor,
            "note": self.note,
            "created_at": self.created_at,
            "actor_name": self.actor_name,
            "source": self.source,
            "employee_id": self.employee_id,
            "employee_name": self.employee_name,
            "transaction_kind": self.transaction_kind,
            "transfer_group_id": self.transfer_group_id,
            "related_transaction_id": self.related_transaction_id,
        }

    @classmethod
    def from_dict(cls, payload: dict) -> CashTransaction:
        if not isinstance(payload, dict):
            raise TypeError("Cash transaction payload must be a dictionary.")
        created_at = parse_business_datetime(payload.get("created_at")) or utc_now()
        cashbox_id = normalize_text(payload.get("cashbox_id"), default="", limit=128)
        if not cashbox_id:
            raise ValueError("Cash transaction cashbox_id is required.")
        return cls(
            id=normalize_entity_id(payload.get("id")),
            cashbox_id=cashbox_id,
            direction=normalize_cash_direction(payload.get("direction")),
            amount_minor=normalize_money_minor(payload.get("amount_minor"), minimum=1),
            note=normalize_text(payload.get("note"), default="", limit=CASHTRANSACTION_NOTE_LIMIT),
            created_at=created_at.isoformat(),
            actor_name=normalize_actor_name(payload.get("actor_name")),
            source=normalize_source(payload.get("source"), default="api"),
            employee_id=normalize_text(payload.get("employee_id"), default="", limit=64),
            employee_name=normalize_text(payload.get("employee_name"), default="", limit=80),
            transaction_kind=normalize_text(payload.get("transaction_kind"), default="", limit=32),
            transfer_group_id=normalize_text(
                payload.get("transfer_group_id"), default="", limit=128
            ),
            registration_seq=payload.get("registration_seq", 0),
            related_transaction_id=normalize_text(
                payload.get("related_transaction_id"), default="", limit=128
            ),
        )


@dataclass(slots=True)
class InventoryItem:
    id: str
    name: str
    catalog_number: str
    unit: InventoryUnit
    quantity: str
    cost_price: str
    sale_price: str
    created_at: str
    updated_at: str

    def to_dict(self) -> dict[str, str]:
        return {
            "id": self.id,
            "short_id": short_entity_id(self.id, prefix="WH"),
            "name": self.name,
            "catalog_number": self.catalog_number,
            "unit": self.unit,
            "quantity": self.quantity,
            "quantity_display": f"{self.quantity} {self.unit}",
            "cost_price": self.cost_price,
            "sale_price": self.sale_price,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }

    def to_storage_dict(self) -> dict[str, str]:
        return {
            "id": self.id,
            "name": self.name,
            "catalog_number": self.catalog_number,
            "unit": self.unit,
            "quantity": self.quantity,
            "cost_price": self.cost_price,
            "sale_price": self.sale_price,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }

    @classmethod
    def from_dict(cls, payload: dict) -> InventoryItem:
        if not isinstance(payload, dict):
            raise TypeError("Inventory item payload must be a dictionary.")
        created_at = parse_datetime(payload.get("created_at")) or utc_now()
        updated_at = parse_datetime(payload.get("updated_at")) or created_at
        name = normalize_text(payload.get("name"), limit=INVENTORY_ITEM_NAME_LIMIT)
        if not name:
            raise ValueError("Inventory item name is required.")
        return cls(
            id=normalize_entity_id(payload.get("id") or payload.get("item_id")),
            name=name,
            catalog_number=normalize_text(
                payload.get("catalog_number", payload.get("catalogNumber", "")),
                default="",
                limit=INVENTORY_CATALOG_NUMBER_LIMIT,
            ),
            unit=normalize_inventory_unit(payload.get("unit")),
            quantity=normalize_decimal_text(
                payload.get("quantity"), default="0", minimum=Decimal("0")
            ),
            cost_price=normalize_decimal_text(
                payload.get("cost_price", payload.get("costPrice", "")),
                default="0",
                minimum=Decimal("0"),
            ),
            sale_price=normalize_decimal_text(
                payload.get("sale_price", payload.get("salePrice", payload.get("price", ""))),
                default="0",
                minimum=Decimal("0"),
            ),
            created_at=created_at.isoformat(),
            updated_at=updated_at.isoformat(),
        )


@dataclass(slots=True)
class InventoryMovement:
    id: str
    item_id: str
    kind: InventoryMovementKind
    quantity: str
    quantity_delta: str
    unit: InventoryUnit
    cost_price: str
    sale_price: str
    created_at: str
    actor_name: str
    source: AuditSource
    card_id: str = ""
    repair_order_number: str = ""
    repair_order_row_index: int = -1
    related_movement_id: str = ""
    note: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "short_id": short_entity_id(self.id, prefix="WM"),
            "item_id": self.item_id,
            "kind": self.kind,
            "quantity": self.quantity,
            "quantity_delta": self.quantity_delta,
            "unit": self.unit,
            "cost_price": self.cost_price,
            "sale_price": self.sale_price,
            "created_at": self.created_at,
            "actor_name": self.actor_name,
            "source": self.source,
            "card_id": self.card_id,
            "repair_order_number": self.repair_order_number,
            "repair_order_row_index": self.repair_order_row_index,
            "related_movement_id": self.related_movement_id,
            "note": self.note,
        }

    def to_storage_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "item_id": self.item_id,
            "kind": self.kind,
            "quantity": self.quantity,
            "quantity_delta": self.quantity_delta,
            "unit": self.unit,
            "cost_price": self.cost_price,
            "sale_price": self.sale_price,
            "created_at": self.created_at,
            "actor_name": self.actor_name,
            "source": self.source,
            "card_id": self.card_id,
            "repair_order_number": self.repair_order_number,
            "repair_order_row_index": self.repair_order_row_index,
            "related_movement_id": self.related_movement_id,
            "note": self.note,
        }

    @classmethod
    def from_dict(cls, payload: dict) -> InventoryMovement:
        if not isinstance(payload, dict):
            raise TypeError("Inventory movement payload must be a dictionary.")
        item_id = normalize_text(payload.get("item_id", payload.get("inventory_item_id", "")))
        if not item_id:
            raise ValueError("Inventory movement item_id is required.")
        created_at = parse_datetime(payload.get("created_at")) or utc_now()
        quantity = normalize_decimal_text(
            payload.get("quantity"), default="0", minimum=Decimal("0")
        )
        raw_quantity_delta = payload.get("quantity_delta")
        kind = normalize_inventory_movement_kind(payload.get("kind"))
        quantity_delta = normalize_decimal_text(raw_quantity_delta, default="0")
        if raw_quantity_delta in (None, ""):
            quantity_delta = f"-{quantity}" if kind == "write_off" and quantity != "0" else quantity
        return cls(
            id=normalize_entity_id(payload.get("id") or payload.get("movement_id")),
            item_id=item_id,
            kind=kind,
            quantity=quantity,
            quantity_delta=quantity_delta,
            unit=normalize_inventory_unit(payload.get("unit")),
            cost_price=normalize_decimal_text(
                payload.get("cost_price", payload.get("costPrice", "")),
                default="0",
                minimum=Decimal("0"),
            ),
            sale_price=normalize_decimal_text(
                payload.get("sale_price", payload.get("salePrice", payload.get("price", ""))),
                default="0",
                minimum=Decimal("0"),
            ),
            created_at=created_at.isoformat(),
            actor_name=normalize_actor_name(payload.get("actor_name")),
            source=normalize_source(payload.get("source"), default="api"),
            card_id=normalize_text(payload.get("card_id"), default="", limit=128),
            repair_order_number=normalize_text(
                payload.get("repair_order_number"), default="", limit=40
            ),
            repair_order_row_index=normalize_int(
                payload.get("repair_order_row_index"),
                default=-1,
                minimum=-1,
                maximum=REPAIR_ORDER_ROW_INDEX_MAX,
            ),
            related_movement_id=normalize_text(
                payload.get("related_movement_id"), default="", limit=128
            ),
            note=normalize_text(
                payload.get("note"), default="", limit=INVENTORY_MOVEMENT_NOTE_LIMIT
            ),
        )


@dataclass(slots=True)
class ClientProfile:
    id: str
    client_type: ClientType = "person"
    last_name: str = ""
    first_name: str = ""
    middle_name: str = ""
    display_name: str = ""
    phone: str = ""
    phones: list[str] = field(default_factory=list)
    email: str = ""
    emails: list[str] = field(default_factory=list)
    comment: str = ""
    legal_name: str = ""
    short_name: str = ""
    inn: str = ""
    kpp: str = ""
    ogrn: str = ""
    checking_account: str = ""
    bank_name: str = ""
    bik: str = ""
    correspondent_account: str = ""
    legal_address: str = ""
    actual_address: str = ""
    contact_person: str = ""
    contact_position: str = ""
    vehicles: list[ClientVehicle] = field(default_factory=list)
    deleted_vehicle_keys: list[str] = field(default_factory=list)
    created_at: str = ""
    updated_at: str = ""

    def __post_init__(self) -> None:
        self.id = normalize_entity_id(self.id)
        self.client_type = normalize_client_type(self.client_type)
        self.last_name = normalize_text(self.last_name, default="", limit=CLIENT_NAME_LIMIT)
        self.first_name = normalize_text(self.first_name, default="", limit=CLIENT_NAME_LIMIT)
        self.middle_name = normalize_text(self.middle_name, default="", limit=CLIENT_NAME_LIMIT)
        self.display_name = normalize_text(self.display_name, default="", limit=CLIENT_FIELD_LIMIT)
        self.phones = _profile_contacts(
            self.phone, self.phones, normalize_client_phone, normalize_client_phones
        )
        self.phone = self.phones[0] if self.phones else ""
        self.emails = _profile_contacts(
            self.email, self.emails, normalize_client_email, normalize_client_emails
        )
        self.email = self.emails[0] if self.emails else ""
        self.comment = normalize_text(self.comment, default="", limit=CLIENT_NOTE_LIMIT)
        self.legal_name = normalize_text(self.legal_name, default="", limit=CLIENT_FIELD_LIMIT)
        self.short_name = normalize_text(self.short_name, default="", limit=CLIENT_FIELD_LIMIT)
        self.inn = normalize_text(self.inn, default="", limit=CLIENT_FIELD_LIMIT)
        self.kpp = normalize_text(self.kpp, default="", limit=CLIENT_FIELD_LIMIT)
        self.ogrn = normalize_text(self.ogrn, default="", limit=CLIENT_FIELD_LIMIT)
        self.checking_account = normalize_text(
            self.checking_account, default="", limit=CLIENT_FIELD_LIMIT
        )
        self.bank_name = normalize_text(self.bank_name, default="", limit=CLIENT_FIELD_LIMIT)
        self.bik = normalize_text(self.bik, default="", limit=CLIENT_FIELD_LIMIT)
        self.correspondent_account = normalize_text(
            self.correspondent_account, default="", limit=CLIENT_FIELD_LIMIT
        )
        self.legal_address = normalize_text(
            self.legal_address, default="", limit=CLIENT_FIELD_LIMIT
        )
        self.actual_address = normalize_text(
            self.actual_address, default="", limit=CLIENT_FIELD_LIMIT
        )
        self.contact_person = normalize_text(
            self.contact_person, default="", limit=CLIENT_FIELD_LIMIT
        )
        self.contact_position = normalize_text(
            self.contact_position, default="", limit=CLIENT_FIELD_LIMIT
        )
        self.vehicles = normalize_client_vehicles(self.vehicles)
        self.deleted_vehicle_keys = [
            normalize_text(key, default="", limit=256)
            for key in list(self.deleted_vehicle_keys or [])
            if normalize_text(key, default="", limit=256)
        ]
        self.created_at = normalize_text(self.created_at, limit=64) or utc_now_iso()
        self.updated_at = normalize_text(self.updated_at, default=self.created_at, limit=64)

    def full_name(self) -> str:
        parts = [self.last_name, self.first_name, self.middle_name]
        return " ".join(part for part in parts if part).strip()

    def name(self) -> str:
        if self.client_type == "person":
            return self.full_name() or self.display_name or "Без имени"
        return self.short_name or self.legal_name or self.display_name or "Без названия"

    def type_label(self) -> str:
        return {
            "person": "ФЛ",
            "ip": "ИП",
            "ooo": "ООО",
            "company": "ЮЛ",
        }.get(self.client_type, "ФЛ")

    def to_dict(self) -> dict[str, Any]:
        return {
            **self.to_storage_dict(),
            "name": self.name(),
            "full_name": self.full_name(),
            "type_label": self.type_label(),
        }

    def to_storage_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "client_type": self.client_type,
            "last_name": self.last_name,
            "first_name": self.first_name,
            "middle_name": self.middle_name,
            "display_name": self.display_name,
            "phone": self.phone,
            "phones": list(self.phones),
            "email": self.email,
            "emails": list(self.emails),
            "comment": self.comment,
            "legal_name": self.legal_name,
            "short_name": self.short_name,
            "inn": self.inn,
            "kpp": self.kpp,
            "ogrn": self.ogrn,
            "checking_account": self.checking_account,
            "bank_name": self.bank_name,
            "bik": self.bik,
            "correspondent_account": self.correspondent_account,
            "legal_address": self.legal_address,
            "actual_address": self.actual_address,
            "contact_person": self.contact_person,
            "contact_position": self.contact_position,
            "vehicles": [vehicle.to_dict() for vehicle in self.vehicles],
            "deleted_vehicle_keys": list(self.deleted_vehicle_keys),
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }

    @classmethod
    def from_dict(cls, payload: Any) -> ClientProfile:
        if not isinstance(payload, dict):
            raise TypeError("Client payload must be a dictionary.")
        client_type = normalize_client_type(payload.get("client_type", payload.get("type")))
        return cls(
            id=normalize_entity_id(payload.get("id")),
            client_type=client_type,
            last_name=payload.get("last_name", ""),
            first_name=payload.get("first_name", ""),
            middle_name=payload.get("middle_name", ""),
            display_name=payload.get("display_name", payload.get("name", "")),
            phone=payload.get("phone", ""),
            phones=payload.get("phones", []),
            email=payload.get("email", ""),
            emails=payload.get("emails", []),
            comment=payload.get("comment", payload.get("note", "")),
            legal_name=payload.get("legal_name", ""),
            short_name=payload.get("short_name", ""),
            inn=payload.get("inn", ""),
            kpp=payload.get("kpp", ""),
            ogrn=payload.get("ogrn", payload.get("ogrnip", "")),
            checking_account=payload.get("checking_account", payload.get("account", "")),
            bank_name=payload.get("bank_name", payload.get("bank", "")),
            bik=payload.get("bik", ""),
            correspondent_account=payload.get(
                "correspondent_account", payload.get("corr_account", "")
            ),
            legal_address=payload.get("legal_address", ""),
            actual_address=payload.get("actual_address", ""),
            contact_person=payload.get("contact_person", ""),
            contact_position=payload.get("contact_position", ""),
            vehicles=payload.get("vehicles", []),
            deleted_vehicle_keys=payload.get("deleted_vehicle_keys", []),
            created_at=payload.get("created_at", ""),
            updated_at=payload.get("updated_at", ""),
        )


@dataclass(frozen=True, slots=True)
class _TimerReading:
    remaining: int
    ratio: float
    status: Status
    blinking: bool


@dataclass(slots=True)
class Card:
    id: str
    title: str
    description: str
    column: ColumnId
    archived: bool
    created_at: str
    updated_at: str
    deadline_timestamp: str
    deadline_total_seconds: int = DEFAULT_DEADLINE_TOTAL_SECONDS
    timer_state: TimerState = "running"
    notification_updated_at: str = ""
    board_summary: str = ""
    board_summary_updated_at: str = ""
    board_summary_source: str = ""
    board_summary_card_fingerprint: str = ""
    position: int = 0
    vehicle: str = ""
    client_id: str = ""
    client_vehicle_id: str = ""
    vehicle_profile: VehicleProfile = field(default_factory=VehicleProfile)
    repair_order: RepairOrder = field(default_factory=RepairOrder)
    tags: list[CardTag] = field(default_factory=list)
    attachments: list[Attachment] = field(default_factory=list)
    is_unread: bool = False
    seen_by_users: dict[str, str] = field(default_factory=dict)
    ai_autofill_active: bool = False
    ai_autofill_until: str = ""
    ai_autofill_prompt: str = ""
    ai_next_run_at: str = ""
    last_ai_run_at: str = ""
    ai_run_count: int = 0
    last_card_fingerprint: str = ""
    ai_autofill_log: list[dict[str, str]] = field(default_factory=list)

    def __post_init__(self) -> None:
        self.timer_state = normalize_timer_state(self.timer_state, default="running")
        self.board_summary = normalize_text(
            self.board_summary, default="", limit=CARD_BOARD_SUMMARY_LIMIT
        )
        self.board_summary_updated_at = normalize_text(
            self.board_summary_updated_at, default="", limit=64
        )
        board_summary_source = str(self.board_summary_source or "").strip().lower()
        self.board_summary_source = (
            board_summary_source if board_summary_source in VALID_AUDIT_SOURCES else ""
        )
        self.board_summary_card_fingerprint = normalize_text(
            self.board_summary_card_fingerprint, default="", limit=128
        )
        notification_updated_at = (
            parse_datetime(self.notification_updated_at)
            or parse_datetime(self.updated_at)
            or parse_datetime(self.created_at)
            or utc_now()
        )
        self.notification_updated_at = notification_updated_at.isoformat()
        self.client_id = normalize_text(self.client_id, default="", limit=128)
        self.client_vehicle_id = normalize_text(self.client_vehicle_id, default="", limit=128)
        self.tags = normalize_tags(self.tags)
        self.position = normalize_int(
            self.position,
            default=0,
            minimum=0,
            maximum=POSITION_MAX_VALUE,
        )
        self.seen_by_users = normalize_seen_by_users(self.seen_by_users)
        self.ai_autofill_active = normalize_bool(self.ai_autofill_active, default=False)
        self.ai_autofill_until = normalize_text(self.ai_autofill_until, default="", limit=64)
        self.ai_autofill_prompt = normalize_text(self.ai_autofill_prompt, default="", limit=800)
        self.ai_next_run_at = normalize_text(self.ai_next_run_at, default="", limit=64)
        self.last_ai_run_at = normalize_text(self.last_ai_run_at, default="", limit=64)
        self.ai_run_count = normalize_int(
            self.ai_run_count,
            default=0,
            minimum=0,
            maximum=COUNTER_MAX_VALUE,
        )
        self.last_card_fingerprint = normalize_text(
            self.last_card_fingerprint, default="", limit=128
        )
        self.ai_autofill_log = normalize_ai_autofill_log(self.ai_autofill_log)

    def deadline_datetime(self) -> datetime:
        deadline = parse_datetime(self.deadline_timestamp)
        if deadline is None:
            deadline = utc_now() + timedelta(
                seconds=_normalize_positive_seconds(
                    self.deadline_total_seconds, default=DEFAULT_DEADLINE_TOTAL_SECONDS
                )
            )
            self.deadline_timestamp = deadline.isoformat()
        return deadline

    def timer_is_running(self) -> bool:
        return self.timer_state == "running"

    def remaining_seconds(self, reference_time: datetime | None = None) -> int:
        if not self.timer_is_running():
            return 0
        if reference_time is None:
            reference_time = utc_now()
        return max(0, int((self.deadline_datetime() - reference_time).total_seconds()))

    def _timer_reading(self, reference_time: datetime | None) -> _TimerReading:
        if not self.timer_is_running():
            return _TimerReading(0, 1.0, "ok", False)
        remaining = self.remaining_seconds(reference_time)
        if remaining <= 0:
            return _TimerReading(0, 0.0, "expired", True)
        total = _normalize_positive_seconds(
            self.deadline_total_seconds, default=DEFAULT_DEADLINE_TOTAL_SECONDS
        )
        ratio = remaining / total
        status: Status = "ok"
        if ratio <= CRITICAL_THRESHOLD_RATIO:
            status = "critical"
        elif ratio <= WARNING_THRESHOLD_RATIO:
            status = "warning"
        return _TimerReading(remaining, ratio, status, ratio <= BLINK_THRESHOLD_RATIO)

    def remaining_ratio(self, reference_time: datetime | None = None) -> float:
        return self._timer_reading(reference_time).ratio

    def _deadline_progress(self, remaining: int) -> float:
        if not self.timer_is_running():
            return 0.0
        return calculate_deadline_progress_ratio(remaining, self.deadline_total_seconds)

    def deadline_progress_ratio(self, reference_time: datetime | None = None) -> float:
        return self._deadline_progress(self.remaining_seconds(reference_time))

    def deadline_progress_bucket(self, reference_time: datetime | None = None) -> int:
        return calculate_deadline_progress_bucket(self.deadline_progress_ratio(reference_time))

    def deadline_progress_step_percent(self, reference_time: datetime | None = None) -> int:
        return self.deadline_progress_bucket(reference_time) * DEADLINE_HEAT_BUCKET_STEP_PERCENT

    def deadline_heat_color(self, reference_time: datetime | None = None) -> str:
        return deadline_heat_color_for_bucket(self.deadline_progress_bucket(reference_time))

    def deadline_heat_border_color(self, reference_time: datetime | None = None) -> str:
        return deadline_heat_border_color_for_bucket(self.deadline_progress_bucket(reference_time))

    def deadline_heat_ring_color(self, reference_time: datetime | None = None) -> str:
        return deadline_heat_ring_color_for_bucket(self.deadline_progress_bucket(reference_time))

    def deadline_heat_glow_color(self, reference_time: datetime | None = None) -> str:
        return deadline_heat_glow_color_for_bucket(self.deadline_progress_bucket(reference_time))

    def status(self, reference_time: datetime | None = None) -> Status:
        return self._timer_reading(reference_time).status

    def indicator(self, reference_time: datetime | None = None) -> Indicator:
        return indicator_from_status(self.status(reference_time))

    def is_blinking(self, reference_time: datetime | None = None) -> bool:
        return self._timer_reading(reference_time).blinking

    def active_attachments(self) -> list[Attachment]:
        return [attachment for attachment in self.attachments if not attachment.removed]

    def vehicle_display(self) -> str:
        vehicle = self.vehicle.strip()
        if vehicle:
            return vehicle
        profile_display = self.vehicle_profile.display_name().strip()
        if profile_display:
            return profile_display[:CARD_VEHICLE_LIMIT]
        return ""

    def heading(self) -> str:
        vehicle = self.vehicle_display()
        title = self.title.strip()
        if vehicle and title:
            return f"{vehicle} / {title}"
        return title or vehicle or "Без названия"

    def tag_labels(self) -> list[str]:
        return [tag.label for tag in self.tags]

    def tag_items(self) -> list[dict[str, str]]:
        return [tag.to_dict() for tag in self.tags]

    def mark_seen(self, actor_name: str | None, *, seen_at: str | None = None) -> bool:
        normalized_actor = normalize_actor_name(actor_name, default="")
        if not normalized_actor:
            return False
        timestamp = (
            parse_datetime(seen_at)
            or parse_datetime(self.notification_updated_at)
            or parse_datetime(self.updated_at)
            or parse_datetime(self.created_at)
            or utc_now()
        )
        next_seen_at = timestamp.isoformat()
        if self.seen_by_users.get(normalized_actor) == next_seen_at:
            return False
        self.seen_by_users[normalized_actor] = next_seen_at
        return True

    def is_unread_for(self, actor_name: str | None) -> bool:
        if not self.is_unread:
            return False
        normalized_actor = normalize_actor_name(actor_name, default="")
        if not normalized_actor:
            return True
        seen_at = parse_datetime(self.seen_by_users.get(normalized_actor))
        if seen_at is None:
            return True
        created_at = parse_datetime(self.created_at)
        if created_at is None:
            return False
        return seen_at < created_at

    def has_unseen_update_for(self, actor_name: str | None) -> bool:
        normalized_actor = normalize_actor_name(actor_name, default="")
        if not normalized_actor or self.is_unread_for(normalized_actor):
            return False
        seen_at = parse_datetime(self.seen_by_users.get(normalized_actor))
        notification_updated_at = parse_datetime(self.notification_updated_at)
        if seen_at is None or notification_updated_at is None:
            return False
        return seen_at < notification_updated_at

    def board_summary_content_fingerprint(self) -> str:
        payload = {
            "vehicle": self.vehicle,
            "title": self.title,
            "description": self.description,
            "column": self.column,
            "archived": self.archived,
            "deadline_timestamp": self.deadline_timestamp,
            "deadline_total_seconds": self.deadline_total_seconds,
            "tags": self.tag_items(),
            "vehicle_profile": self.vehicle_profile.to_storage_dict(),
            "repair_order": self.repair_order.to_storage_dict(),
            "attachments": [
                {
                    "id": attachment.id,
                    "file_name": attachment.file_name,
                    "removed": attachment.removed,
                }
                for attachment in self.attachments
            ],
        }
        raw = json.dumps(
            _json_safe_value(payload),
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        )
        return hashlib.sha1(raw.encode("utf-8"), usedforsecurity=False).hexdigest()[:24]

    def board_summary_stale(self) -> bool:
        if not self.board_summary:
            return False
        if not self.board_summary_card_fingerprint:
            return True
        return self.board_summary_card_fingerprint != self.board_summary_content_fingerprint()

    def to_dict(
        self,
        reference_time: datetime | None = None,
        *,
        events_count: int = 0,
        include_removed_attachments: bool = False,
        viewer_username: str | None = None,
        compact: bool = False,
    ) -> dict:
        timer = self._timer_reading(reference_time)
        deadline_progress_ratio = self._deadline_progress(timer.remaining)
        deadline_progress_bucket = calculate_deadline_progress_bucket(deadline_progress_ratio)
        color, border, ring, glow = _DEADLINE_PALETTE[deadline_progress_bucket]
        attachments = self.attachments if include_removed_attachments else self.active_attachments()
        vehicle_display = self.vehicle_display()
        normalized_description = " ".join(
            _strip_card_description_formatting(self.description).split()
        )
        description_preview = normalized_description[:480].rstrip()
        if len(normalized_description) > len(description_preview):
            description_preview = description_preview.rstrip(" ,.;:-") + "…"
        payload = {
            "id": self.id,
            "short_id": short_entity_id(self.id, prefix="C"),
            "heading": self.heading(),
            "vehicle": vehicle_display,
            "client_id": self.client_id,
            "client_vehicle_id": self.client_vehicle_id,
            "title": self.title,
            "description": self.description,
            "description_preview": description_preview,
            "board_summary": self.board_summary,
            "board_summary_updated_at": self.board_summary_updated_at,
            "board_summary_source": self.board_summary_source,
            "board_summary_card_fingerprint": self.board_summary_card_fingerprint,
            "board_summary_stale": self.board_summary_stale(),
            "column": self.column,
            "position": self.position,
            "archived": self.archived,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "deadline_timestamp": self.deadline_timestamp,
            "deadline_total_seconds": self.deadline_total_seconds,
            "signal_timestamp": self.deadline_timestamp,
            "timer_state": self.timer_state,
            "timer_active": self.timer_is_running(),
            "remaining_seconds": timer.remaining,
            "remaining_ratio": timer.ratio,
            "remaining_display": format_remaining_seconds(timer.remaining),
            "deadline_progress_ratio": deadline_progress_ratio,
            "deadline_progress_percent": int(round(deadline_progress_ratio * 100)),
            "deadline_progress_bucket": deadline_progress_bucket,
            "deadline_progress_step_percent": deadline_progress_bucket
            * DEADLINE_HEAT_BUCKET_STEP_PERCENT,
            "deadline_heat_color": color,
            "deadline_heat_border_color": border,
            "deadline_heat_ring_color": ring,
            "deadline_heat_glow_color": glow,
            "status": timer.status,
            "indicator": indicator_from_status(timer.status),
            "is_blinking": timer.blinking,
            "tags": self.tag_labels(),
            "tag_items": self.tag_items(),
            "attachment_count": len(self.active_attachments()),
            "events_count": normalize_int(
                events_count,
                default=0,
                minimum=0,
                maximum=COUNTER_MAX_VALUE,
            ),
            "is_unread": self.is_unread_for(viewer_username),
            "has_unseen_update": self.has_unseen_update_for(viewer_username),
            "ai_autofill_active": self.ai_autofill_active,
            "ai_autofill_until": self.ai_autofill_until,
            "ai_autofill_prompt": self.ai_autofill_prompt,
            "ai_next_run_at": self.ai_next_run_at,
            "last_ai_run_at": self.last_ai_run_at,
            "ai_run_count": self.ai_run_count,
            "last_card_fingerprint": self.last_card_fingerprint,
        }
        if compact:
            payload["description_preview"] = _sanitize_card_compact_text(description_preview)
            payload["description"] = payload["description_preview"]
            payload["vehicle_profile_compact"] = self.vehicle_profile.to_compact_dict()
            return payload

        payload.update(
            {
                "vehicle_raw": self.vehicle,
                "vehicle_profile": self.vehicle_profile.to_dict(),
                "vehicle_profile_compact": self.vehicle_profile.to_compact_dict(),
                "repair_order": self.repair_order.to_dict(),
                "attachments": [attachment.to_dict() for attachment in attachments],
                "ai_autofill_log": deepcopy(self.ai_autofill_log),
            }
        )
        return payload

    def to_storage_dict(self) -> dict:
        return {
            "id": self.id,
            "vehicle": self.vehicle,
            "client_id": self.client_id,
            "client_vehicle_id": self.client_vehicle_id,
            "vehicle_profile": self.vehicle_profile.to_storage_dict(),
            "repair_order": self.repair_order.to_storage_dict(),
            "title": self.title,
            "description": self.description,
            "board_summary": self.board_summary,
            "board_summary_updated_at": self.board_summary_updated_at,
            "board_summary_source": self.board_summary_source,
            "board_summary_card_fingerprint": self.board_summary_card_fingerprint,
            "column": self.column,
            "position": self.position,
            "archived": self.archived,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "deadline_timestamp": self.deadline_timestamp,
            "deadline_total_seconds": self.deadline_total_seconds,
            "timer_state": self.timer_state,
            "notification_updated_at": self.notification_updated_at,
            "tags": self.tag_items(),
            "attachments": [attachment.to_dict() for attachment in self.attachments],
            "is_unread": self.is_unread,
            "seen_by_users": dict(self.seen_by_users),
            "ai_autofill_active": self.ai_autofill_active,
            "ai_autofill_until": self.ai_autofill_until,
            "ai_autofill_prompt": self.ai_autofill_prompt,
            "ai_next_run_at": self.ai_next_run_at,
            "last_ai_run_at": self.last_ai_run_at,
            "ai_run_count": self.ai_run_count,
            "last_card_fingerprint": self.last_card_fingerprint,
            "ai_autofill_log": deepcopy(self.ai_autofill_log),
        }

    @classmethod
    def from_dict(
        cls,
        payload: dict,
        *,
        valid_columns: Collection[str] | None = None,
        default_column: str = "inbox",
        fallback_position: int = 0,
        _repair_order: RepairOrder | None = None,
    ) -> Card:
        if not isinstance(payload, dict):
            raise TypeError("Card payload must be a dictionary.")

        created_at = parse_datetime(payload.get("created_at")) or utc_now()
        updated_at = parse_datetime(payload.get("updated_at")) or created_at
        notification_updated_at = (
            parse_datetime(payload.get("notification_updated_at")) or updated_at
        )
        archived = normalize_bool(payload.get("archived"), default=False)
        timer_state = normalize_timer_state(payload.get("timer_state"), default="running")
        deadline_total_seconds = normalize_int(
            payload.get("deadline_total_seconds"),
            default=DEFAULT_DEADLINE_TOTAL_SECONDS,
            minimum=1,
            maximum=MAX_DEADLINE_TOTAL_SECONDS,
        )
        deadline = parse_datetime(payload.get("deadline_timestamp"))
        if deadline is None:
            deadline = created_at + timedelta(seconds=deadline_total_seconds)

        attachments_payload = payload.get("attachments", [])
        attachments: list[Attachment] = []
        if isinstance(attachments_payload, list):
            for item in attachments_payload:
                try:
                    attachments.append(Attachment.from_dict(item))
                except (OverflowError, TypeError, ValueError):
                    continue

        vehicle = normalize_text(payload.get("vehicle"), default="", limit=CARD_VEHICLE_LIMIT)
        vehicle_profile = VehicleProfile.from_dict(payload.get("vehicle_profile"))
        repair_order = (
            _repair_order
            if _repair_order is not None
            else RepairOrder.from_dict(payload.get("repair_order"))
        )
        profile_display = build_vehicle_display(
            vehicle_profile.make_display,
            vehicle_profile.model_display,
            vehicle_profile.production_year,
        )
        title = normalize_text(payload.get("title"), default="Без названия", limit=CARD_TITLE_LIMIT)
        if "vehicle" not in payload and not vehicle:
            vehicle, title = split_legacy_card_title(title)
        if not vehicle and profile_display:
            vehicle = normalize_text(profile_display, default="", limit=CARD_VEHICLE_LIMIT)

        return cls(
            id=normalize_entity_id(payload.get("id")),
            title=title,
            description=_normalize_card_description(payload.get("description")),
            board_summary=normalize_text(
                payload.get("board_summary"), default="", limit=CARD_BOARD_SUMMARY_LIMIT
            ),
            board_summary_updated_at=normalize_text(
                payload.get("board_summary_updated_at"), default="", limit=64
            ),
            board_summary_source=normalize_text(
                payload.get("board_summary_source"), default="", limit=24
            ),
            board_summary_card_fingerprint=normalize_text(
                payload.get("board_summary_card_fingerprint"), default="", limit=128
            ),
            column=normalize_column(
                payload.get("column"), valid_columns=valid_columns, default=default_column
            ),
            position=normalize_int(
                payload.get("position"),
                default=fallback_position,
                minimum=0,
                maximum=POSITION_MAX_VALUE,
            ),
            archived=archived,
            created_at=created_at.isoformat(),
            updated_at=updated_at.isoformat(),
            deadline_timestamp=deadline.isoformat(),
            deadline_total_seconds=deadline_total_seconds,
            timer_state=timer_state,
            notification_updated_at=notification_updated_at.isoformat(),
            vehicle=vehicle,
            client_id=normalize_text(payload.get("client_id"), default="", limit=128),
            client_vehicle_id=normalize_text(
                payload.get("client_vehicle_id"), default="", limit=128
            ),
            vehicle_profile=vehicle_profile,
            repair_order=repair_order,
            tags=normalize_tags(payload.get("tag_items", payload.get("tags"))),
            attachments=attachments,
            is_unread=normalize_bool(payload.get("is_unread"), default=False),
            seen_by_users=normalize_seen_by_users(payload.get("seen_by_users")),
            ai_autofill_active=normalize_bool(payload.get("ai_autofill_active"), default=False),
            ai_autofill_until=normalize_text(
                payload.get("ai_autofill_until"), default="", limit=64
            ),
            ai_autofill_prompt=normalize_text(
                payload.get("ai_autofill_prompt"), default="", limit=800
            ),
            ai_next_run_at=normalize_text(payload.get("ai_next_run_at"), default="", limit=64),
            last_ai_run_at=normalize_text(payload.get("last_ai_run_at"), default="", limit=64),
            ai_run_count=normalize_int(
                payload.get("ai_run_count"),
                default=0,
                minimum=0,
                maximum=COUNTER_MAX_VALUE,
            ),
            last_card_fingerprint=normalize_text(
                payload.get("last_card_fingerprint"), default="", limit=128
            ),
            ai_autofill_log=normalize_ai_autofill_log(payload.get("ai_autofill_log")),
        )
