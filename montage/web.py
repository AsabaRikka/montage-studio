from __future__ import annotations
import argparse
from contextlib import contextmanager
from functools import partial
from http.server import ThreadingHTTPServer
import os
from pathlib import Path
from montage.runtime import ROOT, binary
from montage.server.workbench import Workbench
from montage.server.http import HOST, Handler


@contextmanager
def data_lock(folder):
    folder.mkdir(parents=True, exist_ok=True)
    with (folder/'server.lock').open('a+b') as lock:
        lock.seek(0)
        try:
            if os.name == 'nt':
                import msvcrt
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise RuntimeError('这个 Web 数据目录已被另一个实例使用。') from exc
        yield


def main():
    parser = argparse.ArgumentParser(description='启动混剪工坊 Web 工作台')
    parser.add_argument('--port', type=int, default=17865)
    parser.add_argument('--data-dir', type=Path, default=ROOT/'data-web'/'workbench')
    args = parser.parse_args()
    folder = args.data_dir.resolve()
    try:
        for name in ('ffmpeg', 'ffprobe'):
            binary(name)
        # Keep Web state separate even when a desktop data override is configured.
        desktop = Path(os.environ.get('MONTAGE_DATA_DIR', ROOT/'data')).resolve()
        if any(folder.is_relative_to(p) or p.is_relative_to(folder) for p in (desktop, ROOT/'data')):
            raise RuntimeError('Web 数据目录须与桌面版数据目录分开。')
        with data_lock(folder):
            app = Workbench(folder)
            with ThreadingHTTPServer((HOST, args.port), partial(Handler, app)) as server:
                print(f'混剪工坊 Web：http://{HOST}:{server.server_port}/', flush=True)
                try:
                    server.serve_forever()
                except KeyboardInterrupt:
                    pass
                finally:
                    app.shutdown()
    except (RuntimeError, OSError, OverflowError) as exc:
        parser.exit(1, f'Web 工作台未能启动：{exc}\n')


if __name__ == '__main__':
    main()
