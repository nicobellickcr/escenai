PY := .venv/bin/python

EARSHOT := git+https://github.com/Leonxlnx/earshot@4ac3d2ac2b151e1c23376f9ce7f3047a17050013

.PHONY: setup check sfx-env
setup:
	python3 -m venv .venv && $(PY) -m pip install -q -r requirements.txt

check:
	$(PY) -m ruff format tools tests longform
	$(PY) -m ruff check tools tests longform
	$(PY) -m mypy tools tests longform
	$(PY) -m pytest -q

# earshot pinned at a reviewed SHA, without its torch/transformers deps (only the SFX bank is used)
sfx-env:
	python3 -m venv .venv-earshot && .venv-earshot/bin/pip install -q -r requirements-earshot.txt \
	  && .venv-earshot/bin/pip install -q --no-deps "$(EARSHOT)" && .venv-earshot/bin/earshot sfx list | head -1
