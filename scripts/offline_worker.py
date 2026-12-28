"""Isolated offline speech/legacy separation process. No network or model discovery."""
import os
from pathlib import Path
import sys

os.environ.update(HF_HUB_OFFLINE='1', TRANSFORMERS_OFFLINE='1', HF_HUB_DISABLE_TELEMETRY='1')


def main():
    models = Path(sys._MEIPASS)/'models'
    action, src, dest, *params = sys.argv[1:]
    if action == '--transcribe':
        from montage.subtitles.captions import transcribe
        transcribe(Path(src),Path(dest),models/'small',*params)
    elif action == '--separate' and not params:
        from montage.audio.separation import separate
        separate(Path(src),Path(dest),models/'separation/UVR-MDX-NET-Inst_HQ_3.onnx')
    else:
        raise ValueError('未知离线操作')


if __name__=='__main__':
    main()
