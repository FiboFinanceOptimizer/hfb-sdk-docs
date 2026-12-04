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

The script builds with `--strict`. Without `--publish` it only writes the local
HTML. With `--publish` it requires a clean `main` checkout and pushes `main`;
it does not create commits or push any other branch.

## Automatic publication

Push documentation changes to `main` normally:

```bash
git add docs/pages
git commit -m "Update strategy guide"
git push origin main
```

GitHub Actions installs the pinned dependencies, builds with `--strict`, and
publishes the generated HTML through GitHub Pages. Pull requests validate the
site without deploying it. You can also run the documentation workflow manually
from Actions. Failed builds do not replace the current website.

Pages source: **GitHub Actions**. The old `gh-pages` branch is retained as
history but is no longer the publishing source. The workflow uses its built-in
token with Pages permissions; no PAT is stored in the repository. Each build
also uploads the compiled HTML as the `github-pages` artifact for offline use.

## Structure

- `docs/pages/`: guide and local CSS/JavaScript assets.
- `docs/mkdocs.yml`: navigation, theme and public site URL.
- `docs/requirements.txt`: pinned documentation dependencies.
- `scripts/publish.py`: local build and optional publication.

The SDK remains distributed separately. Documentation-only changes can be
published without rebuilding the FPGA or compiling a strategy.
