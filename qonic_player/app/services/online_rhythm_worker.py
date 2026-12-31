"""Isolated memory input. No media, digest, personal identifier or result file on disk."""
import hashlib
from io import BytesIO
import json
import os
from pathlib import Path
import sys
from threading import Thread
import time


def _on_disconnect():
    # Observe EOF on the actual Python worker, including behind a Windows venv
    # launcher. Parent shutdown and cancellation both close the control pipe.
    if os.name == "nt":
        # A blocking CRT read on fd 0 can deadlock native DLL imports.
        import ctypes
        import msvcrt
        handle = ctypes.c_void_p(msvcrt.get_osfhandle(0))
        ctypes.windll.kernel32.ReadFile(handle, ctypes.byref(ctypes.c_char()), 1,
                                        ctypes.byref(ctypes.c_ulong()), None)
    else:
        os.read(0, 1)
    os._exit(2)


def _read_mono(audio):
    import numpy as np

    # Beat This! and spectral flux both average channels. Do it once in
    # bounded blocks instead of retaining full-length stereo during inference.
    pcm = np.empty((audio.frames, 1), dtype=np.float32)
    for start in range(0, audio.frames, 65536):
        dest = pcm[start:start + 65536, 0]
        block = audio.read(len(dest), dtype="float32", always_2d=True)
        if len(block) != len(dest):
            raise ValueError("Inconsistent decoded length")
        block.mean(axis=1, dtype=np.float32, out=dest)
    if len(audio.read(1)):
        raise ValueError("Inconsistent decoded length")
    return pcm


class _PagedInput:
    """libsndfile virtual I/O with one cached page, including backward seeks."""

    def __init__(self, size, page_size):
        self.size, self.page_size = size, page_size
        self.position, self.index, self.block = 0, -1, b""
        self._next = 0
        self._sha = hashlib.sha256()

    def tell(self):
        return self.position

    def seek(self, offset, whence=0):
        target = (0, self.position, self.size)[whence] + offset
        if target < 0:
            raise ValueError("Invalid seek")
        self.position = target
        return target

    def _request(self, index):
        sys.stdout.buffer.write(b"@%d\n" % index)
        sys.stdout.buffer.flush()
        length = min(self.page_size, self.size - index * self.page_size)
        block = sys.stdin.buffer.read(length)
        if len(block) != length:
            raise EOFError("Incomplete analysis input")
        return block

    def _load(self, index):
        # Hash the entire encoded recording in order, even if the codec skips
        # metadata, seeks to a footer first or reads a range more than once.
        if index < self._next:
            self.block = self._request(index)
        while self._next <= index:
            self.block = self._request(self._next)
            self._sha.update(self.block)
            self._next += 1
        self.index = index

    def readinto(self, buffer):
        view = memoryview(buffer).cast("B")
        count = 0
        while count < len(view) and self.position < self.size:
            index, offset = divmod(self.position, self.page_size)
            if index != self.index:
                self._load(index)
            n = min(len(view) - count, len(self.block) - offset)
            view[count:count+n] = memoryview(self.block)[offset:offset+n]
            self.position += n
            count += n
        return count

    def digest(self):
        last = (self.size - 1) // self.page_size
        if self._next <= last:
            self._load(last)
        return self._sha.hexdigest()


def main():
    start = time.process_time()
    checkpoint = Path(sys.argv[1])
    size = int(sys.argv[2])
    # A player already running during a source update uses the previous CLI.
    seconds = int(sys.argv[3]) if len(sys.argv) > 3 else None
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from online_limits import MAX_ANALYSIS_BYTES, MAX_ANALYSIS_SECONDS, MAX_DECODE_SECONDS

    if (not sys.flags.isolated or not 0 < size <= MAX_ANALYSIS_BYTES
            or (seconds is not None and not 0 < seconds <= MAX_ANALYSIS_SECONDS)):
        raise ValueError("Invalid input")
    if sys.argv[4:] == ["--pages"]:
        from online_limits import PAGE
        data = _PagedInput(size, PAGE)
    else:
        # Keep the earlier worker protocol readable.
        data = BytesIO(sys.stdin.buffer.read(size))
        if len(data.getbuffer()) != size:
            return 2
    import soundfile as sf

    with sf.SoundFile(data) as audio:
        rate = audio.samplerate
        codec = audio.format
        depth = {"PCM_16": 16, "PCM_24": 24}.get(audio.subtype, 0) if codec == "FLAC" else 0
        if (codec not in ("MP3", "FLAC") or (codec == "FLAC" and not depth) or rate not in (32000, 44100, 48000)
                or audio.channels not in (1, 2) or not 0 < audio.frames <= rate * MAX_DECODE_SECONDS
                or (seconds is not None and abs(audio.frames / rate - seconds) > 1.1)):
            raise ValueError("Unsupported audio")
        channels = audio.channels
        pcm = _read_mono(audio)
    digest = data.digest() if isinstance(data, _PagedInput) else hashlib.sha256(data.getbuffer()).hexdigest()
    if isinstance(data, _PagedInput):
        sys.stdout.buffer.write(b"@done\n")
        sys.stdout.buffer.flush()
    del audio, data
    Thread(target=_on_disconnect, daemon=True).start()
    from rhythm_phase12.sidecar import check_model, infer
    check_model(checkpoint)
    grid = infer(checkpoint, pcm, rate, digest)
    print(json.dumps(dict(grid=grid, cpu=time.process_time()-start,
                          rate=rate, codec=codec, depth=depth, channels=channels, pcm_bytes=pcm.nbytes),
                     allow_nan=False, separators=(",", ":")), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
