# -*- coding: utf-8 -*-
import logging
import sys
import time

from odoo import models, api
from odoo.tools.translate import _
from odoo.exceptions import UserError
from .check_port_mssql import is_port_open
from contextlib import contextmanager
from cryptography.fernet import Fernet
from odoo.tools import config

SERVER = None
try:
    import pymssql

    pymssqlProgrammingError = pymssql.ProgrammingError
except ImportError:
    pymssqlProgrammingError = Exception
    pymssql = None

try:
    import pyodbc

    pyodbcProgrammingError = pyodbc.ProgrammingError
except ImportError:
    pyodbcProgrammingError = Exception
    pyodbc = None


def _get_main_server():
    global SERVER
    if SERVER:
        return SERVER

    conf_bconnect_ips = [config.get('bconnect_ip1'), config.get('bconnect_ip2'), ]
    if not conf_bconnect_ips:
        raise UserError(_("NO IPs in odoo config file."))

    for value in conf_bconnect_ips:
        _logger.info(f"######## Trying IP {value} #########")
        if is_port_open(value, port=1433):
            SERVER = value
            return SERVER
    raise UserError(_("All BConnect Server IPs may be Offline."))


USER = config.get('bconnect_user')
DB = config.get('bconnect_db')
DECRYPTION_KEY = config.get('decryption_key')
def _get_int_config(key, default):
    try:
        val = config.get(key, default)
        if val is None:
            return default
        return int(val)
    except Exception:
        return default


DEFAULT_VALIDATE_TIMEOUT = _get_int_config('bconnect_validate_timeout', 2)
DEFAULT_CONNECT_TIMEOUT = _get_int_config('bconnect_connect_timeout', 5)

_logger = logging.getLogger(__name__)


