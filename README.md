# HFB SDK Documentation

Public documentation for the HFB SDK 0.0.14 strategy API.

**Read online:** https://fibofinanceoptimizer.github.io/hfb-sdk-docs/

This repository contains documentation sources and their website publishing
script. The SDK executable, compiler, xclbin, local configuration, simulator,
strategy builds and execution logs are not included.

## Build and read offline

```bash
python3 -m venv docs/.venv
docs/.venv/bin/python -m pip install -r docs/requirements.txt
docs/.venv/bin/python scripts/publish.py
```

Open `docs/site/index.html`. The compiled site includes offline search.

## Publish

```bash
docs/.venv/bin/python scripts/publish.py --publish
```

The script builds with `--strict` and then publishes only the compiled HTML to
`gh-pages`. It does not switch or modify your source branch. Pushes are normal
fast-forward updates: a concurrent publication is rejected rather than forced.
GitHub Pages is configured to serve `gh-pages` from `/`; it automatically
updates after the publish command. A source-only push to `main` does not rebuild
the site: run the publish command after editing the Markdown.

No workflow files or extra token are required. Your Git authentication must
have normal write access to this repository. To automate source builds in
GitHub Actions later, the publisher credential will need workflow permission.

## Structure

- `docs/pages/`: guide and local CSS/JavaScript assets.
- `docs/mkdocs.yml`: navigation, theme and public site URL.
- `docs/requirements.txt`: pinned documentation dependencies.
- `scripts/publish.py`: local build and optional publication.

The SDK remains distributed separately. Documentation-only changes can be
published without rebuilding the FPGA or compiling a strategy.
