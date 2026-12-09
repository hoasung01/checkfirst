"""CheckFirst checker: fetch live data, score it, return one result dict.

Data flow (all server-side; the browser never sees the API key):
1. CoinGecko token_info — name, symbol, price, FDV.
2. CoinGecko token pools — pick the most-traded pool in the last 24h
   (largest volume_usd h24; largest reserve is a bad pick, it returns
   obscure pools with huge but barely-traded reserves); its
   pool_created_at, reserve_in_usd, volume_usd h24, transactions
   h24 (buys/sells/unique_traders) and price_change_percentage h24.
3. CoinGecko top_holders — ranked holders; LP-labelled holders (a
   liquidity pool, owned by many traders at once) are excluded from the
   concentration maths and noted in the reasons.
4. Solana RPC mint account — mint/freeze authority flags.
5. scoring.score_check — transparent 0-100 score + verdict + reasons.

A result is a plain dict, so the CLI, the JSON API and the saved
examples all share exactly the same shape.
"""

import re
from datetime import datetime, timezone

from .coingecko import CoinGeckoClient, CoinGeckoError
from .scoring import STABLECOIN_MINTS, score_check
from .solana import SolanaClient, SolanaError

BASE58_RE = re.compile(r"^[1-9A-HJ-NP-Za-km-z]{32,44}$")


def is_valid_address(address):
    return bool(address and BASE58_RE.match(address.strip()))


def _to_float(value):
    if value is None or value == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _pool_age_days(created_at):
    if not created_at:
        return None
    try:
        created = datetime.fromisoformat(
            created_at.replace("Z", "+00:00")
        )
    except ValueError:
        return None
    now = datetime.now(timezone.utc)
    delta = now - created
    return max(0.0, delta.total_seconds() / 86400.0)


def _holders_list(response):
    """Normalise the top_holders response to a list or None."""
    if not response:
        return None
    data = response.get("data")
    if isinstance(data, list):
        return data or None
    if isinstance(data, dict):
        holders = data.get("attributes", {}).get("holders")
        return holders or None
    return None


def _top_shares(holders):
    """Top-1 and top-10 shares, excluding LP-labelled holders.

    Returns (top1_pct, top10_pct, excluded_lp_bool).
    """
    if not holders:
        return None, None, False
    excluded_lp = any(
        (h.get("label") or "").upper() == "LP" for h in holders
    )
    real = [h for h in holders if (h.get("label") or "").upper() != "LP"]
    if not real:
        return None, None, excluded_lp
    try:
        top1 = float(real[0].get("percentage"))
    except (TypeError, ValueError, KeyError, IndexError):
        top1 = None
    top10 = 0.0
    for holder in real[:10]:
        try:
            top10 += float(holder.get("percentage") or 0)
        except (TypeError, ValueError):
            continue
    return top1, top10, excluded_lp


