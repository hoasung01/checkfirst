"""Unit tests for CheckFirst scoring only — no network calls."""

import unittest

from checkfirst.scoring import score_check


def healthy(**overrides):
    """A strong, healthy token: deep pool, busy market, spread-out
    holders, authorities revoked, sane price move."""
    metrics = {
        "has_pool": True,
        "liquidity_usd": 200000.0,
        "volume_24h_usd": 500000.0,
        "unique_traders_24h": 500,
        "buys_24h": 300,
        "sells_24h": 200,
        "pool_age_days": 90.0,
        "top1_pct": 5.0,
        "top10_pct": 30.0,
        "holders_available": True,
        "excluded_lp_holder": False,
        "mint_authority_live": False,
        "freeze_authority_live": False,
        "price_change_24h_pct": 3.5,
        "is_stablecoin": False,
    }
    metrics.update(overrides)
    return metrics


class TestVerdictBands(unittest.TestCase):
    def test_healthy_token_is_safe(self):
        result = score_check(healthy())
        self.assertEqual(result["score"], 100)
        self.assertEqual(result["verdict"], "SAFE TO CONSIDER")

    def test_mid_token_is_careful(self):
        result = score_check(
            healthy(
                liquidity_usd=12000.0,
                volume_24h_usd=5000.0,
                unique_traders_24h=20,
                pool_age_days=3.0,
                top1_pct=20.0,
                top10_pct=60.0,
            )
        )
        self.assertEqual(result["verdict"], "BE CAREFUL")
        self.assertTrue(40 <= result["score"] < 70)

    def test_weak_token_is_avoid(self):
        result = score_check(
            healthy(
                liquidity_usd=1500.0,
                volume_24h_usd=50.0,
                unique_traders_24h=2,
                buys_24h=1,
                sells_24h=10,
                pool_age_days=0.1,
                top1_pct=60.0,
                top10_pct=90.0,
                price_change_24h_pct=400.0,
            )
        )
        self.assertEqual(result["verdict"], "AVOID")
        self.assertLess(result["score"], 40)


class TestHardRules(unittest.TestCase):
    def test_live_mint_authority_forces_avoid(self):
        result = score_check(healthy(mint_authority_live=True))
        self.assertEqual(result["verdict"], "AVOID")
        self.assertIn("live-mint-authority", result["flags"])
        self.assertTrue(
            any("Minting is still switched ON" in r["detail"]
                for r in result["reasons"])
        )

    def test_liquidity_under_1000_forces_avoid(self):
        result = score_check(healthy(liquidity_usd=500.0))
        self.assertEqual(result["verdict"], "AVOID")
        self.assertIn("low-liquidity", result["flags"])

    def test_no_pool_forces_avoid_with_zero_score(self):
        result = score_check({"has_pool": False})
        self.assertEqual(result["verdict"], "AVOID")
        self.assertEqual(result["score"], 0)
        self.assertIn("no-pool", result["flags"])

    def test_live_freeze_alone_does_not_force_avoid(self):
        result = score_check(healthy(freeze_authority_live=True))
        self.assertEqual(result["verdict"], "SAFE TO CONSIDER")
        self.assertTrue(
            any("Freezing is still switched ON" in r["detail"]
                for r in result["reasons"])
        )


class TestStablecoinException(unittest.TestCase):
    def test_stablecoin_with_live_mint_is_not_avoid(self):
        result = score_check(
            healthy(
                is_stablecoin=True,
                mint_authority_live=True,
                freeze_authority_live=True,
                stablecoin_mint="EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v",
            )
        )
        self.assertEqual(result["verdict"], "SAFE TO CONSIDER")
        self.assertNotIn("live-mint-authority", result["flags"])
        self.assertTrue(
            any("regulated issuer" in r["detail"]
                for r in result["reasons"])
        )


class TestScoringTiers(unittest.TestCase):
    def test_liquidity_tiers(self):
        self.assertEqual(
            score_check(healthy(liquidity_usd=60000.0))["score"], 100
        )
        # 25 -> 18 points: score drops by 7
        self.assertEqual(
            score_check(healthy(liquidity_usd=20000.0))["score"], 93
        )
        # 25 -> 6 points: score drops by 19
        self.assertEqual(
            score_check(healthy(liquidity_usd=5000.0))["score"], 81
        )

    def test_no_holder_data_scores_zero_for_concentration(self):
        result = score_check(
            healthy(holders_available=False, top1_pct=None, top10_pct=None)
        )
        self.assertTrue(
            any("Holder data is not available" in r["detail"]
                for r in result["reasons"])
        )
        # loses 10 (top1) + 5 (top10) = 15 points
        self.assertEqual(result["score"], 85)

    def test_lp_holder_is_excluded_and_noted(self):
        result = score_check(
            healthy(excluded_lp_holder=True, top1_pct=9.0, top10_pct=35.0)
        )
        self.assertTrue(
            any("liquidity pool, not a person" in r["detail"]
                for r in result["reasons"])
        )
        self.assertEqual(result["score"], 100)

    def test_sell_pressure_scores_zero(self):
        result = score_check(healthy(buys_24h=10, sells_24h=100))
        self.assertTrue(
            any("More people sold than bought" in r["meaning"]
                for r in result["reasons"])
        )
        # loses 5 points vs healthy
        self.assertEqual(result["score"], 95)

    def test_extreme_price_move_scores_zero(self):
        result = score_check(healthy(price_change_24h_pct=-95.0))
        self.assertTrue(
            any("extreme move" in r["meaning"].lower()
                for r in result["reasons"])
        )
        self.assertEqual(result["score"], 95)

    def test_new_pool_scores_zero_for_age(self):
        result = score_check(healthy(pool_age_days=0.05))
        self.assertTrue(
            any("less than a day old" in r["detail"]
                for r in result["reasons"])
        )
        # loses 10 points vs healthy
        self.assertEqual(result["score"], 90)

    def test_unknown_authorities_get_partial_credit(self):
        result = score_check(
            healthy(mint_authority_live=None, freeze_authority_live=None)
        )
        # 10 -> 3 (mint), 5 -> 2 (freeze): loses 10 points
        self.assertEqual(result["score"], 90)
        self.assertEqual(result["verdict"], "SAFE TO CONSIDER")

    def test_every_reason_has_plain_english_meaning(self):
        result = score_check(healthy())
        self.assertTrue(result["reasons"])
        for reason in result["reasons"]:
            self.assertTrue(reason["check"])
            self.assertTrue(reason["detail"])
            self.assertTrue(reason["meaning"])
            self.assertIsInstance(reason["points"], int)


if __name__ == "__main__":
    unittest.main()
