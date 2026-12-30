"""Update the existing static dashboard without exposing the research directory."""
from datetime import datetime,timezone
from pathlib import Path
import filecmp
import hashlib
import re
import json
import os
import shutil
import tempfile
from urllib.request import build_opener,ProxyHandler
import dev
import current
import dashboard_data
import college_scores

# The folder a web server serves, and its address for checking the published files.
SERVED = os.environ.get('BASELINE_URL', 'http://127.0.0.1:8000/')
SITE = Path(os.environ.get('BASELINE_SITE', dev.LOCAL.parent/'site'))
OUT = dev.LOCAL.parent/'research'
ASSET = re.compile(r'index\.html|(?:bundle-(?:careers|pro)|nba-[0-9]{4})\.bin|bundle-(?:careers|pro|recruits|directory|gaps|logos|(?:scout|moves)-[0-9]{4})\.js|(?:nba|college)-[0-9]{4}\.js|program-[1-9][0-9]*\.js|art-[0-9a-f]{24}\.(?:png|webp)')


def files(folder):
    return sorted((f for f in folder.iterdir() if ASSET.fullmatch(f.name) and f.is_file() and not f.is_symlink()),
                  key=lambda f:(f.name=='index.html',f.name))


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream,'sha256').hexdigest()


def record_assets(folder,built):
    checks={p.name:digest(p) for p in files(folder)}
    (folder/'asset-checks.json').write_text(json.dumps(dict(built=built,assets=checks),sort_keys=True))


def verify_assets(folder,built,batch):
    record=json.loads((folder/'asset-checks.json').read_text())
    if record['built']!=built or set(record['assets'])!={p.name for p in batch}:
        raise ValueError('Release identity or asset membership mismatch')
    for path in batch:
        if digest(path)!=record['assets'][path.name]:
            raise ValueError('Changed since build: '+path.name)


def preflight(candidate, site, required):
    """Compare the release allowlist against the site without staging or removing files."""
    if candidate.is_symlink() or site.is_symlink():
        raise ValueError('Expected real directories')
    available={f.name for f in files(candidate)}
    existing={f.name for f in files(site)}
    missing=required-available
    if missing:
        raise ValueError('Missing required assets: '+', '.join(sorted(missing)[:10]))
    changed=[name for name in sorted(existing & required)
             if not filecmp.cmp(candidate/name,site/name,shallow=False)]
    return dict(new=sorted(required-existing),changed=changed,stale=sorted(existing-required),
                unexpected=sorted(f.name for f in site.iterdir() if f.name not in existing),
                excluded=sorted(available-required))


def release_files():
    release = json.loads((OUT/'release.json').read_text(encoding='utf8'))
    with dev.readonly(current.release_database(release)) as db:
        for table in ('nba', 'college'):
            if db.execute(f'SELECT max(season) FROM {table}').fetchone()[0] != release['year']:
                raise ValueError('Database season differs from release: ' + table)
        required = {'index.html'}|{f'nba-{y}.js' for y, in db.execute('SELECT DISTINCT season FROM nba')}
        if db.execute("SELECT 1 FROM sqlite_master WHERE name='college_standings'").fetchone():
            required.update(f'college-{y}.js' for y, in db.execute('SELECT DISTINCT season FROM college_standings UNION SELECT DISTINCT season FROM college'))
        required.update('art-'+digest[:24]+Path(name).suffix for name,digest in db.execute('SELECT path,digest FROM nba_media UNION SELECT path,digest FROM college_logo'))
    index = (OUT/'index.html').read_text(encoding='utf8')
    data = json.loads(index.split('const data=',1)[1].split('\n',1)[0].rstrip(';'))
    packed = {'bundle-careers.bin','bundle-pro.bin',f"nba-{release['year']}.bin"}
    bundles = packed | {f'bundle-{key}.js' for key in ('careers','pro','recruits','directory','gaps','logos')} | {f'bundle-scout-{y}.js' for y in data['scoutYears']}
    bundles.update(f'bundle-moves-{year}.js' for year, *_ in data['moves'][1])
    if 'bundle-recruits.js' not in release.get('bundles',[]):
        raise ValueError('Release predates recruiting detail. Rebuild the complete candidate; do not copy individual files.')
    if release != data['release'] or release['schema'] != 2 or sorted(bundles) != release['bundles']:
        raise ValueError('Inconsistent dashboard release')
    required.update(bundles,data['conferenceLogos'].values())
    programs=json.loads((OUT/'programs.json').read_text())
    if 153 not in programs or not all(type(i) is int and i>0 for i in programs):
        raise ValueError('Invalid program manifest')
    required.update(f'program-{i}.js' for i in programs)
    batch = [f for f in files(OUT) if f.name in required]
    if len(batch)!=len(required) or len(batch)<=31 or not data.get('nba'):
        raise ValueError('Incomplete research build')
    for name in packed:
        if (OUT/name).read_bytes() != dashboard_data.compressed(OUT,name.removesuffix('.bin')):
            raise ValueError('Compressed download differs from offline data: '+name)
    verify_assets(OUT,release['built'],batch)
    if release['active']:
        college_scores.load(OUT/college_scores.NAME,release)
    return batch


def dry_run():
    batch=release_files()
    return preflight(OUT,SITE,{f.name for f in batch})


def publish(*,check_routes=None):
    """Run optional browser checks inside the same rollback boundary as byte checks."""
    batch=release_files()
    if SITE.is_symlink() or not (SITE/'index.html').is_file():
        raise ValueError('Expected the existing dashboard')
    release=json.loads((OUT/'release.json').read_text())
    if release['active']:
        college_scores.retain(OUT,release,dev.LOCAL.parent/'score-reviews')
    backup=dev.LOCAL.parent/'backups'/datetime.now(timezone.utc).strftime('web-%Y%m%dT%H%M%S%fZ')
    shutil.copytree(SITE,backup,symlinks=True)
    print('Previous site:',backup,flush=True)
    http=build_opener(ProxyHandler({}))
    with tempfile.TemporaryDirectory(dir=SITE.parent) as tmp:
        stage=Path(tmp)
        for f in batch:
            copy=stage/f.name
            shutil.copyfile(f,copy)
            copy.chmod(0o644)
        try:
            for f in batch:
                (stage/f.name).replace(SITE/f.name)
            for f in batch:
                with http.open(SERVED+f.name,timeout=15) as response:
                    if response.read()!=f.read_bytes():
                        raise ValueError('Served bytes differ: '+f.name)
            if check_routes is not None:
                check_routes()
        except BaseException:
            for f in batch:
                previous=backup/f.name
                if previous.is_file():
                    shutil.copy2(previous,stage/f.name)
                    (stage/f.name).replace(SITE/f.name)
                elif not (stage/f.name).exists():
                    (SITE/f.name).unlink(missing_ok=True)
            raise
    print('Published and GET-verified:',len(batch),'files')


if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dry-run',action='store_true',help='Validate and compare only; do not publish')
    if parser.parse_args().dry_run:
        print(json.dumps(dry_run(),indent=2))
    else:
        publish()
