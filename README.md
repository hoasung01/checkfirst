# CheckFirst

**Know before you buy on Solana.** Paste any Solana token address and get
a plain-English verdict in seconds — SAFE TO CONSIDER / BE CAREFUL / AVOID
— with simple reasons a crypto newcomer understands. No wallet, no login,
no jargon.

**Live demo:** https://checkfirst-aoh.pages.dev/ — a static demo with the
3 real checks from Dec 9, 2026 (Wrapped SOL, USDC, TREND). For a live check
of any other token, run the local server (`python -m checkfirst serve`).

Built for the Long Tail hackathon (CoinGecko API x Superteam),
**Consumer Apps track**. This is a different, standalone project from
TailScout (the author's AI Agents track entry): a consumer safety checker,
not a pool screener. It shares only the CoinGecko client pattern and the
Solana mint-account parsing, adapted for this app.

## What it does

1. **Fetch** — for the pasted mint, reads token info
   (`/onchain/networks/solana/tokens/{address}`), its pools
   (`.../tokens/{address}/pools`, most-traded pool wins), and top holders
   (`.../tokens/{address}/top_holders`) from the CoinGecko API, plus the
   mint and freeze authorities from Solana RPC.
2. **Score** — transparent 0-100 rules (see "How the score works" below).
   A live mint authority, top-pool liquidity under $1,000, or no pool at
   all forces AVOID. Every rule produces a plain-English reason that the
   UI shows next to the verdict.
3. **Show** — one clean mobile-friendly page: traffic-light verdict,
   score bar, price, liquidity, pool age, 24h volume, buys/sells, biggest
   holder, and a "What this means" line per check. Links out to
   GeckoTerminal and Solscan for the token.

## Quickstart

```bash
cp .env.example .env
# edit .env and add your CoinGecko Pro API key (Analyst plan or above)
python -m checkfirst ping
python -m checkfirst check So11111111111111111111111111111111111111112
python -m checkfirst serve            # http://127.0.0.1:8000/
```

Requirements: Python 3.10 or newer. No third-party packages — the
standard library only, so `pip install` is not needed.

## Commands

```bash
python -m checkfirst ping                    # verify API access
python -m checkfirst check <token-address>   # verdict + reasons as JSON
python -m checkfirst serve [--port 8000]     # run the web UI
python -m unittest discover tests -v         # unit tests (no network)
```

## Live examples (checked 2026-12-09 11:55 UTC, saved in `examples/`)

| Token | Score | Verdict | Key numbers |
|---|---|---|---|
| Wrapped SOL | 95/100 | SAFE TO CONSIDER | SOL/USDC pool, 222 days old, $14.9M liquidity, $71.8M 24h volume, 7,515 traders, mint + freeze revoked |
| USDC | 97/100 | SAFE TO CONSIDER | $1.0007, FDV $8.5B, same SOL/USDC pool, top holder 18.8%, mint/freeze live but held by Circle (regulated issuer — see below) |
| TREND (new pump.fun token) | 31/100 | AVOID | Pool created 11:52 UTC, checked 3 min later; liquidity crashed $1,273 → $64 in those minutes; price −96% in 24h; only 10 traders; no holder data |

TREND is the cautionary tale this app exists for: it was the newest pool
on Solana when checked, and it had already lost ~98% of its launch value
within minutes.

## How CoinGecko API is used

CoinGecko API is the source of truth for every market number in this
project. Only these verified endpoints are used (verified live
2026-12-09 via the `cg.py` helper):

- `onchain/networks/solana/tokens/{address}` — token name, symbol,
  decimals, supply, price, FDV.
- `onchain/networks/solana/tokens/{address}/pools` — all pools for the
  token; the most-traded pool (largest 24h volume) is used. Its
  `pool_created_at`, `reserve_in_usd`, `volume_usd` h24, `transactions`
  h24 (buys/sells/unique_traders) and `price_change_percentage` h24.
- `onchain/networks/solana/tokens/{address}/top_holders` — holder
  concentration (top holder share, top-10 share, USD values).
- `onchain/networks/solana/new_pools` — used to find a real risky new
  token for the built-in example (TREND).
- `ping` — verifies API access.

All CoinGecko calls happen server-side. The browser never sees the API
key. Data shown anywhere in the UI is labelled "Data by CoinGecko API".

## How Solana is used

- Solana onchain data is the product's second source of truth: mint
  authority and freeze authority are read directly from the mint account
  on Solana mainnet via JSON-RPC
  (`https://api.mainnet-beta.solana.com`, no key needed).
- The app only covers Solana tokens, and every result links to the token
  on Solscan and its pool on GeckoTerminal.

## How the score works

Score 0-100, each rule adds points and a reason that appears in the UI:

- Liquidity: >= $50k +25, >= $10k +18, >= $1k +6
- 24h volume: >= $100k +15, >= $10k +12, >= $1k +8, > 0 +4
- Unique traders (24h): >= 100 +10, >= 50 +8, >= 10 +5, >= 3 +2
- Buys vs sells: more buys +5, roughly balanced +3, more sells 0
- Pool age: >= 30d +10, >= 7d +8, >= 1d +4, < 1d 0
- Biggest holder: <= 10% +10, <= 25% +7, <= 40% +3; top-10 <= 50% +5,
  <= 70% +2. Holders labelled "LP" (a liquidity pool, owned by many
  traders at once) are excluded from this maths and noted.
- Mint authority revoked +10, unreadable +3, live 0 and forces AVOID
- Freeze authority revoked +5, unreadable +2, live 0
- 24h price change inside −50%..+100% +5, inside −80%..+300% +2

Verdicts: 70+ SAFE TO CONSIDER, 40-69 BE CAREFUL, below 40 AVOID.
Hard rules: top-pool liquidity under $1,000 is AVOID; a live mint
authority is AVOID; no pool found is AVOID.

One honest exception: regulated fiat-backed stablecoins (USDC and USDT,
matched by exact mint address, never by symbol — anyone can name a token
"USDC"). For those, minting and freezing by the issuer is the designed
behaviour, not a red flag, so a live mint/freeze authority scores
positively with an explanation instead of forcing AVOID.

## Configuration

`.env` (copy from `.env.example`):

- `COINGECKO_API_KEY` — your CoinGecko Pro API key. Required for the
  default `http` transport. Keep it in `.env` only; never commit it.
- `CHECKFIRST_TRANSPORT` — `http` (default) or `helper`.
  `TAILSCOUT_TRANSPORT=helper` is also accepted.
- `CG_HELPER` — path to the `cg.py` helper, only used with the `helper`
  transport (the author's own machine, where the key lives in a vault).

## Screenshots

Real renders of the live demo (Dec 9, 2026, desktop 1280px). The demo
embeds the same data as the `examples/` JSON files.

![CheckFirst homepage](screenshots/homepage.png)

![Wrapped SOL — SAFE TO CONSIDER, 95/100](screenshots/wrapped-sol.png)

![TREND — AVOID, 31/100](screenshots/trend-risky.png)

## What this is not

- Not financial advice. The verdict flags what mechanical checks can
  see — it cannot spot every scam, and a good score is not a buy signal.
- The app never trades, never moves funds, and never signs transactions.
  It never asks for a wallet.

## License

MIT. See `LICENSE`.
