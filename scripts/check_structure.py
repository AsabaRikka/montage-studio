"""Audit handwritten files and static module dependencies without importing the app."""
import ast
from collections import Counter
from graphlib import CycleError, TopologicalSorter
from importlib.util import resolve_name
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
SOURCE = {'.py', '.cs', '.ps1', '.spec', '.js', '.ts', '.html', '.css', '.bat'}
AREAS = ('montage', 'scripts', 'tests', 'src', 'web')
JS_IMPORT = re.compile(r"""(?:^|\n)\s*(?:import|export)\s+(?:[^;]*?\sfrom\s+)?['"](\.[^'"]+)['"]""")


def source_files(root):
    for name in ('main.py', 'MontageStudio.spec', 'OfflineTools.spec'):
        if (root / name).is_file():
            yield root / name
    for area in AREAS:
        for path in sorted((root / area).rglob('*')):
            if path.suffix in SOURCE and path.is_file() and '__pycache__' not in path.parts:
                yield path


def module(path):
    parts = path.with_suffix('').parts
    return '.'.join(parts[:-1] if path.stem == '__init__' else parts)


def dependencies(path, source, modules):
    package = '.'.join(path.parent.parts)
    for node in ast.walk(ast.parse(source, filename=str(path))):
        if isinstance(node, ast.Import):
            yield from (alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            target = resolve_name('.' * node.level + (node.module or ''), package)
            yield target
            for alias in node.names:
                child = target + '.' + alias.name
                if child in modules:
                    yield child


def audit(root):
    files = {p.relative_to(root): p.read_text(encoding='utf-8-sig') for p in source_files(root)}
    modules = {module(p) for p in files if p.suffix == '.py'}
    graph = {}
    errors, warnings = [], []
    lengths = Counter()
    for path, source in files.items():
        size = len(source.splitlines())
        lengths[path] = size
        if size > 300:
            (errors if size > 400 else warnings).append(f'{path} has {size} lines')
        if path.suffix == '.js':
            deps = graph[path.as_posix()] = set()
            for ref in JS_IMPORT.findall(source):
                target = (root / path.parent / ref).resolve()
                if not target.is_relative_to(root) or target.relative_to(root) not in files:
                    errors.append(f'{path} missing {ref}')
                else:
                    deps.add(target.relative_to(root).as_posix())
        if path.suffix != '.py':
            continue
        name = module(path)
        deps = graph[name] = set()
        if path.parent == Path('montage') and path.name not in {'runtime.py', 'web.py', '__init__.py'}:
            errors.append(f'{path} needs a feature package')
        for dep in dependencies(path, source, modules):
            if dep != 'montage' and not dep.startswith('montage.'):
                continue
            if dep not in modules:
                errors.append(f'{path} missing {dep}')
            if dep != name:
                deps.add(dep)
            if name.startswith('montage.') and not name.startswith('montage.diagnostics.'):
                if dep.startswith('montage.diagnostics'):
                    errors.append(f'{path} imports diagnostics')
            if name.startswith('montage.ui.') and name != 'montage.ui.window' and dep == 'montage.ui.window':
                errors.append(f'{path} imports its parent window')
            if name.startswith(('montage.history.', 'montage.editing.', 'montage.planning.',
                                'montage.export.', 'montage.server.', 'montage.cloud.')):
                if dep.startswith('montage.ui.'):
                    errors.append(f'{path} imports desktop UI')
    try:
        TopologicalSorter(graph).prepare()
    except CycleError as exc:
        errors.append('dependency cycle ' + ' -> '.join(exc.args[1]))
    return lengths, warnings, errors


if __name__ == '__main__':
    lengths, warnings, errors = audit(ROOT)
    print(f'{len(lengths)} files, {len(warnings)} warnings, {len(errors)} errors')
    for path, size in lengths.most_common(5):
        print(size, path)
    for issue in warnings + errors:
        print(issue)
    raise SystemExit(int(bool(errors)))
