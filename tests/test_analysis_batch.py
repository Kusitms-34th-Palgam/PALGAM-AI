from __future__ import annotations

from uuid import uuid4

from palgam_ai.application.analysis.run_analysis_batch import AnalysisBatch, AnalysisInput
from palgam_ai.application.analysis.score_candidate import score_candidate


class Inputs:
    def __init__(self, values: tuple[AnalysisInput, ...]) -> None:
        self.values = values

    def load_inputs(self, _run_id: object) -> tuple[AnalysisInput, ...]:
        return self.values


class Results:
    def __init__(self) -> None:
        self.saved = []

    def save_if_absent(self, result: object) -> None:
        self.saved.append(result)


class Processor:
    def process(self, _item: AnalysisInput):
        return score_candidate(()), None


def test_batch_reads_saved_inputs_and_writes_lineage_without_calling_a_collector() -> None:
    run_id = uuid4()
    inputs = Inputs((AnalysisInput("candidate-1", ("observation-1",)),))
    results = Results()

    saved = AnalysisBatch(inputs, results, Processor()).run(run_id, rule_version="decision-001")

    assert len(saved) == 1
    assert saved[0].source_run_id == run_id
    assert saved[0].input_observation_ids == ("observation-1",)
    assert results.saved == list(saved)
