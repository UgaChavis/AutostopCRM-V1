"""Client matching and ranking helpers shared by the client service."""

from __future__ import annotations

import re
from functools import lru_cache
from typing import Any

from ..models import Card, ClientProfile, normalize_text
from ..performance import measure_timing

_NON_DIGITS = re.compile(r"\D+")
_SINGLE_PHONE = re.compile(r"[\d\s()+-]+")
_PHONE_FRAGMENT = re.compile(r"\d[\d\s()+-]{7,}\d")
_COMPACT_VALUE = re.compile(r"[\W_]+")
_PHONE_PATTERN = re.compile(
    r"(?:\+7|8)\s*(?:\(\s*\d{3}\s*\)|\d{3})\s*[\- ]?\s*\d{3}\s*[\- ]?\s*\d{2}\s*[\- ]?\s*\d{2}"
)


@lru_cache(maxsize=128)
def _prepared_search_variant(variant: str) -> tuple[tuple[str, ...] | None, str]:
    parts = tuple(variant.split())
    # A single unchanged term is already covered by the substring match.
    return (None if parts == (variant,) else parts), re.sub(r"[\W_]+", "", variant)


@lru_cache(maxsize=128)
def _required_search_terms(variant: str) -> tuple[str, tuple[str, ...]]:
    # A compact, reordered or partial match still needs every alphanumeric
    # run. Try the longest first so most candidates fail immediately.
    runs = dict.fromkeys(_COMPACT_VALUE.split(variant))
    longest, *others = sorted(runs, key=len, reverse=True)
    return longest, tuple(others)


def _contains_search_terms(text: str, terms: tuple[str, ...]) -> bool:
    for term in terms:
        if term not in text:
            return False
    return True


