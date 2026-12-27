"""Synthetic numerical checks for the outcome prior. No games or model files."""
import importlib.util
import unittest

from pvp.rl.prior_fit import L2, PSEUDOCOUNT, fit

if importlib.util.find_spec('numpy'):
    import numpy as np
else:
    np = None


def probabilities(x, coef):
    logits = x @ coef
    p = np.exp(logits-logits.max(axis=1, keepdims=True))
    return p/p.sum(axis=1, keepdims=True)


@unittest.skipIf(np is None, '可选的 NumPy 拟合环境')
class OutcomePriorFit(unittest.TestCase):
    def test_intercept_matches_smoothed_game_mass_even_without_draws(self):
        # One long game and three short games get the same weight per game.
        x = np.ones((23, 1))
        y = np.array([0]*20 + [2]*3)
        w = np.array([.05]*20 + [1.]*3)
        coef = fit(x, y, w)
        self.assertEqual((coef.shape, coef.dtype), ((1, 3), np.float64))
        expected = (np.array([1., 0., 3.])+PSEUDOCOUNT)/(4+3*PSEUDOCOUNT)
        np.testing.assert_allclose(probabilities(x, coef)[0], expected, atol=1e-12)
        self.assertAlmostEqual(float(coef.sum()), 0.)

    def test_one_observation_and_only_one_class_are_well_defined(self):
        for label in range(3):
            with self.subTest(label=label):
                coef = fit([[1, 0, 1, -1]], [label], [1])
                np.testing.assert_allclose(coef[1:], 0., atol=1e-12)
                p = probabilities(np.array([[1., 0., 1., -1.]]), coef)[0]
                self.assertTrue(np.all(p > 0))
                self.assertEqual(int(p.argmax()), label)

    def test_separation_collinearity_and_label_symmetry(self):
        z = np.linspace(-1., 1., 202)
        x = np.column_stack([np.ones_like(z), z, z, -z, np.ones_like(z)])
        y = np.where(z < 0, 0, 2)
        w = np.full(len(y), .5)
        coef = fit(x, y, w)
        self.assertTrue(np.isfinite(coef).all())
        np.testing.assert_allclose(coef.sum(axis=1), 0., atol=1e-12)
        np.testing.assert_allclose(coef[1], coef[2], atol=1e-9)
        np.testing.assert_allclose(coef[1], -coef[3], atol=1e-9)
        np.testing.assert_allclose(coef[4], 0., atol=1e-9)
        np.testing.assert_allclose(fit(x, 2-y, w), coef[:, ::-1], atol=1e-7)
        p = probabilities(x, coef)
        self.assertTrue(np.all(p > 0) and np.all(p < 1))
        self.assertTrue(np.all(np.diff(p[:, 2]) > 0))
        self.assertGreater(min(p[0, 0], p[-1, 2]), .9)

    def test_independent_full_gradient_and_rare_draw(self):
        rng = np.random.default_rng(321)
        x = np.column_stack([np.ones(600), rng.uniform(-1., 1., (600, 15))])
        w = rng.uniform(.01, .5, len(x))
        y = np.where(x[:, 1]+rng.normal(0, .5, len(x)) > 0, 2, 0)
        y[315] = 1
        coef = fit(x, y, w)
        p = probabilities(x, coef)
        target = (np.eye(3)[y]*w.sum() + PSEUDOCOUNT)/(w.sum()+3*PSEUDOCOUNT)
        gradient = x.T @ (w[:, None]*(p-target))/w.sum()
        gradient[1:] += L2*coef[1:]
        np.testing.assert_allclose(gradient, 0., atol=2e-8)
        self.assertGreater(coef[1, 2]-coef[1, 0], 1.)
        self.assertLess(float(p[:, 1].mean()), .03)

    def test_observation_splitting_order_and_read_only_inputs(self):
        x = np.array([[1., -1.], [1., 0.], [1., .2], [1., 1.]])
        y = np.array([0, 1, 2, 2], dtype=np.uint8)
        w = np.array([.5, .5, .25, .75])
        for a in (x, y, w):
            a.flags.writeable = False
        coef = fit(x, y, w)
        np.testing.assert_array_equal(fit(x, y, w), coef)
        np.testing.assert_allclose(fit(x[::-1], y[::-1], w[::-1]), coef, atol=1e-8)
        rows = [0, 1, 2] + [3]*30
        split = np.array([.5, .5, .25] + [.75/30]*30)
        np.testing.assert_allclose(fit(x[rows], y[rows], split), coef, atol=1e-8)

    def test_rejects_malformed_inputs(self):
        x, y, w = [[1., .5], [1., -.5]], [0, 2], [.5, .5]
        for invalid in ([], [1, 1], [[], []], [[1], [0]], [[1], [np.inf]],
                        [[1, np.nan], [1, 0]], [[1, 1e300], [1, 0]], [[1j], [1j]], [['1'], ['1']]):
            with self.subTest(x=invalid), self.assertRaises(ValueError):
                fit(invalid, y, w)
        for invalid in (None, [0], [[0], [2]], [0., 2.], [-1, 1], [1, 3], [True, False], [0, True]):
            with self.subTest(y=invalid), self.assertRaises(ValueError):
                fit(x, invalid, w)
        for invalid in (None, [1], [[1], [1]], [0, 1], [-1, 1], [np.nan, 1], [np.inf, 1],
                        [np.inf, -np.inf], [1e308, 1e308], [True, True], ['1', '2'], [1j, 1j]):
            with self.subTest(w=invalid), self.assertRaises(ValueError):
                fit(x, y, invalid)
