"""Voice pipeline: text -> speech (Kokoro TTS, local) -> Ogg Vorbis -> CSound entry in SoundData.xml.
Model files: set VSF_KOKORO_DIR (kokoro-v1.0.onnx, voices-v1.0.bin); see DEPENDENCIES.md."""
import os, subprocess, tempfile
import numpy as np

KOKORO_DIRS = [os.environ.get('VSF_KOKORO_DIR', ''), os.path.join(os.path.dirname(__file__), '..', '..', '..', 'external', 'kokoro'),
               '/home/box/tts/kokoro']
_engine = None

def _kokoro():
    global _engine
    if _engine is None:
        from kokoro_onnx import Kokoro
        for d in KOKORO_DIRS:
            if d and os.path.exists(os.path.join(d, 'kokoro-v1.0.onnx')):
                _engine = Kokoro(os.path.join(d, 'kokoro-v1.0.onnx'), os.path.join(d, 'voices-v1.0.bin')); break
        if _engine is None: raise RuntimeError('Kokoro model not found; set VSF_KOKORO_DIR')
    return _engine

FX_FILTERS = {
    # race voice treatment (MIS-VOICE-07): Protoss speak through a resonant echo, Zerg through a
    # pitched, layered growl; Terran stays human (optional radio). Intelligibility first.
    'protoss': 'rubberband=pitch=0.94,aecho=0.8:0.55:55:0.35,chorus=0.6:0.9:50:0.4:0.25:2',
    'zerg': 'rubberband=pitch=0.72,aecho=0.85:0.6:70:0.4,tremolo=f=9:d=0.35,lowpass=f=5200',
    'terran-radio': 'highpass=f=300,lowpass=f=3400,acompressor',
    'none': '',
}

def synthesize(text, voice='am_michael', speed=1.0, gain_db=3.0, fx='none'):
    """Return Ogg Vorbis bytes (mono 22.05 kHz) and the duration in seconds."""
    samples, sr = _kokoro().create(text, voice=voice, speed=speed, lang='en-us')
    samples = np.asarray(samples, dtype=np.float32)
    peak = float(np.abs(samples).max() or 1.0); samples = samples / peak * 0.89   # normalize: dialogue louder than unit sounds
    import soundfile as sf
    with tempfile.TemporaryDirectory() as td:
        wav, ogg = os.path.join(td, 'a.wav'), os.path.join(td, 'a.ogg')
        sf.write(wav, samples, sr)
        subprocess.run(['ffmpeg', '-loglevel', 'error', '-y', '-i', wav, '-af', 'volume=%sdB,alimiter=limit=0.95' % gain_db,
                        '-ar', '22050', '-ac', '1', '-c:a', 'libvorbis', '-q:a', '5', ogg], check=True)
        return open(ogg, 'rb').read(), len(samples) / sr

def sound_data_xml(lines):
    """lines: list of (sound id, asset path inside the map)."""
    body = ''.join('    <CSound id="%s">\n        <AssetArray File="%s" FacialGroup=""/>\n        <Flags index="Stream" value="1"/>\n'
                   '        <Category value="Dialogue"/>\n        <Volume value="2.000000,2.000000"/>\n    </CSound>\n' % (sid, path) for sid, path in lines)
    return ('<?xml version="1.0" encoding="utf-8"?>\n<Catalog>\n' + body + '</Catalog>\n').encode()
