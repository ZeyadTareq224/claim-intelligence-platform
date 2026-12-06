import json
from importlib.resources import files

import pytest

from app.ai.retrieval.evaluation import metrics


def test_metrics_use_fixed_precision_denominator_and_first_relevant_rank():
    assert metrics(["irrelevant", "a", "b", "c"], ["a", "c"]) == {
        "recall_at_3": 0.5, "recall_at_5": 1.0, "precision_at_3": 1 / 3, "mrr": 0.5}
    assert metrics([], ["a"]) == {"recall_at_3": 0, "recall_at_5": 0, "precision_at_3": 0, "mrr": 0}
    with pytest.raises(ValueError):
        metrics([], [])


def test_dataset_has_stable_synthetic_labels():
    data = json.loads(files("app.ai.retrieval").joinpath("evaluation_data.json").read_text())
    labels = [block["id"] for block in data["blocks"]]
    assert len(labels) == len(set(labels))
    assert len(data["questions"]) >= 12
    assert all(question["query"] and set(question["relevant"]) <= set(labels) and question["relevant"]
               for question in data["questions"])
