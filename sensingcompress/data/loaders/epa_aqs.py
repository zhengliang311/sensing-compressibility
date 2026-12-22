"""EPA Air Quality System (AQS) Data API loader.

Reference: https://aqs.epa.gov/aqsweb/documents/data_api.html

Authentication: email + key (no Authorization header — credentials are query parameters).
The key is obtained by GET'ing /signup?email=<addr>; check the inbox for the key.

PM2.5 parameter codes used in this project:
  - 88101 : PM2.5 - Local Conditions  (FRM/FEM, the federally validated baseline)
  - 88502 : PM2.5 - Acceptable PM2.5 AQI & Speciation Mass  (continuous, near-real-time)
"""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd
import requests

from ._credentials import require

_BASE_URL = "https://aqs.epa.gov/data/api"
PM25_FRM = "88101"
PM25_NRT = "88502"


@dataclass
class EPAAQSLoader:
    """Thin wrapper around the AQS Data API.

    All methods return pandas DataFrames; failures raise ``requests.HTTPError``
    or ``RuntimeError`` with the API's own error message attached.
    """

    timeout_s: float = 60.0
    _session: requests.Session | None = None

    def __post_init__(self) -> None:
        self.email = require("EPA_AQS_EMAIL")
        self.key = require("EPA_AQS_KEY")
        self._session = requests.Session()

    def _get(self, endpoint: str, **params) -> dict:
        params = {"email": self.email, "key": self.key, **params}
        url = f"{_BASE_URL}/{endpoint}"
        assert self._session is not None
        resp = self._session.get(url, params=params, timeout=self.timeout_s)
        resp.raise_for_status()
        payload = resp.json()
        header = payload.get("Header", [{}])[0]
        if header.get("status") != "Success":
            raise RuntimeError(f"AQS error: {header.get('error', payload)}")
        return payload

    def list_states(self) -> pd.DataFrame:
        """Return the codebook of US state codes."""
        return pd.DataFrame(self._get("list/states")["Data"])

    def daily_by_state(
        self,
        param: str,
        bdate: str,
        edate: str,
        state: str,
    ) -> pd.DataFrame:
        """Daily summary for ``param`` in a state. Dates are YYYYMMDD strings.

        Example: ``daily_by_state(PM25_FRM, "20240101", "20240107", "06")``
        returns one row per (site, day) for California (state code "06").
        """
        payload = self._get(
            "dailyData/byState",
            param=param,
            bdate=bdate,
            edate=edate,
            state=state,
        )
        df = pd.DataFrame(payload["Data"])
        if not df.empty:
            df["date_local"] = pd.to_datetime(df["date_local"])
        return df
