"""Versioned development operations. Only trusted project migrations contain SQL."""
import argparse
import csv
import hashlib
import io
import sqlite3
import sys
from contextlib import closing, contextmanager
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

import dev


def recover(source, dest):
    with closing(dev.readonly(source)) as src:
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.touch(exist_ok=False)
        try:
            with closing(sqlite3.connect(dest)) as target:
                src.backup(target)
                if target.execute('pragma integrity_check').fetchall() != [('ok',)]:
                    raise ValueError('Invalid backup')
        except BaseException:
            dest.unlink(missing_ok=True)
            raise
    return dest


def backup(path):
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    return recover(path, path.parent / 'backups' / (stamp + '.sqlite'))


@contextmanager
def writer(path):
    with closing(sqlite3.connect(path.resolve().as_uri() + '?mode=rw', uri=True)) as db:
        db.execute('PRAGMA foreign_keys=ON')
        db.execute('BEGIN IMMEDIATE')
        yield db
        if db.in_transaction:
            db.commit()


def pending(db):
    current = db.execute('PRAGMA user_version').fetchone()[0]
    files = sorted((dev.ROOT / 'migrations').glob('*.sql'))
    if not 1 <= current <= len(files) + 1:
        raise ValueError('Unsupported database version')
    todo = []
    for version, file in enumerate(files, 2):
        if not file.name.startswith(f'{version:03}_'):
            raise ValueError(f'Migration sequence error: {file}')
        text = file.read_text(encoding='utf8')
        digest = hashlib.sha256(text.encode()).hexdigest()
        if version <= current:
            if db.execute('SELECT digest FROM migration WHERE version=?', (version,)).fetchone() != (digest,):
                raise ValueError(f'Applied migration changed: {file}')
        else:
            todo.append((version, text, digest))
    return todo


def migrate(path):
    with writer(path) as db:
        todo = pending(db)
        if not todo:
            return None
        saved = backup(path)
        for version, text, digest in todo:
            # executescript would implicitly commit the caller's transaction.
            statement = ''
            for line in text.splitlines(True):
                statement += line
                if sqlite3.complete_statement(statement):
                    db.execute(statement)
                    statement = ''
            if statement.strip():
                raise ValueError('Incomplete SQL migration')
            db.execute('INSERT INTO migration(version,digest) VALUES (?,?)', (version, digest))
            db.execute(f'PRAGMA user_version={version}')
        dev.check(db)
        return saved


TARGETS = {'college', 'college_roster', 'combine', 'nba', 'euro', 'draft', 'ranking',
           'portal_move', 'college_milestone', 'prep_stat', 'timeline', 'external_id',
           'player_alias', 'affiliation'}


def ingest(path, file, publish):
    target = file.stem
    if target not in TARGETS:
        raise ValueError('Expected a table filename: ' + ', '.join(sorted(TARGETS)))
    data = file.read_bytes()
    digest = hashlib.sha256(target.encode() + b'\0' + data).hexdigest()
    rows = csv.reader(io.StringIO(data.decode('utf-8-sig'), newline=''), strict=True)
    with writer(path) as db:
        if pending(db):
            raise ValueError('Run migrate first')
        if db.execute('SELECT 1 FROM import_log WHERE digest=?', (digest,)).fetchone():
            raise ValueError('Batch already imported')
        fields = [(col, typ, required) for _, col, typ, required, *_ in db.execute(
            f'PRAGMA table_info({target})') if col != 'source_id']
        header = [col for col, *_ in fields] + ['source_title', 'source_url']
        if next(rows, None) != header:
            raise ValueError('Expected: ' + ','.join(header))
        db.execute('CREATE TEMP TABLE stage(' + ','.join(header) + ')')
        marks = ','.join('?' for _ in header)
        count = 0
        for record in rows:
            row = [s.strip() for s in record]
            if len(row) != len(header) or not row[-2] or urlsplit(row[-1]).scheme not in ('http','https') or not urlsplit(row[-1]).hostname:
                raise ValueError(f'Invalid columns or attribution at line {rows.line_num}')
            for i, (col, typ, required) in enumerate(fields):
                value = row[i]
                if not value and required:
                    raise ValueError(f'Missing {col} at line {rows.line_num}')
                if not value:
                    row[i] = None
                elif typ in ('INTEGER', 'REAL'):
                    number = int(value) if typ == 'INTEGER' else float(value)
                    if not 0 <= number < float('inf'):
                        raise ValueError(f'Invalid {col} at line {rows.line_num}')
                    row[i] = number
            db.execute(f'INSERT INTO stage VALUES ({marks})', row)
            count += 1
        if not count:
            raise ValueError('Empty batch')
        if db.execute('''SELECT source_url FROM stage GROUP BY source_url HAVING count(distinct source_title)>1
                UNION ALL SELECT url FROM source JOIN stage ON url=source_url WHERE title<>source_title LIMIT 1''').fetchone():
            raise ValueError('Conflicting source titles')
        if target in ('college','nba') and db.execute('SELECT 1 FROM stage WHERE ftm>fta OR three_pm>three_pa').fetchone():
            raise ValueError('Makes exceed attempts')
        if target == 'college' and db.execute('SELECT 1 FROM stage WHERE two_pm>two_pa').fetchone():
            raise ValueError('Makes exceed attempts')
        saved = backup(path) if publish else None
        db.execute('''INSERT INTO source(title,url) SELECT DISTINCT source_title,source_url FROM stage
                      WHERE NOT EXISTS(SELECT 1 FROM source WHERE url=source_url)''')
        columns = ','.join(header[:-2])
        db.execute(f'''INSERT INTO {target}({columns},source_id)
                     SELECT {columns},(SELECT source_id FROM source WHERE url=source_url) FROM stage''')
        db.execute('INSERT INTO import_log(digest,target,rows) VALUES(?,?,?)', (digest,target,count))
        dev.check(db)
        if not publish:
            db.rollback()
        return count, saved


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    sub = cli.add_subparsers(dest='command', required=True)
    for command in ('backup','migrate','audit'):
        sub.add_parser(command)
    for command in ('preview','import','recover'):
        sub.add_parser(command).add_argument('file', type=Path)
    args = cli.parse_args()
    path = dev.LOCAL
    if args.command == 'migrate':
        print(migrate(path) or 'Already current')
    elif args.command == 'backup':
        print(backup(path))
    elif args.command == 'recover':
        print(recover(args.file, path.with_name('recovered.sqlite')))
    elif args.command == 'audit':
        with closing(dev.readonly(path)) as db:
            if pending(db):
                raise ValueError('Run migrate first')
            print('Transfer groups checked:', dev.check(db))
            for row in db.execute((dev.ROOT / 'sql/quality.sql').read_text(encoding='utf8')):
                print(*row, sep=' | ')
    else:
        n, saved = ingest(path, args.file, args.command == 'import')
        print(n, 'rows; backup:' if saved else 'rows validated; no changes', saved or '')


if __name__ == '__main__':
    try:
        main()
    except (ValueError, OSError, OverflowError, csv.Error, sqlite3.Error) as exc:
        sys.exit(str(exc))
