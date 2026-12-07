import json

from release.eligibility import check_eligibility
from release.package import build_package
from studio_contract import conflict, identifier, integer


def initialize_archive(db):
    db.execute('''
        CREATE TABLE IF NOT EXISTS releases (
            release_id INTEGER PRIMARY KEY,
            request_id TEXT NOT NULL UNIQUE,
            program TEXT NOT NULL,
            revision INTEGER NOT NULL,
            package TEXT NOT NULL,
            FOREIGN KEY (program, revision) REFERENCES revisions (program, revision)
        )
    ''')


def _archived_value(row):
    if row is None:
        return None
    return {'release_id': row['release_id'], 'request_id': row['request_id'], **json.loads(row['package'])}


def find_by_request(db, request_id):
    return _archived_value(db.execute('SELECT * FROM releases WHERE request_id = ?', (request_id,)).fetchone())


def load_package(db, release_id):
    return _archived_value(db.execute('SELECT * FROM releases WHERE release_id = ?', (release_id,)).fetchone())


def store_package(db, request_id, package):
    value = package.to_dict()
    cursor = db.execute('''
        INSERT INTO releases (request_id, program, revision, package) VALUES (?, ?, ?, ?)
    ''', (request_id, package.program, package.revision, json.dumps(value)))
    return {'release_id': cursor.lastrowid, 'request_id': request_id, **value}


def seal_release(db, request_id, program, revision):
    identifier(request_id, 'request_id')
    identifier(program, 'program')
    integer(revision, 'revision', minimum=1)
    archived = find_by_request(db, request_id)
    if archived is not None:
        if (archived['program'], archived['revision']) != (program, revision):
            raise conflict('The release request is already bound to a different revision')
        return archived
    target, coverage = check_eligibility(db, program, revision)
    return store_package(db, request_id, build_package(db, target, coverage))
