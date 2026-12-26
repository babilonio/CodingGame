"""Offline-only checks. Argument one is the local Troll Farm runs directory."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from tf003 import validate as original


def archives(root):
    raw = root / 'tf004_raw'
    manifest = json.loads((raw / 'manifest.json').read_bytes())
    for entry in manifest['replays']:
        g = json.loads((raw / Path(entry['file']).name).read_bytes())
        assert g['game_id'] == entry['game_id']
        yield g
    for entry in manifest['live_boss4_refs_from_tf003_screen']:
        yield json.loads((root / Path(entry['candidate_report']).name).read_bytes())['response']['log']


if __name__ == '__main__':
    root, binary = Path(sys.argv[1]), Path(sys.argv[2])
    for line in (HERE / 'evidence.sha256').read_text().splitlines():
        digest, name = line.split()
        assert hashlib.sha256((root / name).read_bytes()).hexdigest() == digest
    git = ['git', '--no-optional-locks', '-C', root / 'referee']
    assert subprocess.check_output(git + ['rev-parse', 'HEAD']).strip() == b'290129129db7a7539d98739ebdb0ed63ee6ceb50'
    assert not subprocess.check_output(git + ['status', '--porcelain'])
    assert sum(original.check(g, [binary]) for g in original.load(root / 'sharpen_raw')) == 10
    assert sum(original.check(g, [binary]) for g in archives(root)) == 12
