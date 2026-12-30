"""Copy ESPN conference identity marks (not season-specific uniform art)."""
import csv
import hashlib
from pathlib import Path


FOLDER = Path(__file__).resolve().parent / 'media' / 'conferences'


def logos(folder):
    art = {}
    with (FOLDER / 'sources.csv').open(encoding='utf8', newline='') as file:
        for row in csv.DictReader(file):
            name = row['conference']
            body = (FOLDER / Path(row['source_url']).name).read_bytes()
            if name in art or hashlib.sha256(body).hexdigest() != row['sha256']:
                raise ValueError('Invalid conference media: ' + name)
            art[name] = 'art-' + row['sha256'][:24] + '.png'
            (folder / art[name]).write_bytes(body)
    return art
