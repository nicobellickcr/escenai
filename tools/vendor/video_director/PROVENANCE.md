# Vendored: video-director `qa_video.py`

- Source: https://github.com/win4r/video-director @ `02d1912` (2026-11-07), file `video-director/scripts/qa_video.py`
- License: MIT (copy in `LICENSE`, © 2026 win4r)
- Vetting: reviewed before vendoring: no network calls; only subprocesses are `ffmpeg`/`ffprobe`.
- Kept byte-identical (sha256 `9a16bad723ea7b72bfbf65dbb9bfe95ba8841b66b74e16266206ade748ede210`); excluded from our ruff/mypy. Our rules live in `tools/qa_render.py`, which wraps it.
- Upgrade: re-read the diff at a new SHA, re-run `tools/qa_render.py` on the last episode, compare reports.
