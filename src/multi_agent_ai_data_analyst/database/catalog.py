"""Read-only table discovery, row counts and effective privilege checks."""

from dataclasses import dataclass

from sqlalchemy import Engine, inspect, text


@dataclass(frozen=True, slots=True)
class TablePrivileges:
    table_name: str
    can_select: bool
    can_insert: bool
    can_update: bool
    can_delete: bool
    can_truncate: bool

    @property
    def is_read_only(self) -> bool:
        return self.can_select and not any(
            (
                self.can_insert,
                self.can_update,
                self.can_delete,
                self.can_truncate,
            )
        )


# PostgreSQL format() is polymorphic. Explicit casts give its
# variadic arguments concrete types when SQLAlchemy binds parameters.
PRIVILEGE_QUERY = text("""
    SELECT
        has_table_privilege(
            current_user,
            format(
                '%I.%I',
                CAST(:schema_name AS text),
                CAST(:table_name AS text)
            ),
            'SELECT'
        ) AS can_select,
        has_table_privilege(
            current_user,
            format(
                '%I.%I',
                CAST(:schema_name AS text),
                CAST(:table_name AS text)
            ),
            'INSERT'
        ) AS can_insert,
        has_table_privilege(
            current_user,
            format(
                '%I.%I',
                CAST(:schema_name AS text),
                CAST(:table_name AS text)
            ),
            'UPDATE'
        ) AS can_update,
        has_table_privilege(
            current_user,
            format(
                '%I.%I',
                CAST(:schema_name AS text),
                CAST(:table_name AS text)
            ),
            'DELETE'
        ) AS can_delete,
        has_table_privilege(
            current_user,
            format(
                '%I.%I',
                CAST(:schema_name AS text),
                CAST(:table_name AS text)
            ),
            'TRUNCATE'
        ) AS can_truncate
""")


def table_names(engine: Engine, schema: str = "business") -> list[str]:
    return sorted(inspect(engine).get_table_names(schema=schema))


def table_row_counts(engine: Engine, schema: str = "business") -> dict[str, int]:
    preparer = engine.dialect.identifier_preparer
    quoted_schema = preparer.quote_schema(schema)
    counts: dict[str, int] = {}

    with engine.connect() as connection:
        for name in table_names(engine, schema):
            quoted_table = preparer.quote(name)
            statement = f"SELECT count(*) FROM {quoted_schema}.{quoted_table}"
            count = connection.exec_driver_sql(statement).scalar_one()
            counts[name] = int(count)

    return counts


def table_privileges(engine: Engine, schema: str = "business") -> list[TablePrivileges]:
    results = []

    with engine.connect() as connection:
        for name in table_names(engine, schema):
            row = (
                connection.execute(
                    PRIVILEGE_QUERY,
                    {"schema_name": schema, "table_name": name},
                )
                .mappings()
                .one()
            )

            results.append(
                TablePrivileges(
                    table_name=name,
                    can_select=bool(row["can_select"]),
                    can_insert=bool(row["can_insert"]),
                    can_update=bool(row["can_update"]),
                    can_delete=bool(row["can_delete"]),
                    can_truncate=bool(row["can_truncate"]),
                )
            )

    return results
