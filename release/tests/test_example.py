import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "examples"))
import signature_progression as E  # noqa: E402


def test_counts_match_paper():
    for sc, exp in E.EXPECTED.items():
        assert tuple(E.evaluate(sc, v)["joint"]["distinct_signature_count"] for v in E.VIEWS) == exp


def test_e3_unique_binary():
    for sc in E.EXPECTED:
        assert E.evaluate(sc, "E3")["joint"]["unique_binary"]


def test_main_exit_zero():
    assert E.main([]) == 0


def test_s2_signature_sets_match_table5():
    for v in E.VIEWS:
        got = " ".join(sorted(E.letters(x) for x in E.evaluate("S2", v)["joint"]["signatures"]))
        assert got == E.TABLE5_S2[v]
