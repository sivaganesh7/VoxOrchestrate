import json
from pathlib import Path

from vox.models import Details


def test_training_samples_match_schema_and_cover_both_languages():
    samples = [
        json.loads(line)
        for line in Path("data/training.jsonl").read_text(encoding="utf-8").splitlines()
    ]
    assert len(samples) == 10
    labels = [Details.model_validate(sample["output"]) for sample in samples]
    assert {label.language for label in labels} == {"en", "hi"}
    assert {label.intent for label in labels} == {"continue", "cancel", "opt_out"}
    assert any(label.urgent for label in labels)
    assert any(label.ambiguous for label in labels)
