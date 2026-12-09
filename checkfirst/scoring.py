"""Transparent 0-100 scoring for CheckFirst.

Every rule adds points and a plain-English reason: what was measured
("detail") and what it means for a newcomer ("meaning"). The UI shows
every reason, so a verdict is never a black box.

Verdicts (on the computed score):
- 70+  SAFE TO CONSIDER (green)
- 40-69 BE CAREFUL (amber)
- below 40 AVOID (red)

Hard rules (verdict forced to AVOID whatever the score says):
- live mint authority (the creator can print more tokens at will)
- top-pool liquidity under $1,000 (too thin to trade safely)
- no pool found at all (nothing to verify against)

One honest exception: regulated fiat-backed stablecoins (USDC and USDT,
matched by exact mint address, never by symbol — anyone can name a token
"USDC"). For those, minting and freezing by the issuer is the designed
behaviour, not a red flag, so a live mint/freeze authority scores
positively with an explanation instead of forcing AVOID.

Pure function of its input dict — no network, fully unit-tested.
"""

# Regulated fiat-backed stablecoins, matched by exact mint address.
STABLECOIN_MINTS = {
    # USDC (Circle)
    "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v": "Circle",
    # USDT (Tether)
    "Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB": "Tether",
}

VERDICT_SAFE = "SAFE TO CONSIDER"
VERDICT_CAREFUL = "BE CAREFUL"
VERDICT_AVOID = "AVOID"


def _reason(check, points, detail, meaning):
    return {
        "check": check,
        "points": points,
        "detail": detail,
        "meaning": meaning,
    }


