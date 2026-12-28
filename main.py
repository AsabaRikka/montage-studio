import sys
import multiprocessing
from pathlib import Path


def main():
    multiprocessing.freeze_support()
    if '--screenshot' in sys.argv:
        import os
        target = Path(sys.argv[sys.argv.index('--screenshot') + 1]).resolve()
        os.environ.setdefault('MONTAGE_DATA_DIR', str(target.parent / (target.stem + '_diagnostic_data')))
    if len(sys.argv)>1:
        mode=sys.argv[1]
        if getattr(sys,'frozen',False) and mode not in ('--studio-test','--screenshot','--self-test','--run-batch'):
            raise ValueError('旧界面诊断请使用源码环境，离线识别请在批量处理中使用。')
        if mode=='--studio-test':
            from montage.diagnostics.studio import verify
            return verify(Path(sys.argv[2]).resolve())
        if mode=='--banner-test':
            import os
            folder = Path(sys.argv[2]).resolve()
            os.environ['MONTAGE_DATA_DIR'] = str(folder/'diagnostic_data')
            from montage.diagnostics.banner import verify
            return verify(folder)
        if mode=='--quick-test':
            import os
            os.environ.setdefault('MONTAGE_DATA_DIR',str(Path(sys.argv[2]).resolve()/'diagnostic_data'))
            if '--naming-only' in sys.argv:
                from montage.diagnostics.namingtest import verify
                return verify(Path(sys.argv[2]))
            if '--layout-only' in sys.argv:
                from montage.diagnostics.quicktest import verify_layout
                return verify_layout(Path(sys.argv[2]))
            from montage.diagnostics.quicktest import verify
            return verify(Path(sys.argv[2]))
        if mode=='--transcribe':
            from montage.subtitles.captions import transcribe
            transcribe(Path(sys.argv[2]),Path(sys.argv[3]),Path(sys.argv[4]),sys.argv[5],sys.argv[6])
            return 0
        if mode=='--separate':
            from montage.audio.separation import separate
            separate(Path(sys.argv[2]),Path(sys.argv[3]),Path(sys.argv[4]))
            return 0
        if mode=='--run-batch':
            from montage.export.service import run_batch
            from montage.runtime import write_json
            result=run_batch(sys.argv[2],retry=True)
            if len(sys.argv)>3:
                write_json(Path(sys.argv[3]),result)
            return 1 if result['counts'].get('failed') else 0
        if mode=='--self-test':
            import os
            os.environ.setdefault('MONTAGE_DATA_DIR',str(Path(sys.argv[2]).resolve()/'diagnostic_data'))
            from montage.diagnostics.selftest import verify
            return verify(Path(sys.argv[2]))
        if mode=='--ui-test':
            import os
            os.environ.setdefault('MONTAGE_DATA_DIR',str(Path(sys.argv[2]).resolve()/'diagnostic_data'))
            from montage.diagnostics.uitest import verify
            return verify(Path(sys.argv[2]))
        if mode=='--cloud-test':
            import os
            os.environ.setdefault('MONTAGE_DATA_DIR',str(Path(sys.argv[2]).resolve()/'diagnostic_data'))
            from montage.diagnostics.cloudtest import verify
            return verify(Path(sys.argv[2]))
        if mode=='--public-cloud-test':
            import os
            os.environ.setdefault('MONTAGE_DATA_DIR',str(Path(sys.argv[2]).resolve()/'diagnostic_data'))
            from montage.diagnostics.cloudtest import verify
            return verify(Path(sys.argv[2]), public=True)
        if mode=='--player-test':
            import os
            os.environ.setdefault('MONTAGE_DATA_DIR',str(Path(sys.argv[2]).resolve()/'diagnostic_data'))
            from montage.diagnostics.playertest import verify
            return verify(Path(sys.argv[2]))
        if mode=='--history-test':
            import os
            os.environ.setdefault('MONTAGE_DATA_DIR',str(Path(sys.argv[2]).resolve()/'diagnostic_data'))
            from montage.diagnostics.historytest import verify
            return verify(Path(sys.argv[2]))
        if mode=='--subtitle-test':
            import os
            os.environ.setdefault('MONTAGE_DATA_DIR',str(Path(sys.argv[2]).resolve()/'diagnostic_data'))
            from montage.diagnostics.subtitletest import verify
            return verify(Path(sys.argv[2]))
        if mode=='--sound-test':
            import os
            os.environ.setdefault('MONTAGE_DATA_DIR',str(Path(sys.argv[2]).resolve()/'diagnostic_data'))
            from montage.diagnostics.soundtest import verify
            return verify(Path(sys.argv[2]))
        if mode in ('--delivery-test','--stress-test'):
            import os
            os.environ.setdefault('MONTAGE_DATA_DIR',str(Path(sys.argv[2]).resolve()/'diagnostic_data'))
            from montage.diagnostics.deliverytest import extras, stress
            return (extras if mode=='--delivery-test' else stress)(Path(sys.argv[2]))
    from montage.studio.desktop import launch
    return launch(target if '--screenshot' in sys.argv else None)


if __name__=='__main__':
    try:
        raise SystemExit(main())
    except Exception:
        import traceback
        from montage.runtime import data_dir
        (data_dir()/'last_error.txt').write_text(traceback.format_exc(),encoding='utf-8')
        if getattr(sys,'frozen',False) and not any(x.startswith('--') for x in sys.argv[1:]):
            import ctypes
            ctypes.windll.user32.MessageBoxW(None,'启动或处理失败，详细信息保存在data/last_error.txt。','混剪工坊',0x10)
        raise
