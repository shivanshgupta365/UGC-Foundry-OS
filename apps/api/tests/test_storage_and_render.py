import io
import subprocess
from pathlib import Path

import pytest

from ugc_foundry.rendering import _fallback_ffmpeg, inspect_media
from ugc_foundry.storage import LocalFileStorage


def test_local_storage_hashes_and_blocks_traversal(tmp_path: Path):
    storage = LocalFileStorage(root=tmp_path)
    key, digest = storage.save(io.BytesIO(b"foundry"), suffix=".txt")
    assert storage.open(key).read() == b"foundry"
    assert len(digest) == 64
    with pytest.raises(ValueError):
        storage.open("../../etc/passwd")


def test_ffmpeg_fallback_creates_valid_h264_aac(tmp_path: Path):
    output = tmp_path / "fallback.mp4"
    audio = tmp_path / "audible.wav"
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=440:sample_rate=48000:duration=2",
            "-ac",
            "2",
            str(audio),
        ],
        check=True,
        capture_output=True,
    )
    _fallback_ffmpeg(
        output,
        duration=2,
        title="UGC Foundry smoke",
        width=270,
        height=480,
        audio=audio,
    )
    metadata = inspect_media(output)
    assert metadata["video_codec"] == "h264"
    assert metadata["audio_codec"] == "aac"
    assert metadata["width"] == 270
    assert metadata["height"] == 480
    assert 1.8 <= metadata["duration"] <= 2.2