def score_check(m):
    """Score a token from measured metrics.

    m is a dict with (all optional; missing values score 0 with a reason):
      liquidity_usd, volume_24h_usd, unique_traders_24h, buys_24h,
      sells_24h, pool_age_days, top1_pct, top10_pct,
      holders_available (bool), mint_authority_live (True/False/None),
      freeze_authority_live (True/False/None), price_change_24h_pct,
      is_stablecoin (bool), excluded_lp_holder (bool), has_pool (bool)

    Returns {"score": int, "verdict": str, "reasons": [...], "flags": [...]}.
    """
    score = 0
    reasons = []
    flags = []
    has_pool = m.get("has_pool", True)
    if not has_pool:
        reasons.append(
            _reason(
                "Pool found",
                0,
                "No trading pool found for this token.",
                "We cannot check the price or trading activity, so there "
                "is nothing to verify. Do not buy what you cannot check.",
            )
        )
        return {
            "score": 0,
            "verdict": VERDICT_AVOID,
            "reasons": reasons,
            "flags": ["no-pool"],
        }

    # -- Liquidity (how much money sits in the pool) ----------------------
    liquidity = m.get("liquidity_usd")
    if liquidity is None:
        reasons.append(
            _reason(
                "Liquidity",
                0,
                "Liquidity could not be read.",
                "Without knowing how much money is in the pool, we cannot "
                "tell if you could sell again later.",
            )
        )
    elif liquidity >= 50000:
        score += 25
        reasons.append(
            _reason(
                "Liquidity",
                25,
                "$%s in the biggest pool." % _fmt_usd(liquidity),
                "A deep pool means you can usually buy and sell without "
                "the price jumping around.",
            )
        )
    elif liquidity >= 10000:
        score += 18
        reasons.append(
            _reason(
                "Liquidity",
                18,
                "$%s in the biggest pool." % _fmt_usd(liquidity),
                "A decent-sized pool. Trades should go through, but a big "
                "order can still move the price.",
            )
        )
    elif liquidity >= 1000:
        score += 6
        reasons.append(
            _reason(
                "Liquidity",
                6,
                "Only $%s in the biggest pool." % _fmt_usd(liquidity),
                "A thin pool: even a small trade can swing the price, and "
                "selling later may be hard.",
            )
        )
    else:
        reasons.append(
            _reason(
                "Liquidity",
                0,
                "Only $%s in the biggest pool — under $1,000."
                % _fmt_usd(liquidity),
                "Almost no money in the pool. You may not be able to sell "
                "at all, or only at a terrible price.",
            )
        )
        flags.append("low-liquidity")

    # -- 24h volume (how much traded in the last day) ---------------------
    volume = m.get("volume_24h_usd")
    if volume is None:
        reasons.append(
            _reason(
                "24h volume",
                0,
                "Trading volume could not be read.",
                "We cannot tell if anyone is actually trading this token.",
            )
        )
    elif volume >= 100000:
        score += 15
        reasons.append(
            _reason(
                "24h volume",
                15,
                "$%s traded in the last 24 hours." % _fmt_usd(volume),
                "Lots of trading. People are actively buying and selling, "
                "so the price is set by a real market.",
            )
        )
    elif volume >= 10000:
        score += 12
        reasons.append(
            _reason(
                "24h volume",
                12,
                "$%s traded in the last 24 hours." % _fmt_usd(volume),
                "Healthy trading for a smaller token.",
            )
        )
    elif volume >= 1000:
        score += 8
        reasons.append(
            _reason(
                "24h volume",
                8,
                "$%s traded in the last 24 hours." % _fmt_usd(volume),
                "Some trading, but quiet. Prices can be jumpy when few "
                "people trade.",
            )
        )
    elif volume > 0:
        score += 4
        reasons.append(
            _reason(
                "24h volume",
                4,
                "Only $%s traded in the last 24 hours." % _fmt_usd(volume),
                "Barely anyone is trading. The price you see may not be "
                "the price you get.",
            )
        )
    else:
        reasons.append(
            _reason(
                "24h volume",
                0,
                "No trading at all in the last 24 hours.",
                "Nobody is buying or selling. You would likely be the only "
                "person trading — a bad sign.",
            )
        )

    # -- Unique traders (how many different people traded) ----------------
    traders = m.get("unique_traders_24h")
    if traders is None:
        reasons.append(
            _reason(
                "Traders",
                0,
                "Trader count could not be read.",
                "We cannot tell if trading comes from many people or just "
                "one or two wallets.",
            )
        )
    elif traders >= 100:
        score += 10
        reasons.append(
            _reason(
                "Traders",
                10,
                "%d different traders in the last 24 hours." % traders,
                "Many different people trading is a good sign — the market "
                "is not just one wallet trading with itself.",
            )
        )
    elif traders >= 50:
        score += 8
        reasons.append(
            _reason(
                "Traders",
                8,
                "%d different traders in the last 24 hours." % traders,
                "A fair crowd of traders.",
            )
        )
    elif traders >= 10:
        score += 5
        reasons.append(
            _reason(
                "Traders",
                5,
                "%d different traders in the last 24 hours." % traders,
                "A small crowd. Watch out: a handful of wallets can move "
                "the price together.",
            )
        )
    elif traders >= 3:
        score += 2
        reasons.append(
            _reason(
                "Traders",
                2,
                "Only %d different traders in the last 24 hours." % traders,
                "Very few people. The price can be pushed around easily.",
            )
        )
    else:
        reasons.append(
            _reason(
                "Traders",
                0,
                "Fewer than 3 different traders in the last 24 hours.",
                "Almost no one is trading this token.",
            )
        )

    # -- Buys vs sells (is money flowing in or out?) ----------------------
    buys = m.get("buys_24h")
    sells = m.get("sells_24h")
    if buys is None or sells is None:
        reasons.append(
            _reason(
                "Buys vs sells",
                0,
                "Buy/sell counts could not be read.",
                "We cannot tell whether more people are buying or selling.",
            )
        )
    elif buys > sells:
        score += 5
        reasons.append(
            _reason(
                "Buys vs sells",
                5,
                "%d buys vs %d sells in the last 24 hours." % (buys, sells),
                "More people bought than sold today. Interest is growing, "
                "at least for now.",
            )
        )
    elif buys * 5 >= sells * 4:  # buys >= 80% of sells
        score += 3
        reasons.append(
            _reason(
                "Buys vs sells",
                3,
                "%d buys vs %d sells in the last 24 hours." % (buys, sells),
                "Buying and selling are roughly balanced.",
            )
        )
    else:
        reasons.append(
            _reason(
                "Buys vs sells",
                0,
                "%d buys vs %d sells in the last 24 hours." % (buys, sells),
                "More people sold than bought today. Money is flowing out.",
            )
        )

    # -- Pool age (how long has this pool existed?) ------------------------
    age = m.get("pool_age_days")
    if age is None:
        reasons.append(
            _reason(
                "Pool age",
                0,
                "Pool creation date could not be read.",
                "We cannot tell if this pool is brand new or established.",
            )
        )
    elif age >= 30:
        score += 10
        reasons.append(
            _reason(
                "Pool age",
                10,
                "Pool created %s ago." % _fmt_age(age),
                "This pool has survived for a while. Brand-new pools are "
                "where most scams happen.",
            )
        )
    elif age >= 7:
        score += 8
        reasons.append(
            _reason(
                "Pool age",
                8,
                "Pool created %s ago." % _fmt_age(age),
                "A week old — past the first risky days, but still young.",
            )
        )
    elif age >= 1:
        score += 4
        reasons.append(
            _reason(
                "Pool age",
                4,
                "Pool created %s ago." % _fmt_age(age),
                "Only a day old. New pools are the riskiest: the creator "
                "may still disappear with the money.",
            )
        )
    else:
        reasons.append(
            _reason(
                "Pool age",
                0,
                "Pool created %s ago — less than a day old."
                % _fmt_age(age),
                "Brand new. Most rug pulls happen in the first hours, so "
                "treat a pool this young with extra care.",
            )
        )

    # -- Holder concentration (does one wallet own most of it?) -----------
    top1 = m.get("top1_pct")
    top10 = m.get("top10_pct")
    if not m.get("holders_available"):
        reasons.append(
            _reason(
                "Holder concentration",
                0,
                "Holder data is not available for this token.",
                "We cannot see who owns the most tokens. A single hidden "
                "whale could dump the price at any moment.",
            )
        )
    else:
        if m.get("excluded_lp_holder"):
            reasons.append(
                _reason(
                    "Holder concentration",
                    0,
                    "The biggest holder is a liquidity pool, not a person, "
                    "so we look at the biggest real wallet instead.",
                    "Tokens sitting in a pool belong to many traders at "
                    "once, so they do not count as one owner.",
                )
            )
        if top1 is not None:
            if top1 <= 10:
                score += 10
                reasons.append(
                    _reason(
                        "Biggest holder",
                        10,
                        "The biggest wallet holds %.1f%% of the supply."
                        % top1,
                        "No single wallet can crash the price on its own.",
                    )
                )
            elif top1 <= 25:
                score += 7
                reasons.append(
                    _reason(
                        "Biggest holder",
                        7,
                        "The biggest wallet holds %.1f%% of the supply."
                        % top1,
                        "One wallet owns a big chunk. If it sells, the "
                        "price will drop hard.",
                    )
                )
            elif top1 <= 40:
                score += 3
                reasons.append(
                    _reason(
                        "Biggest holder",
                        3,
                        "The biggest wallet holds %.1f%% of the supply."
                        % top1,
                        "One wallet owns a very large chunk. It could cut "
                        "the price in half by selling.",
                    )
                )
            else:
                reasons.append(
                    _reason(
                        "Biggest holder",
                        0,
                        "The biggest wallet holds %.1f%% of the supply."
                        % top1,
                        "One wallet owns most of the token. It can set the "
                        "price almost at will — avoid tokens like this.",
                    )
                )
        if top10 is not None:
            if top10 <= 50:
                score += 5
                reasons.append(
                    _reason(
                        "Top 10 holders",
                        5,
                        "The top 10 wallets together hold %.1f%%."
                        % top10,
                        "Ownership is spread out across many wallets.",
                    )
                )
            elif top10 <= 70:
                score += 2
                reasons.append(
                    _reason(
                        "Top 10 holders",
                        2,
                        "The top 10 wallets together hold %.1f%%."
                        % top10,
                        "Ownership is fairly concentrated in a few wallets.",
                    )
                )
            else:
                reasons.append(
                    _reason(
                        "Top 10 holders",
                        0,
                        "The top 10 wallets together hold %.1f%%."
                        % top10,
                        "A small group owns most of the token. They can "
                        "move the price together.",
                    )
                )

    # -- Mint authority (can the creator print more tokens?) --------------
    mint_live = m.get("mint_authority_live")
    is_stable = bool(m.get("is_stablecoin"))
    if is_stable:
        if mint_live is True:
            score += 10
            reasons.append(
                _reason(
                    "Mint authority",
                    10,
                    "New tokens can only be minted by the regulated "
                    "issuer (%s)."
                    % STABLECOIN_MINTS.get(m.get("stablecoin_mint", ""), "the issuer"),
                    "This is normal for this stablecoin: minting is how "
                    "new coins are backed by real dollars.",
                )
            )
        elif mint_live is False:
            score += 10
            reasons.append(
                _reason(
                    "Mint authority",
                    10,
                    "Minting is switched off — no new tokens can ever be "
                    "created.",
                    "The supply is fixed. Nobody can dilute your share by "
                    "printing more.",
                )
            )
        else:
            score += 3
            reasons.append(
                _reason(
                    "Mint authority",
                    3,
                    "Mint authority could not be read.",
                    "We could not confirm who can create new tokens.",
                )
            )
    elif mint_live is False:
        score += 10
        reasons.append(
            _reason(
                "Mint authority",
                10,
                "Minting is switched off — no new tokens can ever be "
                "created.",
                "The supply is fixed. Nobody can dilute your share by "
                "printing more.",
            )
        )
    elif mint_live is True:
        reasons.append(
            _reason(
                "Mint authority",
                0,
                "Minting is still switched ON — the creator can print "
                "unlimited new tokens at any time.",
                "Your share can be diluted to almost nothing overnight. "
                "This alone is enough to stay away.",
            )
        )
        flags.append("live-mint-authority")
    else:
        score += 3
        reasons.append(
            _reason(
                "Mint authority",
                3,
                "Mint authority could not be read.",
                "We could not confirm who can create new tokens, so we "
                "give only partial credit.",
            )
        )

    # -- Freeze authority (can the creator freeze your tokens?) -----------
    freeze_live = m.get("freeze_authority_live")
    if is_stable:
        if freeze_live is True:
            score += 5
            reasons.append(
                _reason(
                    "Freeze authority",
                    5,
                    "The issuer can freeze tokens (required by law for "
                    "this stablecoin).",
                    "This is normal for a regulated stablecoin — the issuer "
                    "must be able to block stolen funds.",
                )
            )
        elif freeze_live is False:
            score += 5
            reasons.append(
                _reason(
                    "Freeze authority",
                    5,
                    "Nobody can freeze your tokens.",
                    "Your tokens cannot be locked by anyone else.",
                )
            )
        else:
            score += 2
            reasons.append(
                _reason(
                    "Freeze authority",
                    2,
                    "Freeze authority could not be read.",
                    "We could not confirm whether anyone can freeze tokens.",
                )
            )
    elif freeze_live is False:
        score += 5
        reasons.append(
            _reason(
                "Freeze authority",
                5,
                "Nobody can freeze your tokens.",
                "Your tokens cannot be locked by anyone else.",
            )
        )
    elif freeze_live is True:
        reasons.append(
            _reason(
                "Freeze authority",
                0,
                "Freezing is still switched ON — the creator can freeze "
                "any wallet's tokens, including yours.",
                "Even if you buy, the creator could lock your tokens so "
                "you can never sell them.",
            )
        )
    else:
        score += 2
        reasons.append(
            _reason(
                "Freeze authority",
                2,
                "Freeze authority could not be read.",
                "We could not confirm whether anyone can freeze tokens.",
            )
        )

    # -- 24h price change (did the price move sanely?) ---------------------
    change = m.get("price_change_24h_pct")
    if change is None:
        reasons.append(
            _reason(
                "24h price change",
                0,
                "Price change could not be read.",
                "We cannot tell how wildly the price moved today.",
            )
        )
    elif -50 <= change <= 100:
        score += 5
        reasons.append(
            _reason(
                "24h price change",
                5,
                "Price changed %+.1f%% in the last 24 hours." % change,
                "A normal day's move for crypto — nothing alarming.",
            )
        )
    elif -80 <= change <= 300:
        score += 2
        reasons.append(
            _reason(
                "24h price change",
                2,
                "Price changed %+.1f%% in the last 24 hours." % change,
                "A big move. Something unusual happened — find out what "
                "before you buy.",
            )
        )
    else:
        reasons.append(
            _reason(
                "24h price change",
                0,
                "Price changed %+.1f%% in the last 24 hours." % change,
                "An extreme move. This usually means hype, manipulation, "
                "or a crash — not a healthy market.",
            )
        )

    score = max(0, min(100, score))

    # -- Verdict ------------------------------------------------------------
    if score >= 70:
        verdict = VERDICT_SAFE
    elif score >= 40:
        verdict = VERDICT_CAREFUL
    else:
        verdict = VERDICT_AVOID

    # Hard rules override the verdict (score is still shown honestly).
    if "live-mint-authority" in flags and not is_stable:
        verdict = VERDICT_AVOID
    if "low-liquidity" in flags:
        verdict = VERDICT_AVOID

    return {
        "score": score,
        "verdict": verdict,
        "reasons": reasons,
        "flags": flags,
    }


def _fmt_usd(value):
    if value >= 1000000:
        return "%.2fM" % (value / 1000000.0)
    if value >= 1000:
        return "%.1fK" % (value / 1000.0)
    return "%.0f" % value


def _fmt_age(days):
    if days >= 365:
        years = days / 365.0
        return "%.1f years" % years
    if days >= 1:
        return "%.1f days" % days
    hours = days * 24.0
    if hours >= 1:
        return "%.1f hours" % hours
    return "%d minutes" % max(1, int(days * 24 * 60))
