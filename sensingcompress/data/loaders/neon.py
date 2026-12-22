"""NEON Data API loader.

Reference: https://data.neonscience.org/data-api

Authentication: optional Bearer token (raises rate limit from anonymous tier).
The token has 5-year expiry by default and is read from NEON_API_TOKEN.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd
import requests

from ._credentials import require

_BASE_URL = "https://data.neonscience.org/api/v0"


@dataclass
class NEONLoader:
    """Thin wrapper around the NEON Data API.

    Endpoints used:
      - GET /sites           list of all field sites + their available products
      - GET /products        list of all data products
      - GET /data/{productCode}/{siteCode}/{yearMonth}  monthly file index
    """

    timeout_s: float = 60.0
    _session: requests.Session = field(init=False)

    def __post_init__(self) -> None:
        token = require("NEON_API_TOKEN")
        self._session = requests.Session()
        self._session.headers["X-API-Token"] = token

    def _get(self, path: str, **params) -> dict:
        url = f"{_BASE_URL}/{path}"
        resp = self._session.get(url, params=params, timeout=self.timeout_s)
        resp.raise_for_status()
        return resp.json()

    def sites(self) -> pd.DataFrame:
        """Return one row per NEON field site (with lat/lon and product list)."""
        data = self._get("sites")["data"]
        return pd.DataFrame(data)

    def products(self) -> pd.DataFrame:
        """Return one row per NEON data product."""
        data = self._get("products")["data"]
        return pd.DataFrame(data)

    def monthly_index(self, product_code: str, site_code: str, year_month: str) -> dict:
        """File-level index for one (product, site, year-month).

        ``year_month`` is ``"YYYY-MM"``. Returns the raw payload — file URLs are
        in ``payload["data"]["files"]``.
        """
        return self._get(f"data/{product_code}/{site_code}/{year_month}")
