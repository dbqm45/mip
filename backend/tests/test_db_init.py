import sqlite3

import pytest
from sqlalchemy import create_engine

from mip.db import DatabaseNotWritable, _init


def test_old_readonly_database_gives_clear_error(tmp_path):
    path = tmp_path / "old.db"
    con = sqlite3.connect(path)
    # schema from an older MIP version: feature_mapping without the newer columns
    con.execute("CREATE TABLE feature_mapping (id VARCHAR(36) PRIMARY KEY)")
    con.commit()
    con.close()
    ro = create_engine(f"sqlite:///file:{path}?mode=ro&uri=true")
    with pytest.raises(DatabaseNotWritable, match="tylko do odczytu"):
        _init(ro)


def test_old_writable_database_is_migrated(tmp_path):
    path = tmp_path / "old.db"
    con = sqlite3.connect(path)
    con.execute("CREATE TABLE feature_mapping (id VARCHAR(36) PRIMARY KEY)")
    con.commit()
    con.close()
    _init(create_engine(f"sqlite:///{path}"))
    cols = {r[1] for r in sqlite3.connect(path).execute("PRAGMA table_info(feature_mapping)")}
    assert {"method", "findings", "llm_usage"} <= cols
