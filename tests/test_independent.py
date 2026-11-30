"""The engine against an independent implementation of DG 11, the AISC strength checks and the carbon take-off."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'tools'))

import independent_check as ic  # noqa: E402


def test_engine_matches_independent_calculation():
    rows, fails, _ = ic.run(verbose=False)
    assert len(rows) > 400
    assert not fails, '\n'.join(fails)
