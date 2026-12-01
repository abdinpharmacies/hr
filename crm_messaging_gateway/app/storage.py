class Conflict(Exception):
    pass


class Store:
    def __new__(cls, database_url):
        if database_url.startswith('sqlite:'):
            from .sqlite_storage import SQLiteStore

            return SQLiteStore(database_url)
        from .postgres_storage import PostgresStore

        return PostgresStore(database_url)
