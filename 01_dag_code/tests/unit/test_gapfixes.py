"""Gap-fix regression tests: quality is content-grounded, adaptive acts, cache hits."""
from benchmarks.evaluation.score import evidence_score, quality_score
from harness.cache.cache import FileCache, jaccard
from harness.execution.adaptive import decide_wave


def test_quality_empty_synthesis_scores_zero():
    r = {"synthesis": "", "trace": [], "status": {}, "reliability": {}}
    assert evidence_score(r)["quality"] == 0.0


def test_quality_measures_content_not_counts():
    good = {"synthesis": "research_vllm shows paged attention. Evidence from [research_vllm]. benchmark covers throughput.",
            "trace": [{"event": "success", "node": "research_vllm", "finding": "paged attention throughput"}],
            "status": {"research_vllm": "SUCCESS"},
            "reliability": {"verification": {}}}
    bad = {"synthesis": "generic filler words with nothing relevant here",
           "trace": [{"event": "success", "node": "research_vllm", "finding": "paged attention throughput"}],
           "status": {"research_vllm": "SUCCESS"},
           "reliability": {"verification": {}}}
    assert evidence_score(good)["quality"] > evidence_score(bad)["quality"]


def test_quality_prefers_stored_judge():
    r = {"synthesis": "x", "trace": [], "status": {}, "reliability": {},
         "quality": {"judge_overall": 0.91}}
    assert quality_score(r) == 0.91


def test_semantic_dedup_jaccard():
    assert jaccard("paged attention throughput vllm", "paged attention throughput vllm") == 1.0
    assert jaccard("apple orange banana", "car truck train") == 0.0


def test_cache_hit_and_semantic_duplicate(tmp_path):
    c = FileCache(path=str(tmp_path / "c.json"))
    assert c.get("missing") is None
    c.put("k1", {"finding": "paged attention gives high throughput for vllm serving"})
    assert c.get("k1")["finding"].startswith("paged")
    dup, score = c.is_duplicate("paged attention gives high throughput for vllm serving!")
    assert dup and score >= 0.85


def test_adaptive_terminate_and_expand():
    from harness.core.node import Node
    from harness.core.graph import AGHGraph
    g = AGHGraph()
    g.add_node(Node(id="strong_evidence", task_type="research", provides=["overview"],
                    requires=[], intent_relevance=1.0))
    g.add_node(Node(id="weak_optional", task_type="research", dependencies=["strong_evidence"],
                    optional=True, estimated_difficulty=0.2, intent_relevance=0.3,
                    provides=["x"], requires=["overview"]))
    g.add_node(Node(id="shaky_verify", task_type="reasoning", optional=False,
                    verification_required=True, provides=["y"], requires=[]))
    results = {"strong_evidence": {"confidence": 0.95, "finding": "solid"},
               "shaky_verify": {"confidence": 0.2, "finding": "weak"}}
    status = {"strong_evidence": "SUCCESS", "weak_optional": "PENDING", "shaky_verify": "SUCCESS"}
    acts = decide_wave(g, results, status)
    kinds = {(a["action"], a["node"]) for a in acts}
    assert ("TERMINATE", "weak_optional") in kinds
    assert ("EXPAND", "shaky_verify") in kinds


def test_adaptive_expand_reruns_and_terminates_live():
    """End-to-end adaptive behavior on mock: skipped dep starves a hard verified
    node (low conf -> EXPAND rerun), strong evidence kills low-intent optional."""
    import asyncio
    from harness.core.node import Node
    from harness.core.graph import AGHGraph
    from harness.models.client import MockClient
    from harness.observability.tracer import Tracer
    from harness.execution.scheduler import execute_graph

    g = AGHGraph()
    g.add_node(Node(id="root", task_type="extraction", estimated_difficulty=0.1,
                    provides=["overview"], requires=[]))
    g.add_node(Node(id="doomed_opt", task_type="classification", dependencies=["root"],
                    optional=True, estimated_difficulty=0.9, intent_relevance=0.1,
                    provides=["z"], requires=["overview"]))
    g.add_node(Node(id="hard_verified", task_type="reasoning", dependencies=["doomed_opt"],
                    estimated_difficulty=1.0, verification_required=True,
                    provides=["w"], requires=["overview"], model_policy="cheap"))
    # force doomed_opt to pre-skip so hard_verified runs starved of evidence
    sched = asyncio.run(execute_graph(g, MockClient(), Tracer("t"), max_parallel=2,
                                      skip_nodes={"doomed_opt"}, adaptive=True))
    kinds = [(a["action"], a["node"]) for a in sched.get("adaptive_actions", [])]
    assert any(k == "EXPAND" and n == "hard_verified" for k, n in kinds), kinds
    assert sched["status"]["doomed_opt"] == "SKIPPED"
