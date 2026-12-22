"""Run the sample promotions in corpus/ and compare with their labels."""

from pathlib import Path

import pytest
import yaml

from fairclear import Regime, check

CORPUS = yaml.safe_load(
    (Path(__file__).parent.parent / "corpus" / "promotions.yaml").read_text(encoding="utf-8")
)


def test_corpus_is_not_empty_and_ids_are_unique():
    ids = [promo["id"] for promo in CORPUS]
    assert len(ids) >= 20
    assert len(ids) == len(set(ids))


@pytest.mark.parametrize("promo", CORPUS, ids=[promo["id"] for promo in CORPUS])
def test_corpus_promotion(promo):
    found = {f.rule_id for f in check(promo["text"], [Regime(promo["regime"])]).findings}
    if promo.get("known_gap"):
        assert set(promo["actual"]) != set(promo["expected"])
        assert found == set(promo["actual"]), "known gap changed: update the corpus"
    else:
        assert found == set(promo["expected"])
