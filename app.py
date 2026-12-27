"""Streamlit UI for the clip maker. Run: streamlit run app.py"""
import tempfile
from pathlib import Path

import streamlit as st

from clipforge import core as clipper

st.set_page_config(page_title="Clip Maker", page_icon="✂️", layout="centered")
st.title("✂️ YouTube Clip Maker")
st.caption("Paste a link, get clips. Only use videos you have the rights to clip.")

url = st.text_input("YouTube link", placeholder="https://www.youtube.com/watch?v=...")
mode = st.radio("Mode", ["Auto (find highlights)", "Manual timestamps"], horizontal=True)

manual_text, n_clips, min_len, max_len = "", 5, 20, 60
if mode.startswith("Auto"):
    c1, c2, c3 = st.columns(3)
    n_clips = c1.number_input("Number of clips", 1, 20, 5)
    min_len = c2.number_input("Min length (s)", 5, 300, 20)
    max_len = c3.number_input("Max length (s)", 10, 600, 60)
else:
    manual_text = st.text_area(
        "One clip per line: start-end [title]",
        placeholder="0:30-1:15 Intro hook\n2:00-2:45 Best tip",
    )

vertical = st.checkbox("Vertical 9:16 (Shorts / Reels / TikTok)")

if st.button("Generate clips", type="primary", disabled=not url):
    out_dir = Path(tempfile.mkdtemp(prefix="clips_"))
    try:
        manual = clipper.parse_manual(manual_text) if not mode.startswith("Auto") else None
        if manual is not None and not manual:
            st.error("Add at least one timestamp range.")
            st.stop()
        with st.status("Working...", expanded=True) as status:
            results = clipper.make_clips(
                url, out_dir, manual, int(n_clips), int(min_len), int(max_len),
                vertical, progress=lambda m: st.write(m),
            )
            status.update(label="Done!", state="complete")
        st.session_state["results"] = results
    except Exception as e:
        st.error(f"{type(e).__name__}: {e}")

for i, (clip, path) in enumerate(st.session_state.get("results", []), 1):
    st.divider()
    st.subheader(clip.title or f"Clip {i}")
    st.caption(f"{clipper.fmt_ts(clip.start)} – {clipper.fmt_ts(clip.end)}  " + (f"· {clip.reason}" if clip.reason else ""))
    st.video(str(path))
    st.download_button("Download", path.read_bytes(), file_name=path.name, mime="video/mp4", key=f"dl{i}")
