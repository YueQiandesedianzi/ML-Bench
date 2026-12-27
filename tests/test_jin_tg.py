"""Check the local Jin Tg demo without redistributing the paper's data."""
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

from scripts import jin_tg


class JinTgTests(unittest.TestCase):
    def test_foreign_workbook_rejected(self):
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            jin_tg.load(Path(__file__))

    def test_search_holds_out_originals_only(self):
        extra = np.zeros(130, dtype=bool)
        extra[::15] = True
        train, test = jin_tg.row_split(extra)
        self.assertEqual((len(train), test.sum()), (96, 25))
        self.assertFalse(test[train].any())
        self.assertFalse(extra[train].any())
        self.assertFalse(test[extra].any())

    def test_paired_splits_are_disjoint_and_supplements_never_enter_test(self):
        # Repeated base inputs have different process features. One extra matches an original.
        x = np.zeros((62, 33))
        x[:60, 0] = np.repeat(np.arange(30), 2)
        x[60:, 0] = [4, 30]
        x[:, 3] = np.arange(len(x))
        y = np.where(x[:, 0] % 3 == 0, 290.0, 240.0)
        extra = np.arange(len(x)) >= 60
        splits = list(jin_tg.splits(x, y, extra))
        self.assertEqual(len(splits), 100)
        for _, test in splits:
            self.assertEqual(test.sum(), 12)
            self.assertFalse(test[extra].any())
            self.assertNotIn(4, x[test, 0])
            self.assertFalse(set(x[test, 0]) & set(x[~test, 0]))

        # Inspect just one lightweight run, including feature widths and sample weights.
        estimator = mock.Mock()
        estimator.predict.return_value = np.zeros(12)
        with mock.patch.object(jin_tg, "splits", return_value=splits[:1]), \
             mock.patch.object(jin_tg, "GradientBoostingRegressor", return_value=estimator):
            jin_tg.evaluate(x, y, extra)
        calls = estimator.fit.call_args_list
        self.assertEqual([c.args[0].shape for c in calls], [(48, 22), (48, 24), (48, 31), (48, 33), (50, 33), (50, 33)])
        self.assertTrue(all(c.kwargs["sample_weight"] is None for c in calls[:5]))
        np.testing.assert_array_equal(calls[5].kwargs["sample_weight"], np.where(calls[5].args[1] > 273.15, 15, 1))