class CardServiceClientSearchMixin:
    def _client_vehicle_search_fields(self, client: ClientProfile) -> list[str]:
        fields = []
        for vehicle in client.vehicles:
            fields.extend(
                (
                    vehicle.vehicle,
                    vehicle.brand,
                    vehicle.model,
                    self._client_vehicle_search_vin(vehicle.vin),
                    vehicle.license_plate,
                    vehicle.year,
                    vehicle.body_number,
                    vehicle.chassis_number,
                    vehicle.engine_code,
                    vehicle.engine_model,
                    vehicle.gearbox_model,
                    vehicle.drivetrain,
                )
            )
        return fields

    def _client_match_keys(
        self,
        client: ClientProfile,
        *,
        names: tuple[str, str] | None = None,
        vehicle_fields: list[str] | None = None,
        normalized_fields: dict[str, str] | None = None,
        digits_by_value: dict[str, str] | None = None,
    ) -> set[str]:
        values = {
            *(names or (client.name(), client.full_name())),
            client.display_name,
            client.phone,
            client.email,
            *client.emails,
            client.inn,
            client.contact_person,
            *client.phones,
        }
        values.update(
            vehicle_fields
            if vehicle_fields is not None
            else self._client_vehicle_search_fields(client)
        )
        keys: set[str] = set()
        for value in values:
            if not value:
                continue
            normalized = normalized_fields.get(value) if normalized_fields is not None else None
            if normalized is None:
                normalized = self._normalize_search_text(value)
            if normalized:
                keys.add(normalized)
            digits = digits_by_value[value] if digits_by_value is not None else None
            if digits is None or len(digits) >= 7:
                keys.update(self._phone_match_keys(value, digits=digits))
        return keys

    def _client_search_numbers(
        self,
        client: ClientProfile,
        names: tuple[str, str],
        vehicle_fields: list[str],
        digits_by_value: dict[str, str],
    ) -> tuple[str, set[str]]:
        profile_fields = (
            *names,
            client.display_name,
            client.inn,
            client.ogrn,
            client.contact_person,
        )
        parts = [digits_by_value[v] for v in profile_fields]
        # Only the profile and phones can produce a direct match. Vehicle
        # numbers are searchable but must never earn the direct phone score.
        direct = set(parts)
        for phone in [client.phone, *client.phones]:
            digits = digits_by_value[phone]
            direct.add(digits)
            if len(digits) < 7:
                continue
            parts.append(digits)
            if len(digits) >= 10:
                last_ten = digits[-10:]
                parts.extend([last_ten, "7" + last_ten, "8" + last_ten])
        parts.extend(digits_by_value[v] for v in vehicle_fields)

        digits_values: set[str] = set()
        for digits in direct:
            if len(digits) < 3:
                continue
            digits_values.add(digits)
            if len(digits) >= 4 and digits[0] in "78":
                digits_values.add(digits[1:])
            if len(digits) >= 10:
                last_ten = digits[-10:]
                digits_values.update({last_ten, "7" + last_ten, "8" + last_ten})
        # Spaces prevent a match across adjacent fields.
        return " ".join(parts), digits_values

    def _card_client_values(self, card: Card) -> set[str]:
        values = [
            card.vehicle_profile.customer_name,
            card.vehicle_profile.customer_phone,
            *list(card.vehicle_profile.customer_phones or []),
            card.repair_order.client,
            card.repair_order.phone,
        ]
        normalized_values: set[str] = set()
        seen_strings: set[str] = set()
        for value in values:
            if not value:
                continue
            if type(value) is str:
                if value in seen_strings:
                    continue
                seen_strings.add(value)
            normalized = self._normalize_search_text(value)
            if normalized:
                normalized_values.add(normalized)
            normalized_values.update(self._phone_match_keys(value))
        return normalized_values

    def _phone_match_keys(self, value: Any, *, digits: str | None = None) -> set[str]:
        text = str(value or "")
        # A substring cannot contain more digits than the entire field.
        if digits is None:
            digits = _NON_DIGITS.sub("", text)
        if len(digits) < 7:
            return set()
        candidates = {digits}
        # A single run of phone characters with at most eleven digits
        # can only yield the same digits from either extraction pattern.
        if len(digits) > 11 or not _SINGLE_PHONE.fullmatch(text):
            for pattern in (_PHONE_PATTERN, _PHONE_FRAGMENT):
                candidates.update(_NON_DIGITS.sub("", part) for part in pattern.findall(text))
        keys: set[str] = set()
        for digits in candidates:
            if len(digits) < 7:
                continue
            keys.add(digits)
            if len(digits) >= 10:
                last_ten = digits[-10:]
                keys.update((last_ten, "7" + last_ten, "8" + last_ten))
        return keys

    def _phone_search_variants(self, value: Any) -> set[str]:
        return self._phone_variants_for_digits(_NON_DIGITS.sub("", str(value or "")))

    def _phone_variants_for_digits(self, digits: str) -> set[str]:
        if len(digits) < 3:
            return set()
        variants = {digits}
        if len(digits) >= 4 and digits[0] in "78":
            variants.add(digits[1:])
        if len(digits) >= 10:
            last_ten = digits[-10:]
            variants.add(last_ten)
            if len(last_ten) >= 4 and last_ten[0] in "78":
                variants.add(last_ten[1:])
        return {variant for variant in variants if len(variant) >= 3}

    def _client_search_index_key(self, client: ClientProfile) -> tuple[Any, ...]:
        vehicle_keys = tuple(
            (
                vehicle.vehicle,
                vehicle.brand,
                vehicle.model,
                vehicle.vin,
                vehicle.license_plate,
                vehicle.year,
                vehicle.body_number,
                vehicle.chassis_number,
                vehicle.engine_code,
                vehicle.engine_model,
                vehicle.gearbox_model,
                vehicle.drivetrain,
            )
            for vehicle in client.vehicles
        )
        # Recency is read from the current model at ranking time. A comment-only
        # update changes that timestamp, but none of the normalized search terms.
        return (
            client.id,
            client.client_type,
            client.last_name,
            client.first_name,
            client.middle_name,
            client.display_name,
            client.short_name,
            client.legal_name,
            client.phone,
            tuple(client.phones),
            client.email,
            tuple(client.emails),
            client.inn,
            client.ogrn,
            client.contact_person,
            vehicle_keys,
        )

    def _client_search_index_for(
        self,
        clients: list[ClientProfile],
        *,
        signature: tuple[tuple[Any, ...], ...] | None = None,
    ) -> dict[str, dict[str, Any]]:
        if signature is None:
            signature = tuple(self._client_search_index_key(client) for client in clients)
        cached = self._client_search_index_cache
        if cached is not None and cached[0] == signature:
            return cached[1]

        # The last key for an ID describes its entry in the previous index.
        previous_keys = {key[0]: key for key in cached[0]} if cached is not None else {}
        index: dict[str, dict[str, Any]] = {}
        for client, key in zip(clients, signature, strict=True):
            if cached is not None and previous_keys.get(client.id) == key:
                index[client.id] = cached[1][client.id]
                continue
            names = (client.name(), client.full_name())
            fields = [
                *names,
                client.display_name,
                client.phone,
                " ".join(client.phones),
                client.email,
                " ".join(client.emails),
                client.inn,
                client.ogrn,
                client.contact_person,
            ]
            vehicle_fields = self._client_vehicle_search_fields(client)
            # Repeated values contribute to ranking, but only need normalizing once.
            normalized_fields = {
                value: self._normalize_search_text(value)
                for value in dict.fromkeys((*fields, *vehicle_fields))
                if value
            }
            searchable = [normalized_fields[value] for value in fields if value]
            vehicle_searchable = [normalized_fields[value] for value in vehicle_fields if value]
            compact_searchable = [
                _COMPACT_VALUE.sub("", value) for value in normalized_fields.values() if value
            ]
            # Reuse extracted digits only within this profile. Keep repeated
            # fields in their original order for scoring and boundaries.
            digits_by_value = {
                v: _NON_DIGITS.sub("", str(v)) if v else ""
                for v in dict.fromkeys((*fields, *vehicle_fields, *client.phones, *client.emails))
            }
            phone_variants: set[str] = set()
            for phone in {client.phone, *client.phones}:
                phone_variants.update(self._phone_variants_for_digits(digits_by_value[phone]))
            digits_blob, direct_digits = self._client_search_numbers(
                client, names, vehicle_fields, digits_by_value
            )
            index[client.id] = {
                "searchable": searchable,
                "searchable_counts": self._search_value_counts(searchable),
                "vehicle_searchable": vehicle_searchable,
                "vehicle_searchable_counts": self._search_value_counts(vehicle_searchable),
                "compact_searchable_text": " ".join(dict.fromkeys(compact_searchable)),
                "digits_blob": digits_blob,
                "direct_digit_values": direct_digits,
                "match_keys": self._client_match_keys(
                    client,
                    names=names,
                    vehicle_fields=vehicle_fields,
                    normalized_fields=normalized_fields,
                    digits_by_value=digits_by_value,
                ),
                "phone_variants": phone_variants,
                "phone_digits": " ".join(digits_by_value[phone] for phone in client.phones),
            }

        self._client_search_index_cache = (signature, index)
        return index

    def _search_value_counts(self, values: list[str]) -> dict[str, int]:
        counts: dict[str, int] = {}
        for value in values:
            counts[value] = counts.get(value, 0) + 1
        return counts

    def _client_vehicle_search_vin(self, value: Any) -> str:
        raw = normalize_text(value, default="", limit=160).upper()
        if not raw:
            return ""
        compact = re.sub(r"[^A-Z0-9]+", "", raw)
        if len(compact) < 6:
            return ""
        if len(set(compact)) <= 1:
            return ""
        return raw

    @measure_timing("client_search_rank")
    def _rank_client_matches(
        self,
        clients: list[ClientProfile],
        query: str,
        cards: list[Card] | None = None,
        *,
        client_search_index: dict[str, dict[str, Any]] | None = None,
        related_fields_by_client_id: dict[str, list[str]] | None = None,
        related_search_index_by_client_id: dict[str, dict[str, Any]] | None = None,
    ) -> list[tuple[int, ClientProfile]]:
        query = normalize_text(query, default="", limit=500)
        if not query:
            return [(1, client) for client in self._ordered_clients(clients)]
        query_variants = self._search_text_variants(query)
        query_digits = re.sub(r"\D+", "", query)
        query_phone_variants = self._phone_search_variants(query)
        phone_like_query = bool(query_digits) and not any(
            character.isalpha() for character in query
        )
        client_signature = (
            tuple(self._client_search_index_key(client) for client in clients)
            if client_search_index is None or related_fields_by_client_id is None
            else None
        )
        if client_search_index is None:
            client_search_index = self._client_search_index_for(clients, signature=client_signature)
        if related_fields_by_client_id is None:
            related_fields_by_client_id = (
                self._client_related_vehicle_fields_index_for(
                    clients, cards, client_signature=client_signature
                )
                if cards
                else {}
            )
        if related_search_index_by_client_id is None:
            related_search_index_by_client_id = self._client_related_search_index(
                related_fields_by_client_id
            )

        if phone_like_query:
            return self._rank_client_matches_phone_like(
                clients,
                query_digits=query_digits,
                query_phone_variants=query_phone_variants,
                client_search_index=client_search_index,
                related_search_index_by_client_id=related_search_index_by_client_id,
                query_variants=query_variants,
            )

        return self._rank_client_matches_text(
            clients,
            query_variants=query_variants,
            query_digits=query_digits,
            query_phone_variants=query_phone_variants,
            client_search_index=client_search_index,
            related_search_index_by_client_id=related_search_index_by_client_id,
        )

    def _rank_client_matches_phone_like(
        self,
        clients: list[ClientProfile],
        *,
        query_digits: str,
        query_phone_variants: set[str],
        client_search_index: dict[str, dict[str, Any]],
        related_search_index_by_client_id: dict[str, dict[str, Any]],
        query_variants: list[str],
    ) -> list[tuple[int, ClientProfile]]:
        ranked: list[tuple[int, ClientProfile]] = []
        for client in clients:
            score = self._score_client_phone_like_match(
                client,
                query_digits=query_digits,
                query_phone_variants=query_phone_variants,
                client_search_index=client_search_index,
                related_search_index_by_client_id=related_search_index_by_client_id,
                query_variants=query_variants,
            )
            if score > 0:
                ranked.append((score, client))
        ranked.sort(key=lambda item: (item[0], item[1].updated_at, item[1].name()), reverse=True)
        return ranked

    def _score_client_phone_like_match(
        self,
        client: ClientProfile,
        *,
        query_digits: str,
        query_phone_variants: set[str],
        client_search_index: dict[str, dict[str, Any]],
        related_search_index_by_client_id: dict[str, dict[str, Any]],
        query_variants: list[str],
    ) -> int:
        score = 0
        indexed = client_search_index.get(client.id, {})
        digits_blob = indexed.get("digits_blob", "")
        direct_digit_values = indexed.get("direct_digit_values")
        if direct_digit_values:
            if query_digits in direct_digit_values:
                score += 1000
            else:
                for value in direct_digit_values:
                    if query_digits in value or value in query_digits:
                        score += 200
                        break
            if not query_phone_variants.isdisjoint(direct_digit_values):
                score += 1000
        if digits_blob and query_digits in digits_blob:
            score += 10
        score += self._score_client_related_search_fields(
            related_search_index_by_client_id.get(client.id),
            query_variants=query_variants,
            query_digits=query_digits,
            query_phone_variants=query_phone_variants,
        )
        return score

    def _rank_client_matches_text(
        self,
        clients: list[ClientProfile],
        *,
        query_variants: list[str],
        query_digits: str,
        query_phone_variants: set[str],
        client_search_index: dict[str, dict[str, Any]],
        related_search_index_by_client_id: dict[str, dict[str, Any]],
    ) -> list[tuple[int, ClientProfile]]:
        # The required terms depend only on the query. Most profiles
        # miss some, but their phone numbers and related cards can still match.
        terms = [(v, *_required_search_terms(v)) for v in query_variants if v]
        ranked: list[tuple[int, ClientProfile]] = []
        for client in clients:
            indexed = client_search_index.get(client.id)
            score = (
                self._score_client_text_match(indexed, terms, query_digits, query_phone_variants)
                if indexed
                else 0
            )
            if related := related_search_index_by_client_id.get(client.id):
                score += self._score_client_related_search_fields(
                    related,
                    query_variants=query_variants,
                    query_digits=query_digits,
                    query_phone_variants=query_phone_variants,
                )
            if score > 0:
                ranked.append((score, client))
        ranked.sort(key=lambda item: (item[0], item[1].updated_at, item[1].name()), reverse=True)
        return ranked

    def _score_client_text_match(
        self,
        indexed: dict[str, Any],
        terms: list[tuple[str, str, tuple[str, ...]]],
        query_digits: str,
        query_phone_variants: set[str],
    ) -> int:
        compact_text = indexed.get("compact_searchable_text", "")
        score = 0
        for variant, required, others in terms:
            if required not in compact_text or (
                others and not _contains_search_terms(compact_text, others)
            ):
                continue
            score += self._score_client_text_variant(
                variant,
                searchable=indexed.get("searchable", []),
                vehicle_searchable=indexed.get("vehicle_searchable", []),
                compact_searchable_text=compact_text,
                searchable_counts=indexed.get("searchable_counts"),
                vehicle_searchable_counts=indexed.get("vehicle_searchable_counts"),
            )
        if len(query_digits) >= 4 and query_digits in indexed.get("phone_digits", ""):
            score += 10
        if query_phone_variants:
            if not query_phone_variants.isdisjoint(indexed.get("match_keys", ())):
                return score + 10
            for phone in indexed.get("phone_variants", ()):
                for fragment in query_phone_variants:
                    if fragment in phone or phone in fragment:
                        return score + 10
        return score

    def _score_client_text_variant(
        self,
        variant: str,
        *,
        searchable: list[str],
        vehicle_searchable: list[str],
        compact_searchable_text: str,
        searchable_counts: dict[str, int] | None = None,
        vehicle_searchable_counts: dict[str, int] | None = None,
    ) -> int:
        score = 0
        parts, compact_variant = _prepared_search_variant(variant)
        searchable_values = (
            searchable_counts.items()
            if searchable_counts is not None
            else ((value, 1) for value in searchable)
        )
        for value, count in searchable_values:
            if value == variant:
                score += 8 * count
            elif variant in value:
                score += 4 * count
            elif parts is not None and all(part in value for part in parts):
                score += 2 * count
        vehicle_values = (
            vehicle_searchable_counts.items()
            if vehicle_searchable_counts is not None
            else ((value, 1) for value in vehicle_searchable)
        )
        for value, count in vehicle_values:
            if value == variant:
                score += 7 * count
            elif variant in value:
                score += 5 * count
            elif parts is not None and all(part in value for part in parts):
                score += 3 * count
        if compact_variant and compact_variant in compact_searchable_text:
            score += 5
        return score
