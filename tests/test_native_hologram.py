from math import isfinite, tau
import pytest
from jarvis.native_hologram import reactor_segments


def test_reactor_wireframe_is_finite_and_draws_back_to_front():
    edges = reactor_segments(.4, 24)
    assert len(edges) == 216
    assert edges[0][0] < -.8 < .8 < edges[-1][0]
    assert [edge[0] for edge in edges] == sorted(edge[0] for edge in edges)
    assert all(isfinite(v) and abs(v) < 1.5 for _, a, b in edges for p in (a, b) for v in p)


def test_reactor_spin_changes_geometry_and_wraps():
    a, b = reactor_segments(.2, 24), reactor_segments(.4, 24)
    assert a != b
    c = reactor_segments(.2 + tau, 24)
    # Rounded multisets avoid changing relative sort order of symmetric edges.
    values = lambda seq: sorted(tuple(round(v, 7) for v in (z, *p, *q)) for z, p, q in seq)
    assert values(a) == values(c)
