set shell := ["zsh", "-cu"]

outdir := "/tmp/paper_dl_batch"

fetch *sources:
    uv run python -m paper_dl.batch {{ sources }} -O "{{ outdir }}"

refetch *sources:
    uv run python -m paper_dl.batch {{ sources }} -O "{{ outdir }}" --force


cookies:
    uv run python -c 'from paper_dl.batch import default_target_url; from paper_dl.util.cookie_cache import capture_session_interactive; capture_session_interactive(default_target_url())'
