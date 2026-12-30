"""Detached mutation inputs; JsonStore still owns locking, CAS and persistence."""

from copy import copy, deepcopy

from .bundle_copy import detach


class DraftCards(list):
    def __init__(self, values, source):
        super().__init__(values)
        self.shared_positions = {}
        for index, item in enumerate(source):
            self.shared_positions.setdefault(id(item), index)


class DraftEvents(list):
    """New audit details stay in memory until all domain validation completes."""


class BundleDraft(dict):
    def __init__(self, source: dict, *, domains=(), card_id=None, client_id=None, signature=None):
        super().__init__(
            (name, list(value) if isinstance(value, list) else detach(value, {}))
            for name, value in source.items()
        )
        self.source = source
        self.signature = signature
        for name in domains:
            # Non-list domains, including settings, are already detached.
            if isinstance(source[name], list):
                self[name] = detach(source[name], {})
        if card_id is not None:
            selected = {str(card_id)}
            if "cards" not in domains:
                self["cards"] = [
                    deepcopy(card) if card.id in selected else card for card in source["cards"]
                ]
            linked_ids = {card.client_id for card in self["cards"] if card.id in selected}
        else:
            linked_ids = set()
        if client_id is not None:
            linked_ids.add(str(client_id))
        if linked_ids and "clients" not in domains:
            self["clients"] = [
                deepcopy(client) if client.id in linked_ids else client
                for client in source["clients"]
            ]
        self["cards"] = DraftCards(self["cards"], source["cards"])
        self["events"] = DraftEvents(self["events"])


def detach_card(cards: list, card):
    """Copy a neighbour before changing only its ordering/numbering fields."""
    if not isinstance(cards, DraftCards):
        return card
    index = cards.shared_positions.get(id(card))
    if index is None:
        return card
    # A move normally changes position fields without rearranging the list.
    # A modified draft still needs an identity lookup, never equality.
    if index >= len(cards) or cards[index] is not card:
        index = next((i for i, item in enumerate(cards) if item is card), None)
        if index is None:
            return card
    detached = copy(card)
    cards[index] = detached
    return detached