class EPlusConnect(models.AbstractModel):
    _name = 'ab_eplus_connect'
    _description = 'ab_eplus_connect'

    # Connection pool to store connections by user
    _connection_pool = {}

    def decrypt_password(self):
        encrypted_password = bytes(self.env['ir.config_parameter'].sudo().get_param("bconnect_crypt_pass"), 'utf-8')
        cipher = Fernet(bytes(DECRYPTION_KEY, 'utf-8'))
        password = cipher.decrypt(encrypted_password).decode('utf-8')
        return password

    def is_connection_valid(self, conn, max_seconds=None):
        """Check if the connection is still valid."""
        if max_seconds is None:
            max_seconds = DEFAULT_VALIDATE_TIMEOUT
        start = time.monotonic()
        cursor = None
        prev_conn_timeout = None
        try:
            # Perform a simple query to check if the connection is alive
            cursor = conn.cursor()
            if max_seconds and max_seconds > 0:
                if hasattr(conn, "timeout"):
                    try:
                        prev_conn_timeout = conn.timeout
                        conn.timeout = max_seconds
                    except Exception:
                        prev_conn_timeout = None
                if hasattr(cursor, "timeout"):
                    try:
                        cursor.timeout = max_seconds
                    except Exception:
                        pass
            cursor.execute('SELECT 1')
            elapsed = time.monotonic() - start
            if max_seconds and elapsed > max_seconds:
                _logger.warning(
                    "Connection validation exceeded %ss (took %.2fs)",
                    max_seconds,
                    elapsed,
                )
                return False
            return True
        except Exception as ex:
            _logger.error(f"Connection validation error: {ex}")
            return False
        finally:
            if cursor:
                try:
                    cursor.close()
                except Exception:
                    pass
            if prev_conn_timeout is not None and hasattr(conn, "timeout"):
                try:
                    conn.timeout = prev_conn_timeout
                except Exception:
                    pass

    @contextmanager
    def connect_eplus(self, server=None,
                      db=DB, user=USER,
                      password=None,
                      param_str='%s',
                      charset='CP1256',
                      autocommit=True,
                      port=1433,
                      propagate_error=False,
                      validation_timeout=None,
                      connect_timeout=None,
                      ):
        if server is None:
            server = _get_main_server()
        elif not server:  # server is given server even if None or ''
            raise UserError(_("You pass empty server %s") % (server,))

        if not is_port_open(server, port):
            raise UserError(_("No MSSQL at port %s") % port)

        user_id = (self.env.uid, server, param_str, charset)
        if validation_timeout is None:
            validation_timeout = DEFAULT_VALIDATE_TIMEOUT
        if connect_timeout is None:
            connect_timeout = DEFAULT_CONNECT_TIMEOUT
        if validation_timeout and connect_timeout:
            connect_timeout = min(connect_timeout, validation_timeout)

        if user_id in self._connection_pool:
            conn = self._connection_pool.get(user_id)
            if not self.is_connection_valid(conn, max_seconds=validation_timeout):
                _logger.info(f"Connection for user {user_id} is no longer valid. Creating a new connection.")
                self._connection_pool.pop(user_id, None)
            else:
                _logger.info(f"Using Current Connection for user {user_id}.")

        if user_id not in self._connection_pool:
            password = password or self.decrypt_password()
            _logger.info(f"Creating New Connection For {user_id} ...")
            connect_started = time.monotonic()

            if param_str == '?':
                backend = "pyodbc"
                sqldrivers = [sqldriver for sqldriver in pyodbc.drivers() if 'SQL Server' in sqldriver]
                if sqldrivers:
                    conn = pyodbc.connect(
                        f'Driver={sqldrivers[-1]};'
                        f'Server={server};'
                        f'Database={db};'
                        f'Port={port};'
                        'TrustServerCertificate=yes;'
                        'MARS_Connection=yes;'
                        f'UID={user};'
                        f'PWD={password};'
                        f'Connection Timeout={connect_timeout}',
                        autocommit=autocommit)
                    # conn.setencoding(encoding=charset)
                    # conn.setdecoding(pyodbc.SQL_CHAR, encoding=charset)
                    # conn.setdecoding(pyodbc.SQL_WCHAR, encoding=charset)
                    conn = ConnectionProxy(conn)

                else:
                    raise UserError(_("No ODBC Driver for SQL Server available, Please Contact dev team."))
            else:
                backend = "pymssql"
                conn = pymssql.connect(
                    server=server,
                    user=user,
                    password=password,
                    database=db,
                    timeout=0,
                    port=str(port),
                    appname=None,
                    login_timeout=connect_timeout,
                    charset=charset,
                    autocommit=autocommit)

            self._connection_pool[user_id] = conn
            self._attach_sql_message_logger(conn, backend)
            self._connection_pool[user_id] = conn
            connect_elapsed = time.monotonic() - connect_started
            if validation_timeout and connect_elapsed > validation_timeout:
                self._connection_pool.pop(user_id, None)
                try:
                    conn.close()
                except Exception:
                    pass
                raise UserError(_("Connection is too slow or unavailable."))
            if not self.is_connection_valid(conn, max_seconds=validation_timeout):
                self._connection_pool.pop(user_id, None)
                try:
                    conn.close()
                except Exception:
                    pass
                raise UserError(_("Connection is too slow or unavailable."))

        # Use the existing connection
        conn = self._connection_pool[user_id]

        try:
            yield conn
        except pymssqlProgrammingError as pymssql_er:
            raise UserError(f"pymssqlProgrammingError: {repr(pymssql_er)}")
        except pyodbcProgrammingError as pyodbc_er:
            raise UserError(f"pyodbcProgrammingError: {repr(pyodbc_er)}")
        except Exception as ex:
            err = self._format_db_error(ex)
            _logger.exception("Unhandled DB error: %s", err)
            if propagate_error:
                raise Exception("Unhandled DB error: %s", err)
        finally:
            # conn.close()
            # Optionally close the connection if needed (e.g., on logout)
            pass

    def _format_db_error(self, ex):
        parts = []
        for a in getattr(ex, "args", []):
            if isinstance(a, (bytes, bytearray)):
                for enc in ("utf-8", "cp1256", sys.getdefaultencoding()):
                    try:
                        parts.append(a.decode(enc, errors="replace"))
                        break
                    except Exception:
                        continue
                else:
                    parts.append(repr(a))
            else:
                parts.append(str(a))
        name = ex.__class__.__name__
        return f"{name}: " + " | ".join(parts) if parts else f"{name}: {ex!r}"

    def _attach_sql_message_logger(self, conn, backend):
        try:
            if backend == "pymssql":
                low = getattr(conn, "_conn", None)  # _mssql.MSSQLConnection
                if low is not None:
                    def _msgh(msgstate, severity, srvname, procname, line, msgtext):
                        _logger.error(
                            "MSSQL msg sev=%s state=%s proc=%s line=%s: %s",
                            severity, msgstate, procname, line, msgtext
                        )

                    low.set_msghandler(_msgh)
            # elif backend == "pyodbc":
            #     # Make sure Arabic survives
            #     try:
            #         conn.setencoding("utf-8")
            #         conn.setdecoding(pyodbc.SQL_WCHAR, encoding="utf-8")
            #         conn.setdecoding(pyodbc.SQL_CHAR, encoding="utf-8")
            #     except Exception:
            #         pass
        except Exception as e:
            _logger.warning("Could not attach SQL message logger: %r", e)

    @api.model
    def set_cp1265(self, text):
        try:
            return text.encode('cp1256', errors='replace')
        except Exception as ex:
            return text


