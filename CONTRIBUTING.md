# Contributing

Thank you for considering a contribution.

## Development setup

```powershell
python -m venv .venv
.\\.venv\\Scripts\\Activate.ps1
python -m pip install -e ".[streamlit]"
python -m pip install pytest
pytest
```

FFmpeg and FFprobe must be available on `PATH`.

## Pull requests

- Keep changes focused and describe the problem and result.
- Add or update tests for behavior changes.
- Do not commit videos, credentials, cookies, API keys, or generated output.
- Run `python -m pytest -q` before submitting.

## Reporting bugs

Use an issue and include operating system, Python version, FFmpeg version, and steps to reproduce.
