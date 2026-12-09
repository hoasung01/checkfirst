"""CoinGecko Pro API client for CheckFirst.

Adapted from TailScout's client (same two transports):

- "http" (default): direct HTTPS calls to pro-api.coingecko.com with the
  key from the COINGECKO_API_KEY environment variable. This is the path
  judges and users run. The key comes from .env, never from source.
- "helper": shells out to the cg.py helper, which fetches the key from
  the Secure Vault through a surrogate exchange. This is the path used on
  the author's own machine, where the key lives in the vault and must
  never be copied into a file. Select it with CHECKFIRST_TRANSPORT=helper
  (TAILSCOUT_TRANSPORT=helper also works) and point CG_HELPER at the
  helper script.

The client only performs GETs. It never moves funds or signs anything.
The browser never sees the API key: only the server calls this client.
"""

import json
import os
import subprocess
import urllib.parse
import urllib.request

BASE = "https://pro-api.coingecko.com"
DEFAULT_HELPER = os.path.expanduser(
    "~/workspace/custom-connectors/custom.coingecko/bin/cg.py"
)


class CoinGeckoError(Exception):
    pass


class CoinGeckoClient:
    def __init__(self, transport=None, api_key=None, helper=None):
        self.transport = (
            transport
            or os.environ.get("CHECKFIRST_TRANSPORT")
            or os.environ.get("TAILSCOUT_TRANSPORT", "http")
        )
        self.api_key = api_key or os.environ.get("COINGECKO_API_KEY", "")
        self.helper = helper or os.environ.get("CG_HELPER", DEFAULT_HELPER)
        if self.transport == "http" and not self.api_key:
            raise CoinGeckoError(
                "COINGECKO_API_KEY is not set. Copy .env.example to .env "
                "and add your key, or run with CHECKFIRST_TRANSPORT=helper."
            )

    def get(self, path, params=None):
        """GET a path under /api/v3/ and return the parsed JSON dict."""
        if not path.startswith("/api/v3/"):
            raise CoinGeckoError("path must start with /api/v3/")
        if params:
            path = path + "?" + urllib.parse.urlencode(params)
        if self.transport == "helper":
            return self._get_via_helper(path)
        return self._get_via_http(path)

    def _get_via_http(self, path):
        request = urllib.request.Request(BASE + path)
        request.add_header("x-cg-pro-api-key", self.api_key)
        request.add_header("Accept", "application/json")
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                return json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            raise CoinGeckoError(
                "CoinGecko HTTP %s on %s" % (exc.code, path)
            ) from exc
        except urllib.error.URLError as exc:
            raise CoinGeckoError("CoinGecko request failed: %s" % exc) from exc

    def _get_via_helper(self, path):
        proc = subprocess.run(
            ["python3", self.helper, "get", path],
            capture_output=True,
            text=True,
            timeout=60,
        )
        if proc.returncode != 0:
            raise CoinGeckoError(
                "cg.py helper failed on %s: %s"
                % (path, (proc.stderr or proc.stdout).strip()[:300])
            )
        try:
            return json.loads(proc.stdout)
        except json.JSONDecodeError as exc:
            raise CoinGeckoError(
                "cg.py returned bad JSON on %s" % path
            ) from exc

    # -- Endpoint wrappers -------------------------------------------------

    def token_info(self, network, address):
        """Token metadata: name, symbol, decimals, supply, price, FDV."""
        return self.get(
            "/api/v3/onchain/networks/%s/tokens/%s" % (network, address)
        )

    def token_pools(self, network, address):
        """Pools for a token, largest reserve first (per API order)."""
        return self.get(
            "/api/v3/onchain/networks/%s/tokens/%s/pools"
            % (network, address)
        )

    def top_holders(self, network, address):
        """Ranked holders with percentage and USD value."""
        return self.get(
            "/api/v3/onchain/networks/%s/tokens/%s/top_holders"
            % (network, address)
        )

    def new_pools(self, network="solana"):
        """Newest onchain pools on a network, newest first."""
        return self.get("/api/v3/onchain/networks/%s/new_pools" % network)

    def ping(self):
        return self.get("/api/v3/ping")
