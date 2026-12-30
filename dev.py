"""Local development for NBA Player Pathways; no third-party packages."""
import argparse
import csv
import os
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / 'NBA_Player_Pathways.sqlite'
LOCAL = Path(os.environ.get('LOCALAPPDATA', Path.home())) / 'NBAPathways' / 'dev.sqlite'


def readonly(path):
    return sqlite3.connect(path.resolve().as_uri() + '?mode=ro', uri=True)


def clone(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.touch(exist_ok=False)
    try:
        with closing(readonly(SOURCE)) as src, closing(sqlite3.connect(path)) as db:
            src.backup(db)
            db.execute('PRAGMA foreign_keys=ON')
            db.executescript((ROOT / 'sql/dev.sql').read_text(encoding='utf8'))
    except BaseException:
        path.unlink(missing_ok=True)
        raise


def check(db):
    if db.execute('PRAGMA integrity_check').fetchall() != [('ok',)]:
        raise ValueError('SQLite integrity check failed')
    if db.execute('PRAGMA foreign_key_check').fetchone():
        raise ValueError('Broken foreign key')
    duplicate = db.execute('''SELECT player_id, season FROM portal_move
        GROUP BY player_id, season HAVING count(*) > 1 LIMIT 1''').fetchone()
    if duplicate:
        raise ValueError(f'Multiple destinations inflate transfer denominators: {duplicate}')
    rates = db.execute('''SELECT season, population, ranking_group, entrants, transfers,
        unresolved, stayed + nba_exits + euroleague_exits + documented_ends
        FROM v_transfer_rates''').fetchall()
    if not rates or any(n != moved + unknown + other for _, _, _, n, moved, unknown, other in rates):
        raise ValueError('Missing rates or unbalanced transfer outcomes')
    return len(rates)


def schema(db):
    return dict(db.execute("SELECT name, sql FROM sqlite_schema WHERE sql IS NOT NULL AND name NOT LIKE 'sqlite_%'"))


def verify():
    with closing(readonly(SOURCE)) as src, closing(sqlite3.connect(':memory:')) as restored:
        restored.executescript((ROOT / 'sql/schema.sql').read_text(encoding='utf8'))
        if schema(src) != schema(restored):
            raise ValueError('Schema file differs from snapshot')
    with closing(readonly(SOURCE)) as src, closing(sqlite3.connect(':memory:')) as restored:
        with (ROOT / 'NBA_Player_Pathways_Source.csv').open(encoding='utf-8-sig', newline='') as f:
            for row in csv.DictReader(f):
                if row['sql_statement']:
                    restored.execute(row['sql_statement'])
        if schema(src) != schema(restored) or src.execute('PRAGMA user_version').fetchone() != restored.execute('PRAGMA user_version').fetchone():
            raise ValueError('Archive schema or version mismatch')
        total = 0
        for (name,) in src.execute("SELECT name FROM sqlite_schema WHERE type='table' AND name NOT LIKE 'sqlite_%'"):
            table = name.replace('"', '""')
            query = f'SELECT * FROM "{table}" ORDER BY rowid'
            rows = src.execute(query).fetchall()
            if rows != restored.execute(query).fetchall():
                raise ValueError(f'Archive contents or row order differ: {name}')
            total += len(rows)
        print(f'{total} rows matched; {check(src)} transfer groups checked')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=['init', 'check', 'verify', 'query', 'plan'])
    parser.add_argument('file', nargs='?', type=Path, default=ROOT / 'sql/leaders.sql')
    args = parser.parse_args()
    if args.command == 'verify':
        verify()
    elif args.command == 'init':
        clone(LOCAL)
        print(LOCAL)
    else:
        with closing(readonly(LOCAL)) as db:
            db.execute('PRAGMA query_only=ON')
            if args.command == 'check':
                print(f'{LOCAL}: integrity, foreign keys and {check(db)} transfer groups OK')
            else:
                prefix = 'EXPLAIN QUERY PLAN ' if args.command == 'plan' else ''
                rows = db.execute(prefix + args.file.read_text(encoding='utf-8-sig'))
                writer = csv.writer(sys.stdout, lineterminator='\n')
                writer.writerow(col[0] for col in rows.description)
                writer.writerows(rows)


if __name__ == '__main__':
    try:
        main()
    except (OSError, sqlite3.Error, ValueError, csv.Error) as exc:
        sys.exit(str(exc))
