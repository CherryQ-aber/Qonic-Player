"""Standalone CPU analysis entry point for the isolated inference interpreter."""
from pathlib import Path
import hashlib
import importlib.metadata
import json
import sys

# The standalone process must leave the installed engine directory read-only.
if __name__ == "__main__":
    sys.dont_write_bytecode = True

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from rhythm_phase12.beat_timeline import BeatTimeline, MODEL_SHA, validate_times
from rhythm_phase12.beat_grid_resolver import resolve
from rhythm_phase12.grid_evidence import audio_evidence


def digest(path):
    with Path(path).open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def main():
    import soundfile as sf

    audio, checkpoint, output = map(Path, sys.argv[1:])
    check_model(checkpoint)
    with audio.open("rb") as file:
        source_hash = hashlib.file_digest(file, "sha256").hexdigest()
        file.seek(0)
        with sf.SoundFile(file) as source:
            rate = source.samplerate
            pcm = source.read(dtype="float32", always_2d=True)
    payload = infer(checkpoint, pcm, rate, source_hash)
    if digest(audio) != source_hash:
        raise ValueError("Audio changed during analysis")
    output.write_text(json.dumps(payload, allow_nan=False), encoding="utf-8")


def check_model(checkpoint):
    import torch
    if importlib.metadata.version("beat-this") != "1.1.0":
        raise ValueError("Beat This! 1.1.0 required")
    if digest(checkpoint) != MODEL_SHA["final0"]:
        raise ValueError("Unrecognized final0 checkpoint")
    torch.set_num_threads(4)


def infer(checkpoint, pcm, rate, source_hash):
    from beat_this.inference import Audio2Beats
    duration = len(pcm) / rate
    if duration <= 0:
        raise ValueError("Empty audio")
    model = Audio2Beats(checkpoint_path=str(checkpoint), device="cpu", dbn=True)
    beats, downbeats = model(pcm, rate)
    raw = BeatTimeline(validate_times(beats.tolist(), duration),
                       validate_times(downbeats.tolist(), duration))
    if len(raw.beats) < 2 or not set(raw.downbeats).issubset(raw.beats):
        raise ValueError("Invalid raw rhythm timeline")
    grid = resolve(raw, duration, audio_evidence(pcm, rate))
    payload = grid.payload(source_hash)
    payload.update({"audio_duration_seconds": duration,
                    "checkpoint_sha256": MODEL_SHA["final0"],
                    "raw_beats_seconds": raw.beats,
                    "raw_downbeats_seconds": raw.downbeats})
    return payload


if __name__ == "__main__":
    main()
