"""Invoke EasyEDA's desktop CLI and preserve its JSON responses."""

import json
import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parent


def execute(executable, *arguments):
    completed = subprocess.run(
        [str(executable), *arguments], capture_output=True,
        text=True, encoding='utf-8', errors='replace', timeout=100,
    )
    try:
        result = json.loads(completed.stdout.strip())
    except json.JSONDecodeError as error:
        raise RuntimeError(completed.stdout + completed.stderr) from error
    if completed.returncode or not result.get('ok'):
        raise RuntimeError(json.dumps(result, ensure_ascii=False))
    return result


def invoke(executable, session, mode, *, pcb=None, project_name=None, designator='J1', **parameters):
    arguments = {'mode': mode, 'projectName': project_name, 'pcbId': pcb, 'designator': designator, **parameters}
    return execute(
        executable, 'invoke', '--session', session, '--code-file', str(ROOT / 'board-probe.js'),
        '--timeout', '85000', '--args', json.dumps(arguments),
    )
