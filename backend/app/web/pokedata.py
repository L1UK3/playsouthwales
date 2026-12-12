import logging
from typing import Any

import httpx
from pydantic import BaseModel, Field

from app.config import get_settings
from app.dependencies import supabase

logger = logging.getLogger(__name__)

API_URL: str = "https://pokedata.ovh/events/api/"
COORDS: dict[str, Any] = {
    "latitude": 51.7576404113981,
    "longitude": -3.5224914550781254,
    "radius": 50,
    "unit": "km",
}
COORDS_TO_STRING: str = (
    f"_latitude/{COORDS['latitude']}/_longitude/{COORDS['longitude']}"
    f"/_radius/{COORDS['radius']}/_unit/{COORDS['unit']}"
)
EVENT_TYPE_MAP: dict[str, str] = {
    "League Challenge": "CHALLENGE",
    "League Cup": "CUP",
    "Pre Release": "PRE-RELEASE",
}
GAME_MAP: dict[str, str] = {"tcg": "TCG", "vg": "VGC", "go": "GO"}
URLS: list[str] = [
    f"{API_URL}_tcg/cups/challenges/pre/{COORDS_TO_STRING}",
    f"{API_URL}_vg/cups/challenges/{COORDS_TO_STRING}",
    f"{API_URL}_go/cups/challenges/{COORDS_TO_STRING}",
]


class PokedataEvent(BaseModel):
    guid: str
    name: str
    date: str
    time: str = Field(alias="time")
    league: str
    type: str
    product: str = "tcg"
    shop: str | None = None
    street_address: str | None = None
    city: str | None = None
    state: str | None = None
    pokemon_url: str | None = None
    cost: str = ""
    event_website: str = Field(default="", alias="Event_website")
    third_party_registration_website: str = Field(
        default="", alias="Third_party_registration_website"
    )


async def fetch_pokedata_events(
    url: str, *, max_retries: int = 3, retry_delay: float = 2.0
) -> list[dict[str, Any]]:
    """Retrieve event data from the Pokédata API."""
    import asyncio

    async with httpx.AsyncClient() as client:
        for attempt in range(1, max_retries + 1):
            try:
                logger.info(
                    "Fetching pokedata events (attempt %d/%d)",
                    attempt,
                    max_retries,
                )
                response = await client.get(url, timeout=15.0)
                response.raise_for_status()
                payload = response.json()
                if isinstance(payload, dict):
                    events = payload.get("events", [])
                    if isinstance(events, list):
                        return events
                    logger.warning(
                        "Unexpected pokedata events payload type: %s",
                        type(events).__name__,
                    )
                    return []
                if isinstance(payload, list):
                    return payload
                logger.warning(
                    "Unexpected pokedata response payload type: %s",
                    type(payload).__name__,
                )
                return []
            except Exception as exc:
                logger.warning(
                    "Attempt %d/%d failed while fetching pokedata events: %s",
                    attempt,
                    max_retries,
                    type(exc).__name__,
                )
                if attempt == max_retries:
                    logger.error(
                        "Error fetching pokedata events after %d attempts: %s",
                        max_retries,
                        type(exc).__name__,
                    )
                    break
                await asyncio.sleep(retry_delay)

    return []


def clean_text(text: str | None, max_length: int | None = None) -> str:
    if not text:
        return ""

    replacements = {
        "Pok\ufffdmon": "Pok\xe9mon",
        "Pok\u01e3mon": "Pok\xe9mon",
        "Pok\u01f8mon": "Pok\xe9mon",
        "\ufffd": "\xa3",
    }
    for bad_value, clean_value in replacements.items():
        text = text.replace(bad_value, clean_value)

    text = " ".join(text.split()).strip()

    if max_length and len(text) > max_length:
        text = text[:max_length].rstrip()

    return text


def _load_db_ids(table_name: str, id_field: str = "id") -> set[str]:
    rows = supabase.table(table_name).select(id_field).execute().data or []
    return {str(row[id_field]) for row in rows}


def _build_event_record(event: PokedataEvent, league_id: int) -> dict[str, Any]:
    ticket_link = (
        event.third_party_registration_website.strip()
        if event.third_party_registration_website
        else None
    )
    raw_event_type = event.type.strip() if event.type else ""

    return {
        "id": event.guid,
        "name": clean_text(event.name),
        "date": clean_text(event.date, max_length=50),
        "startTime": clean_text(event.time, max_length=50)
        if event.time
        else None,
        "leagueId": league_id,
        "ticketLink": ticket_link,
        "eventType": clean_text(
            EVENT_TYPE_MAP.get(raw_event_type, raw_event_type), max_length=50
        ),
        "game": GAME_MAP.get(event.product.lower(), "TCG")[:20],
        "description": None,
        "entryFee": clean_text(event.cost, max_length=100)
        if event.cost
        else None,
        "excludedDates": None,
    }


