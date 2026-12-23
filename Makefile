PY := .venv/bin/python
CASE ?= case-01

.PHONY: setup up down record investigate eval test
setup:        ## create .venv and install everything
	python3 -m venv .venv
	$(PY) -m pip install -q -e ".[dev]"
up:           ## start the demo shop at http://127.0.0.1:8000
	docker compose up -d --build
down:         ## stop the shop and delete its data
	docker compose down -v
record:       ## break the shop and save a fresh case (about 2 minutes)
	$(PY) -m lab.record $(CASE)
investigate:  ## run the agent on one case (uses your API key)
	$(PY) -m investigator $(CASE)
eval:         ## score the agent and the baseline on the hard cases with a light model; stops at about $3
	$(PY) -m evals --set hard --model claude-haiku-5-5 --max-usd 3
test:         ## unit tests, plus one scripted end-to-end run; free, no key needed
	$(PY) -m pytest -q
