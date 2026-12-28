import warnings

from scripts.check_structure import ROOT, audit


def test_project_structure():
    sizes, reviews, errors = audit(ROOT)
    for review in reviews:
        warnings.warn(review, stacklevel=1)
    assert sizes and not errors, errors


def test_structure_reports_long_files_cycles_and_missing_modules(tmp_path):
    folder = tmp_path / 'montage' / 'ui'
    folder.mkdir(parents=True)
    (folder / 'view.py').write_text('from .widget import button\n' + '\n' * 400)
    (folder / 'widget.py').write_text('from .view import View\nfrom .missing import x\n' + '\n' * 300)
    _, warnings, errors = audit(tmp_path)
    assert any('302 lines' in item for item in warnings)
    assert any('401 lines' in item for item in errors)
    assert any('cycle' in item for item in errors)
    assert any('missing montage.ui.missing' in item for item in errors)


def test_layers_and_browser_modules(tmp_path):
    root = tmp_path / 'montage'
    for area in ('ui', 'history', 'diagnostics'):
        (root / area).mkdir(parents=True)
    (root / 'ui' / 'window.py').write_text('class Window: pass\n')
    (root / 'diagnostics' / 'check.py').write_text('def check(): pass\n')
    (root / 'history' / 'store.py').write_text(
        'from montage.ui.window import Window\n'
        'def accidental_import():\n    from montage.diagnostics.check import check\n')
    web = tmp_path / 'web'
    web.mkdir()
    (web / 'app.js').write_text("import {bind} from './library.js';\n")
    (web / 'library.js').write_text("import './app.js';\nimport './absent.js';\n")
    _, _, errors = audit(tmp_path)
    for issue in ('desktop UI', 'diagnostics', 'cycle', 'absent.js'):
        assert any(issue in item for item in errors), errors
