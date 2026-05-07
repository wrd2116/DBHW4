from __future__ import annotations

import os
from typing import Any, Iterable

import mysql.connector
from dotenv import load_dotenv

from .AbstractBaseDataService import AbstractBaseDataService

load_dotenv()


class MySQLDataService(AbstractBaseDataService):
    """MySQL-backed data service.

    Required config keys:
        - ``table``: target table name
        - ``primary_key_fields``: list of PK column names (length 1 = simple PK,
          length > 1 = composite PK encoded as ``<v1><sep><v2>...`` strings)

    Optional config keys:
        - ``pk_separator`` (default ``"|"``): delimiter used to encode composite PKs
        - ``connection`` (dict): overrides for host/port/user/password/database;
          otherwise read from ``MYSQL_*`` environment variables.
    """

    def __init__(self, config: dict) -> None:
        super().__init__(config)
        self._table: str = str(config["table"])
        pk_fields = config.get("primary_key_fields") or [config.get("primary_key_field", "id")]
        if not isinstance(pk_fields, (list, tuple)) or not pk_fields:
            raise ValueError("primary_key_fields must be a non-empty list")
        self._pk_fields: list[str] = [str(f) for f in pk_fields]
        self._pk_sep: str = str(config.get("pk_separator", "|"))
        env_conn = {
            "host": os.getenv("MYSQL_HOST", "localhost"),
            "port": int(os.getenv("MYSQL_PORT", "3306")),
            "user": os.getenv("MYSQL_USER", "root"),
            "password": os.getenv("MYSQL_PASSWORD", ""),
            "database": os.getenv("MYSQL_DATABASE", "classicmodels"),
        }
        self._conn_cfg: dict = {**env_conn, **(config.get("connection") or {})}

    def _connect(self):
        return mysql.connector.connect(**self._conn_cfg)

    def _split_pk(self, primary_key: str) -> list[Any]:
        if len(self._pk_fields) == 1:
            return [primary_key]
        parts = str(primary_key).split(self._pk_sep)
        if len(parts) != len(self._pk_fields):
            raise ValueError(
                f"Expected {len(self._pk_fields)} PK parts separated by "
                f"{self._pk_sep!r}; got {primary_key!r}"
            )
        return parts

    def _pk_where(self) -> str:
        return " AND ".join(f"`{f}` = %s" for f in self._pk_fields)

    def _encode_pk(self, payload: dict) -> str:
        return self._pk_sep.join(str(payload[f]) for f in self._pk_fields)

    def _run(self, sql: str, params: Iterable[Any] = (), *, fetch: str | None = None,
             dictionary: bool = False) -> Any:
        conn = self._connect()
        try:
            cur = conn.cursor(dictionary=dictionary)
            try:
                try:
                    cur.execute(sql, tuple(params))
                except mysql.connector.IntegrityError as exc:
                    # FK / uniqueness / NOT NULL violations are bad client input.
                    raise ValueError(f"Database integrity error: {exc.msg}") from exc
                if fetch == "one":
                    return cur.fetchone()
                if fetch == "all":
                    return cur.fetchall()
                conn.commit()
                return cur.rowcount
            finally:
                cur.close()
        finally:
            conn.close()

    def retrieveByPrimaryKey(self, primary_key: str) -> dict:
        sql = f"SELECT * FROM `{self._table}` WHERE {self._pk_where()} LIMIT 1"
        row = self._run(sql, self._split_pk(primary_key), fetch="one", dictionary=True)
        return dict(row) if row else {}

    def retrieveByTemplate(self, template: dict) -> list[dict]:
        if template:
            where = " AND ".join(f"`{k}` = %s" for k in template)
            sql = f"SELECT * FROM `{self._table}` WHERE {where}"
            params = tuple(template.values())
        else:
            sql = f"SELECT * FROM `{self._table}`"
            params = ()
        rows = self._run(sql, params, fetch="all", dictionary=True) or []
        return [dict(r) for r in rows]

    def create(self, payload: dict) -> str:
        if not payload:
            raise ValueError("payload is empty")
        for f in self._pk_fields:
            if payload.get(f) in (None, ""):
                raise ValueError(f"Missing primary key field {f!r} on create")
        cols = list(payload.keys())
        col_list = ", ".join(f"`{c}`" for c in cols)
        placeholders = ", ".join(["%s"] * len(cols))
        sql = f"INSERT INTO `{self._table}` ({col_list}) VALUES ({placeholders})"
        self._run(sql, [payload[c] for c in cols])
        return self._encode_pk(payload)

    def updateByPrimaryKey(self, primary_key: str, payload: dict) -> int:
        cols = [c for c in payload if c not in self._pk_fields]
        if not cols:
            return 0
        set_clause = ", ".join(f"`{c}` = %s" for c in cols)
        sql = f"UPDATE `{self._table}` SET {set_clause} WHERE {self._pk_where()}"
        params = [payload[c] for c in cols] + self._split_pk(primary_key)
        return int(self._run(sql, params) or 0)

    def deleteByPrimaryKey(self, primary_key: str) -> int:
        sql = f"DELETE FROM `{self._table}` WHERE {self._pk_where()}"
        return int(self._run(sql, self._split_pk(primary_key)) or 0)
