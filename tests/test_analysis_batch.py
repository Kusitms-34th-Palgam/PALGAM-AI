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


def test_batch_uses_the_same_result_id_for_the_same_versioned_inputs() -> None:
    run_id = uuid4()
    inputs = Inputs((AnalysisInput("candidate-1", ("observation-2", "observation-1")),))
    results = Results()
    batch = AnalysisBatch(inputs, results, Processor())

    first = batch.run(run_id, rule_version="decision-001", model_version="model-a", prompt_version="prompt-a")
    second = batch.run(run_id, rule_version="decision-001", model_version="model-a", prompt_version="prompt-a")
    changed_rule = batch.run(run_id, rule_version="decision-002", model_version="model-a", prompt_version="prompt-a")

    assert first[0].result_id == second[0].result_id
    assert first[0].result_id != changed_rule[0].result_id


def test_batch_result_id_does_not_collide_when_observation_ids_contain_delimiters() -> None:
    run_id = uuid4()
    first = AnalysisBatch(Inputs((AnalysisInput("candidate-1", ("one,two", "three")),)), Results(), Processor()).run(
        run_id, rule_version="decision-001"
    )
    second = AnalysisBatch(Inputs((AnalysisInput("candidate-1", ("one", "two,three")),)), Results(), Processor()).run(
        run_id, rule_version="decision-001"
    )

    assert first[0].result_id != second[0].result_id
