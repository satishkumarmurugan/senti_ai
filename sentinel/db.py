"""
db.py — MySQL data-access layer (MySQL only).

Tool SQL is written once with :name placeholders (bound parameters — no SQL
injection); these are converted to MySQL's %(name)s form here. Results are
returned as a list of dicts. A lock serialises access so the background
scheduler thread and request threads can share one connection safely.
"""
import re
import threading
import decimal
import datetime
from . import config

_NAMED = re.compile(r":(\w+)")


def _coerce(v):
    """Normalise MySQL types so downstream code sees plain Python values:
    DECIMAL/NEWDECIMAL -> float, DATE/DATETIME -> str (matches the prior
    text-based behaviour and keeps results JSON-serialisable)."""
    if isinstance(v, decimal.Decimal):
        return float(v)
    if isinstance(v, (datetime.date, datetime.datetime)):
        return str(v)
    return v


class Database:
    def __init__(self):
        self.backend = "mysql"
        self._lock = threading.Lock()
        self._dictcursor = None
        self._con = self._connect()

    def _connect(self):
        # Prefer PyMySQL; fall back to mysql-connector-python.
        try:
            import pymysql
            from pymysql.cursors import DictCursor
            self._driver = "pymysql"
            self._dictcursor = DictCursor
            return pymysql.connect(charset="utf8mb4", **config.MYSQL)
        except ImportError:
            pass
        try:
            import mysql.connector
            self._driver = "mysql-connector"
            self._dictcursor = None
            return mysql.connector.connect(**config.MYSQL)
        except ImportError as e:
            raise RuntimeError(
                "No MySQL driver found. Install one:\n"
                "  pip install pymysql                 (recommended)\n"
                "  pip install mysql-connector-python"
            ) from e

    def _adapt(self, sql, params):
        # :name -> %(name)s for MySQL drivers
        return _NAMED.sub(r"%(\1)s", sql), (params or {})

    def query(self, sql, params=None):
        sql2, p = self._adapt(sql, params)
        with self._lock:
            if self._dictcursor is not None:           # pymysql
                cur = self._con.cursor(self._dictcursor)
            else:                                       # mysql-connector
                cur = self._con.cursor(dictionary=True)
            cur.execute(sql2, p)
            rows = cur.fetchall()
            cur.close()
            return [{k: _coerce(v) for k, v in r.items()} for r in rows]

    def execute(self, sql, params=None):
        sql2, p = self._adapt(sql, params)
        with self._lock:
            cur = self._con.cursor()
            cur.execute(sql2, p)
            self._con.commit()
            cur.close()


_DB = None
def get_db():
    global _DB
    if _DB is None:
        _DB = Database()
    return _DB
