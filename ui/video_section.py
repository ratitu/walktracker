import streamlit as st

from tracker import video as video_mod


def render_video_section(points, latlng, alts, ts, name, settings, key_prefix):
    """Video replay (Relive-style) section shared by the Open GPX and Trips tabs."""
    st.subheader("Video replay")
    st.caption("Creates a Relive-style MP4 video: your route traced over a 3D terrain map with elevation.")
    if alts is None and settings.get("elevation_source") != "open-elevation":
        st.caption(
            "This track has no elevation data, so the video will use flat terrain. "
            "Enable **Open-Elevation** in Settings for a realistic terrain map."
        )
    if not st.button("Create video replay", key=f"{key_prefix}_create_video", use_container_width=True):
        return

    res = st.selectbox(
        "Video quality",
        options=["Low (fast)", "Medium", "High"],
        index=0,
        key=f"{key_prefix}_video_res",
    )
    sizes = {"Low (fast)": (480, 270), "Medium": (640, 360), "High": (960, 540)}
    width, height = sizes[res]

    progress = st.progress(0.0, text="Preparing video…")
    try:
        path = video_mod.create_replay_video(
            latlng, alts, ts, name, settings, progress=progress, width=width, height=height
        )
    except Exception as exc:
        progress.empty()
        st.error(f"Could not create the video: {exc}")
        return

    progress.empty()
    st.success("Video ready!")
    st.video(path)
    with open(path, "rb") as fh:
        data = fh.read()
    fname = (name or "track").replace(" ", "_") + ".mp4"
    st.download_button(
        "Download MP4",
        data=data,
        file_name=fname,
        mime="video/mp4",
        key=f"{key_prefix}_download_video",
        use_container_width=True,
    )