def check_token(address, client=None, solana=None):
    """Run a full live check. Returns a result dict (never raises for
    a bad token — errors are reported in the dict)."""
    address = (address or "").strip()
    if not is_valid_address(address):
        return {
            "address": address,
            "error": "That does not look like a Solana token address. "
            "It should be 32-44 letters and numbers, with no 0, O, I or l.",
            "score": None,
            "verdict": None,
        }
    client = client or CoinGeckoClient()
    solana = solana or SolanaClient()

    token_attrs = {}
    try:
        info = client.token_info("solana", address)
        data = info.get("data") or {}
        token_attrs = data.get("attributes") or {}
        if not token_attrs.get("name"):
            return {
                "address": address,
                "error": "No token found at that address on Solana.",
                "score": None,
                "verdict": None,
            }
    except CoinGeckoError as exc:
        return {
            "address": address,
            "error": "Could not load token data: %s" % exc,
            "score": None,
            "verdict": None,
        }

    # Top pool: the most-traded pool in the last 24h is the most
    # representative market. (Largest reserve is a bad pick: the API
    # returns obscure pools with huge but barely-traded reserves.)
    pool_attrs = None
    pool_address = None
    try:
        pools = client.token_pools("solana", address)
        candidates = pools.get("data") or []
        best = None
        best_volume = -1.0
        for pool in candidates:
            attrs = pool.get("attributes") or {}
            volume = _to_float(
                (attrs.get("volume_usd") or {}).get("h24")
            )
            if volume is not None and volume > best_volume:
                best = pool
                best_volume = volume
        if best is not None:
            pool_attrs = best.get("attributes") or {}
            pool_address = pool_attrs.get("address")
    except CoinGeckoError:
        pool_attrs = None

    if not pool_attrs:
        scored = score_check({"has_pool": False})
        return _build_result(
            address, token_attrs, None, None, None, None, scored
        )

    volume = (pool_attrs.get("volume_usd") or {}).get("h24")
    txns = (pool_attrs.get("transactions") or {}).get("h24") or {}
    changes = (pool_attrs.get("price_change_percentage") or {}).get("h24")

    holders = None
    try:
        holders = _holders_list(client.top_holders("solana", address))
    except CoinGeckoError:
        holders = None
    top1, top10, excluded_lp = _top_shares(holders)

    authorities = None
    try:
        authorities = solana.mint_authorities(address)
    except SolanaError:
        authorities = None

    issuer = STABLECOIN_MINTS.get(address)
    metrics = {
        "has_pool": True,
        "liquidity_usd": _to_float(pool_attrs.get("reserve_in_usd")),
        "volume_24h_usd": _to_float(volume),
        "unique_traders_24h": txns.get("unique_traders"),
        "buys_24h": txns.get("buys"),
        "sells_24h": txns.get("sells"),
        "pool_age_days": _pool_age_days(pool_attrs.get("pool_created_at")),
        "top1_pct": top1,
        "top10_pct": top10,
        "holders_available": bool(holders),
        "excluded_lp_holder": excluded_lp,
        "mint_authority_live": (
            authorities.get("mint_authority_live") if authorities else None
        ),
        "freeze_authority_live": (
            authorities.get("freeze_authority_live")
            if authorities
            else None
        ),
        "price_change_24h_pct": _to_float(changes),
        "is_stablecoin": issuer is not None,
        "stablecoin_mint": address if issuer else "",
    }
    scored = score_check(metrics)
    return _build_result(
        address, token_attrs, pool_attrs, pool_address,
        (top1, top10, len(holders) if holders else 0),
        authorities, scored, metrics,
    )


def _build_result(
    address, token_attrs, pool_attrs, pool_address,
    holders_summary, authorities, scored, metrics=None,
):
    price = _to_float(token_attrs.get("price_usd"))
    result = {
        "address": address,
        "name": token_attrs.get("name"),
        "symbol": token_attrs.get("symbol"),
        "price_usd": price,
        "fdv_usd": _to_float(token_attrs.get("fdv_usd")),
        "pool": None,
        "holders": None,
        "authorities": authorities,
        "score": scored["score"],
        "verdict": scored["verdict"],
        "reasons": scored["reasons"],
        "flags": scored["flags"],
        "checked_at_utc": datetime.now(timezone.utc).strftime(
            "%Y-%m-%d %H:%M UTC"
        ),
        "links": {
            "geckoterminal": (
                "https://www.geckoterminal.com/solana/pools/%s"
                % pool_address if pool_address else None
            ),
            "solscan": "https://solscan.io/token/%s" % address,
        },
    }
    if pool_attrs is not None:
        txns = (pool_attrs.get("transactions") or {}).get("h24") or {}
        result["pool"] = {
            "address": pool_address,
            "name": pool_attrs.get("name"),
            "created_at": pool_attrs.get("pool_created_at"),
            "age_days": (
                metrics.get("pool_age_days") if metrics else None
            ),
            "liquidity_usd": _to_float(pool_attrs.get("reserve_in_usd")),
            "volume_24h_usd": _to_float(
                (pool_attrs.get("volume_usd") or {}).get("h24")
            ),
            "price_change_24h_pct": _to_float(
                (pool_attrs.get("price_change_percentage") or {}).get("h24")
            ),
            "buys_24h": txns.get("buys"),
            "sells_24h": txns.get("sells"),
            "unique_traders_24h": txns.get("unique_traders"),
        }
    if holders_summary is not None:
        top1, top10, count = holders_summary
        result["holders"] = {
            "count": count,
            "top1_pct": top1,
            "top10_pct": top10,
        }
    return result