async def sync_pokedata() -> dict[str, Any]:
    """Synchronize event data from Pokédata with the Supabase database."""

    all_raw_events = []
    for url in URLS:
        raw_events = await fetch_pokedata_events(url)
        all_raw_events.extend(raw_events)

    if not all_raw_events:
        logger.warning("No events fetched from pokedata.ovh")
        return {"inserted": 0, "skipped_existing": 0, "skipped_no_league": 0}

    try:
        existing_league_ids = {
            int(row_id) for row_id in _load_db_ids("leagues")
        }
    except Exception as exc:
        logger.error("Failed to fetch leagues for sync verification: %s", exc)
        return {"error": f"Failed to fetch leagues: {exc}"}

    try:
        existing_event_ids = _load_db_ids("events")
    except Exception as exc:
        logger.error("Failed to fetch existing events: %s", exc)
        return {"error": f"Failed to fetch existing events: {exc}"}

    inserted_count = 0
    skipped_existing_count = 0
    skipped_no_league_count = 0

    events_to_insert = []

    for raw in all_raw_events:
        try:
            pokedata_event = PokedataEvent.model_validate(raw)
        except Exception as err:
            logger.warning("Validation error parsing pokedata event: %s", err)
            continue

        guid = pokedata_event.guid

        if guid in existing_event_ids:
            skipped_existing_count += 1
            continue

        try:
            league_id = int(pokedata_event.league)
        except ValueError:
            logger.warning(
                "Invalid league ID: %s for event %s",
                pokedata_event.league,
                guid,
            )
            skipped_no_league_count += 1
            continue

        if league_id not in existing_league_ids:
            skipped_no_league_count += 1
            continue

        events_to_insert.append(_build_event_record(pokedata_event, league_id))
        existing_event_ids.add(guid)

    if events_to_insert:
        try:
            chunk_size = 50
            for i in range(0, len(events_to_insert), chunk_size):
                chunk = events_to_insert[i : i + chunk_size]
                supabase.table("events").insert(chunk).execute()
                inserted_count += len(chunk)
        except Exception as e:
            logger.error("Failed to batch insert events: %s", e)
            return {
                "error": f"Database insert failed: {e}",
                "inserted": inserted_count,
            }

    if skipped_no_league_count > 0:
        logger.warning(
            "Pokedata sync: Skipped %d events because their official "
            "League IDs do not exist in the leagues database "
            "table. Please update the League ID in the Admin dashboard "
            "to match the official League ID to enable "
            "syncing for that store.",
            skipped_no_league_count,
        )

    return {
        "inserted": inserted_count,
        "skipped_existing": skipped_existing_count,
        "skipped_no_league": skipped_no_league_count,
    }


CP_BATCH_SIZE = 20
CP_TIMEOUT = httpx.Timeout(90.0, connect=15.0)


async def _fetch_cp_batch(
    client: httpx.AsyncClient,
    year: int,
    payload: dict[str, Any],
    *,
    max_retries: int = 3,
    retry_delay: float = 3.0,
) -> list[dict[str, Any]]:
    """POST one batch of players to Pokédata, retrying on failure."""
    import asyncio

    for attempt in range(1, max_retries + 1):
        try:
            response = await client.post(
                f"https://pokedata.ovh/{year}/api/",
                json=payload,
                timeout=CP_TIMEOUT,
            )
            response.raise_for_status()
            data = response.json()
        except Exception as e:
            logger.warning(
                "CP fetch attempt %d/%d failed: %s %r",
                attempt,
                max_retries,
                type(e).__name__,
                e,
            )
        else:
            if isinstance(data, list):
                return data
            logger.error(
                "Unexpected CP response type %s: %.200s",
                type(data).__name__,
                data,
            )
            return []
        if attempt < max_retries:
            await asyncio.sleep(retry_delay * attempt)
    logger.error("Failed to fetch CP batch after %d attempts", max_retries)
    return []


async def get_cp(year: int = 2027) -> None:
    """Fetch Welsh player CP from Pokédata and update Supabase."""
    settings = get_settings()

    players = (
        supabase.table("welsh_players").select("name").execute().data or []
    )
    if not players:
        return

    results: list[dict[str, Any]] = []
    async with httpx.AsyncClient() as client:
        for start in range(0, len(players), CP_BATCH_SIZE):
            batch = players[start : start + CP_BATCH_SIZE]
            payload = {
                "APIKEY": settings.pokedata_key,
                "players": [
                    {
                        "name": player["name"],
                        "game": "tcg",
                        "division": "master",
                        "product": "tcg",
                        "country": "GBR",
                    }
                    for player in batch
                ],
            }
            results.extend(await _fetch_cp_batch(client, year, payload))

    for item in results:
        if not isinstance(item, dict) or not item.get("name"):
            logger.warning("Skipping malformed CP item: %.200s", item)
            continue
        points = item.get("points")
        if points is None:
            logger.warning("No CP returned for player %s", item["name"])
            continue
        try:
            supabase.table("welsh_players").update({"cp": points}).eq(
                "name", item["name"]
            ).execute()
        except Exception as e:
            logger.error(
                "Failed to update CP for player %s: %s", item["name"], e
            )