class FetchAllDictCursor:
    """Only fetchall() returns list[dict]; everything else unchanged."""

    def __init__(self, inner):
        self._c = inner

    # --- context manager support ---
    def __enter__(self):
        # If the underlying cursor supports CM, use it; otherwise just return self
        enter = getattr(self._c, "__enter__", None)
        if enter:
            enter()
        return self

    def __exit__(self, exc_type, exc, tb):
        exit_ = getattr(self._c, "__exit__", None)
        if exit_:
            return exit_(exc_type, exc, tb)
        # Fallback: ensure cursor closes
        try:
            self._c.close()
        except Exception:
            pass
        return False  # do not suppress exceptions

    # --- pass-through methods/props ---
    def execute(self, *a, **kw):
        return self._c.execute(*a, **kw)

    def executemany(self, *a, **kw):
        return self._c.executemany(*a, **kw)

    def fetchone(self, *a, **kw):
        return self._c.fetchone(*a, **kw)

    def fetchmany(self, *a, **kw):
        return self._c.fetchmany(*a, **kw)  # tuples

    def __iter__(self):
        return iter(self._c)  # tuples

    @property
    def description(self):
        return self._c.description

    @property
    def rowcount(self):
        return self._c.rowcount

    def close(self):
        return self._c.close()

    # --- only fetchall is dictified ---
    def fetchall(self):
        rows = self._c.fetchall()
        desc = self._c.description
        if not desc:
            return rows
        cols = [d[0] for d in desc]
        # optional: dedupe duplicate column names
        seen = {}
        names = []
        for n in cols:
            i = seen.get(n, 0)
            names.append(n if i == 0 else f"{n}_{i + 1}")
            seen[n] = i + 1
        return [dict(zip(names, r)) for r in rows]


class ConnectionProxy:
    """Expose .cursor(as_dict=True) like pymssql; only affects fetchall()."""

    def __init__(self, inner):
        self._cn = inner

    def cursor(self, *args, **kwargs):
        as_dict = kwargs.pop("as_dict", False)
        cur = self._cn.cursor(*args, **kwargs)
        return FetchAllDictCursor(cur) if as_dict else cur

    def __getattr__(self, name):
        return getattr(self._cn, name)
