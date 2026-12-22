from __future__ import annotations

import pytest

from scripts.revision import lint_submission_language as lint


def _rule(rule_id: str) -> lint.Rule:
    return next(rule for rule in lint.RULES if rule.rule_id == rule_id)


@pytest.mark.parametrize(
    "label",
    (
        "Linear/BLUE",
        "linear / BLUE",
        "covariance BLUE",
        "covariance-based BLUE",
        "BLUE reconstruction",
    ),
)
def test_ambiguous_blue_labels_are_rejected(label: str) -> None:
    assert _rule("ambiguous-blue-label").pattern.search(label) is not None


@pytest.mark.parametrize(
    "label",
    (
        "train-only shrinkage-covariance sample-LMMSE predictor",
        "strict graph-bandlimited least squares",
        "Laplacian/Tikhonov graph reconstruction",
        "Gauss--Markov BLUE under a frozen noise covariance",
    ),
)
def test_precise_estimator_labels_are_not_rejected(label: str) -> None:
    assert _rule("ambiguous-blue-label").pattern.search(label) is None
