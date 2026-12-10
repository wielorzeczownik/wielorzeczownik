from __future__ import annotations

import pytest

from neocard.constants import BAR_CELLS
from neocard.panel import RULE_TAIL, _rule


@pytest.mark.parametrize("title", ["ab@github", "Languages", "x" * 80])
def test_rule_ends_where_the_usage_bar_ends(title: str) -> None:
    width = sum(len(span.text) for span in _rule(title))
    assert width == max(BAR_CELLS, len(f"{title} {RULE_TAIL}"))
