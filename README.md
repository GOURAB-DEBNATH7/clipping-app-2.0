# ClipForge

ClipForge is a Python toolkit and Streamlit app for turning videos into short-form clips.

It supports manual timestamps and heuristic or Anthropic-assisted highlight detection,
then crops and cuts clips with FFmpeg.

## Installation

```powershell
python -m venv .venv
.\\.venv\\Scripts\\Activate.ps1
python -m pip install -e ".[streamlit]"
```

FFmpeg and FFprobe must be available on `PATH`.

## Streamlit app

```powershell
streamlit run app.py
```

## CLI

```powershell
clipforge "https://youtu.be/VIDEO_ID" --auto 5 --vertical --out clips
clipforge "video.mp4" --clips "0:30-1:15,2:00-2:45" --vertical
```

Set `ANTHROPIC_API_KEY` to enable Anthropic-assisted highlight selection.
You may instead set `COOKIES_BROWSER` to a supported browser name.
Do not commit a browser cookie export.

## Troubleshooting

- **`ffmpeg not found`**: Install FFmpeg, make sure both `ffmpeg` and `ffprobe` are
  on `PATH`, and restart the terminal before running ClipForge again.
- **Auto mode cannot find highlights**: Auto mode needs a transcript. If the source
  video has no available transcript, use manual timestamps instead.
- **Highlight selection uses heuristics**: Set `ANTHROPIC_API_KEY` to enable
  Anthropic-assisted selection. Without it, ClipForge uses its heuristic fallback.
- **YouTube download is blocked**: For videos your account can access, set
  `COOKIES_BROWSER` to a browser supported by yt-dlp. Never commit exported cookies.

## Development

```powershell
python -m pip install -e ".[streamlit]"
python -m pip install pytest
pytest
```

## License

MIT License. See [LICENSE](LICENSE).

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). Please report security issues according to [SECURITY.md](SECURITY.md).
