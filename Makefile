PY := .venv/bin/python

EARSHOT := git+https://github.com/Leonxlnx/earshot@4ac3d2ac2b151e1c23376f9ce7f3047a17050013

.PHONY: setup check sfx-env leak-scan
setup:
	python3 tools/setup.py

check:
	$(PY) -m ruff format tools tests longform
	$(PY) -m ruff check tools tests longform
	$(PY) -m mypy tools tests longform
	$(PY) -m pytest -q

# before a PR: secrets, private paths and private terms (local terms file). Kept out of `check` on purpose:
# members have no private terms file, and their own series content must never fail CI.
leak-scan:
	$(PY) -m tools.leak_scan

# earshot pinned at a reviewed SHA, without its torch/transformers deps (only the SFX bank is used)
sfx-env:
	python3 tools/setup.py --only-sfx
