install:
	pip install -e .[dev] 2>/dev/null || pip install -e .

test:
	pytest -q

verify:
	python -m cli.main verify

doctor:
	python -m cli.main doctor

sync-map:
	python scripts/sync_feature_map.py

preflight:
	python scripts/agent_preflight.py

demo:
	python -m cli.main run "Compare vLLM, SGLang and TensorRT-LLM for LLM inference" --mock --strategy optimized
