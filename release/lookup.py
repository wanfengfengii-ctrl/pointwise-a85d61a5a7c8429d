from release.archive import load_package
from studio_contract import not_found


def read_release(db, release_id):
    package = load_package(db, release_id)
    if package is None:
        raise not_found('Unknown release')
    return package
