"""Run the same tests on PostgreSQL: with KIT_TEST_POSTGRES_URL set, each client gets its own throwaway schema."""
import os
from urllib.parse import parse_qsl, quote, urlencode, urlsplit, urlunsplit
from uuid import uuid4


def postgres_schema(stack) -> str:
    base = os.environ.get("KIT_TEST_POSTGRES_URL")
    if not base:
        return ""
    import psycopg
    from psycopg import sql
    schema = "kit_" + uuid4().hex
    with psycopg.connect(base, autocommit=True) as raw:
        raw.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))

    def drop():
        with psycopg.connect(base, autocommit=True) as raw:
            raw.execute(sql.SQL("DROP SCHEMA IF EXISTS {} CASCADE").format(sql.Identifier(schema)))
    stack.callback(drop)
    parts = urlsplit(base)
    query = dict(parse_qsl(parts.query))
    query["options"] = f"-c search_path={schema}"
    return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(query, quote_via=quote), parts.fragment))
