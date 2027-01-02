import sqlite3
import libsql_experimental as libsql


class TursoRow:
    def __init__(self, columns, values):
        self._columns = list(columns)
        self._values = tuple(values)
        self._mapping = dict(zip(self._columns, self._values))

    def __getitem__(self, key):
        if isinstance(key, str):
            return self._mapping[key]
        return self._values[key]

    def __iter__(self):
        return iter(self._values)

    def __len__(self):
        return len(self._values)

    def keys(self):
        return self._columns


class TursoCursor:
    def __init__(self, cursor):
        self._cursor = cursor

    @property
    def lastrowid(self):
        return self._cursor.lastrowid

    @property
    def rowcount(self):
        return self._cursor.rowcount

    @property
    def description(self):
        return self._cursor.description

    def _convert(self, row):
        if row is None:
            return None

        columns = [column[0] for column in self._cursor.description]
        return TursoRow(columns, row)

    def fetchone(self):
        return self._convert(self._cursor.fetchone())

    def fetchall(self):
        return [self._convert(row) for row in self._cursor.fetchall()]


class TursoConnection:
    def __init__(self, database, auth_token):
        self._db = libsql.connect(
            database=database,
            auth_token=auth_token
        )

    @staticmethod
    def _handle_error(error):
        message = str(error)

        if (
            "SQLITE_CONSTRAINT" in message
            or "UNIQUE constraint failed" in message
        ):
            raise sqlite3.IntegrityError(message) from error

        raise error

    def execute(self, sql, parameters=()):
        try:
            cursor = self._db.execute(sql,tuple(parameters))
            return TursoCursor(cursor)
        except Exception as error:
            self._handle_error(error)

    def executemany(self, sql, parameters):
        try:
            cursor = self._db.executemany(sql, parameters)
            return TursoCursor(cursor)
        except Exception as error:
            self._handle_error(error)

    def commit(self):
        self._db.commit()

    def rollback(self):
        self._db.rollback()

    def close(self):
        self._db.close()


def connect(database, auth_token):
    return TursoConnection(database, auth_token)
