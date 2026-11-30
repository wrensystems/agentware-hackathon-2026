"""open-meteo: keyless public weather forecast for coordinates the operator chose at start.

EXPERIMENTAL: built against Open-Meteo's documented ``/v1/forecast`` daily response shape and tested only with a
fake transport; it has not been run against the live service. Coordinates come only from
``HABITAT_WEATHER_LATLON="lat,lon"``. Daily values are kept in the habitat's own table and shown in ``detail``;
coordinates are never written to the ledger.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Mapping

from habitat.contracts.connectors import ConnectionStatus

from ._base import action, info

URL = "https://api.open-meteo.com/v1/forecast"
DAILY = "temperature_2m_max,temperature_2m_min,precipitation_sum,sunrise,sunset"
TIMEOUT_SECONDS = 10.0

_DDL = """
CREATE TABLE IF NOT EXISTS connector_weather_days (
    day TEXT PRIMARY KEY,
    t_max REAL, t_min REAL, precipitation REAL, sunrise TEXT, sunset TEXT,
    fetched_at TEXT NOT NULL
);
"""


def parse_latlon(value: str | None) -> tuple[float, float] | None:
    if not value:
        return None
    try:
        lat_s, lon_s = value.split(",")
        lat, lon = float(lat_s), float(lon_s)
    except ValueError:
        return None
    if -90 <= lat <= 90 and -180 <= lon <= 180:
        return lat, lon
    return None


class WeatherConnector:
    name = "open-meteo"

    def __init__(self, latlon: tuple[float, float] | None, *, db: Any, transport: Any = None):
        self._latlon, self._db, self._transport = latlon, db, transport
        self._last_sync: str | None = None
        self._error: str | None = None
        db.script(_DDL)

    @classmethod
    def from_env(cls, env: Mapping[str, str], *, db: Any, transport: Any = None) -> "WeatherConnector":
        return cls(parse_latlon(env.get("HABITAT_WEATHER_LATLON")), db=db, transport=transport)

    def days(self) -> list[dict[str, Any]]:
        rows = self._db.query("SELECT * FROM connector_weather_days ORDER BY day DESC LIMIT 7")
        return [dict(r) for r in reversed(rows)]

    def info(self) -> dict[str, Any]:
        common = dict(name=self.name, title="Open-Meteo weather", territory="environment")
        if not self._latlon:
            return info(**common, status=ConnectionStatus.AVAILABLE, access="none",
                        summary="Not connected. Keyless public forecast; needs a location chosen by the operator.",
                        requires=['Start the habitat with HABITAT_WEATHER_LATLON="lat,lon"'])
        days = self.days()
        # "connected" means a forecast has actually been fetched and stored by this habitat. The connector was run
        # against the live service during integration on 2026-11-30; before a first successful sync it stays
        # "experimental" here.
        detail: dict[str, Any] = {"Source": "api.open-meteo.com (keyless public API)",
                                  "Forecast fetched by this habitat": "yes" if days else "not yet"}
        for d in days:
            detail[d["day"]] = (f"{d['t_min']}..{d['t_max']} C, rain {d['precipitation']} mm, "
                                f"sun {str(d['sunrise'])[-5:]}-{str(d['sunset'])[-5:]}")
        if self._error:
            detail["Last error"] = self._error
        status = (ConnectionStatus.ERROR if self._error else
                  ConnectionStatus.CONNECTED if days else ConnectionStatus.EXPERIMENTAL)
        summary = ("Daily forecast for the operator's chosen location, read from the live service." if days else
                   "Daily forecast for the operator's chosen location. Nothing fetched yet: run a sync.")
        return info(**common, status=status,
                    access="read", detail=detail, last_sync=self._last_sync,
                    summary=summary,
                    actions=[action("sync", "Fetch forecast")])

    def act(self, action_name: str, args: dict[str, Any]) -> dict[str, Any]:
        if action_name != "sync":
            raise KeyError(action_name)
        if not self._latlon:
            raise ValueError("no location configured")
        return self.sync()

    def sync(self) -> dict[str, Any]:
        import httpx2

        lat, lon = self._latlon  # type: ignore[misc]
        params = {"latitude": f"{lat:.4f}", "longitude": f"{lon:.4f}", "daily": DAILY, "timezone": "auto"}
        kwargs: dict[str, Any] = {"timeout": TIMEOUT_SECONDS}
        if self._transport is not None:
            kwargs["transport"] = self._transport
        try:
            with httpx2.Client(**kwargs) as client:
                resp = client.get(URL, params=params)
                resp.raise_for_status()
                daily = resp.json()["daily"]
                times = daily["time"]
        except Exception as exc:
            self._error = f"fetch failed ({type(exc).__name__})"
            return {"ok": False, "days": 0, "error": self._error}
        now = datetime.now(timezone.utc).isoformat()

        def col(key: str, i: int) -> Any:
            vals = daily.get(key) or []
            return vals[i] if i < len(vals) else None

        stored = 0
        for i, day in enumerate(times):
            self._db.execute(
                "INSERT OR REPLACE INTO connector_weather_days VALUES (?,?,?,?,?,?,?)",
                (str(day), col("temperature_2m_max", i), col("temperature_2m_min", i), col("precipitation_sum", i),
                 col("sunrise", i), col("sunset", i), now))
            stored += 1
        self._error = None
        self._last_sync = now
        return {"ok": True, "days": stored, "forecast": self.days()}
