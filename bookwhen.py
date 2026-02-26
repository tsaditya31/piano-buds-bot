"""
Bookwhen API v2 async client for Piano Buds.

Auth: Basic auth — API key as username, empty password.
Response format: JSON:API — data array + included for nested resources.
"""

import httpx
from datetime import datetime
from typing import Optional


BASE_URL = "https://api.bookwhen.com/v2"


class BookwhenClient:
    def __init__(self, api_key: str):
        self._auth = (api_key, "")
        self._client = httpx.AsyncClient(
            base_url=BASE_URL,
            auth=self._auth,
            headers={"Accept": "application/json"},
            timeout=30.0,
        )

    async def close(self):
        await self._client.aclose()

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        await self.close()

    async def _get(self, path: str, params: Optional[dict] = None) -> dict:
        response = await self._client.get(path, params=params)
        response.raise_for_status()
        return response.json()

    async def list_events(
        self,
        start_from: Optional[str] = None,
        start_to: Optional[str] = None,
    ) -> dict:
        """
        List events, optionally filtered by date range.

        Args:
            start_from: ISO 8601 datetime string, e.g. "2026-02-26T00:00:00"
            start_to:   ISO 8601 datetime string, e.g. "2026-03-04T23:59:59"

        Returns:
            Raw JSON:API response dict with 'data' list of event objects.
        """
        params = {}
        if start_from:
            params["filter[from]"] = datetime.fromisoformat(start_from).strftime("%Y%m%d")
        if start_to:
            params["filter[to]"] = datetime.fromisoformat(start_to).strftime("%Y%m%d")
        return await self._get("/events", params=params)

    async def get_event(self, event_id: str) -> dict:
        """
        Get a single event with location and tickets included.

        Args:
            event_id: Bookwhen event ID string.

        Returns:
            Raw JSON:API response dict with 'data' object and 'included' list.
        """
        params = {"include": "location,tickets"}
        return await self._get(f"/events/{event_id}", params=params)

    async def list_tickets(self, event_id: str) -> dict:
        """
        List all tickets (bookings/customers) for a specific event.

        Args:
            event_id: Bookwhen event ID string.

        Returns:
            Raw JSON:API response dict with 'data' list of ticket objects.
        """
        params = {"filter[event_id]": event_id}
        return await self._get("/tickets", params=params)
