# Novelfire Downloader

Local CLI for exporting Novelfire chapter ranges into EPUB files for offline iPhone reading.

See [docs/implementation-spec.md](docs/implementation-spec.md) for the implementation contract.

## Setup

```bash
brew install uv
uv python install 3.12
uv sync
uv run playwright install chromium
```

## Usage

```bash
uv run novelfire login
uv run novelfire export reverend-insanity --from 742 --to 760
uv run novelfire export reverend-insanity --from 742 --to 760 --local-html local-html/reverend-insanity
uv run novelfire inspect reverend-insanity --chapter 742
uv run novelfire cache list
```
