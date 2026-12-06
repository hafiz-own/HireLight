"""Preferences and contact: what the user types, so it needs no confirmation (PV-3, PV-10)."""

from typing import Any

from langgraph.store.base import BaseStore

from hirelight.components.vault.store import resolve_store
from hirelight.contracts import Contact, Preferences
from hirelight.storage import get_contact, put_contact, put_preferences
from hirelight.storage import get_preferences as stored_preferences


def get_preferences(*, user_id: str = "default", store: BaseStore | None = None) -> Preferences:
    """The stored preferences, or the defaults when none are stored yet."""
    return stored_preferences(resolve_store(store), user_id) or Preferences()


def city_default(*, user_id: str = "default", store: BaseStore | None = None) -> str | None:
    """The contact's city while no cities are set: the default the PRD asks for (PV-10)."""
    store = resolve_store(store)
    contact = get_contact(store, user_id)
    if get_preferences(user_id=user_id, store=store).cities or contact is None:
        return None
    return contact.city


def set_preferences(
    *, user_id: str = "default", store: BaseStore | None = None, **changes: Any
) -> Preferences:
    """Change the given fields (lists replace) and return the result.

    While no cities are set and none are given, the contact's city is saved as the default.
    Raises `pydantic.ValidationError` for invalid values; nothing is stored then.
    """
    store = resolve_store(store)
    current = get_preferences(user_id=user_id, store=store)
    default_city = city_default(user_id=user_id, store=store)
    if "cities" not in changes and default_city:
        changes["cities"] = [default_city]
    updated = Preferences.model_validate({**current.model_dump(), **changes})
    put_preferences(store, updated, user_id)
    return updated


def set_contact(
    *,
    user_id: str = "default",
    store: BaseStore | None = None,
    links: dict[str, str | None] | None = None,
    **changes: str | None,
) -> Contact:
    """Change the contact the user typed; an empty link value removes that link.

    The user's typing overwrites (PV-3); a CV never does (`propose_contact`). With no
    contact stored, `name` is required (`ValueError`).
    """
    store = resolve_store(store)
    current = get_contact(store, user_id)
    if current is None and not changes.get("name"):
        raise ValueError("no contact stored yet: give a name")
    data = current.model_dump() if current else {"name": changes["name"], "links": {}}
    data.update({key: value for key, value in changes.items() if value is not None})
    for key, url in (links or {}).items():
        if url:
            data["links"][key.strip().lower()] = url
        else:
            data["links"].pop(key.strip().lower(), None)
    contact = Contact.model_validate(data)
    put_contact(store, contact, user_id)
    return contact
