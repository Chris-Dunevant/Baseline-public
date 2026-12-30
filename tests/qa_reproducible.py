"""Build the pinned overlay twice in isolated directories. No refresh or publish."""
import filecmp
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from publish_nba import files
from qa_rollover import build


def compare(a,b):
    names = {f.name for f in files(a)}
    assert names == {f.name for f in files(b)}, 'Asset membership changed'
    changed = []
    for name in sorted(names):
        if name=='index.html':
            def normalized(folder):
                stamp = json.loads((folder/'release.json').read_text())['built']
                return (folder/name).read_text().replace(stamp,'<build>')
            if normalized(a)!=normalized(b):
                changed.append(name)
        elif not filecmp.cmp(a/name,b/name,shallow=False):
            changed.append(name)
    assert not changed,(len(changed),changed[:12])
    print(len(names),'repeatable web assets (except build timestamp)')


if __name__=='__main__':
    with TemporaryDirectory() as x, TemporaryDirectory() as y:
        compare(build(Path(x),True),build(Path(y),True))
