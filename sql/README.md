# PostgreSQL scripts (ЛР № 4)

Execute **in this order** on a fresh PostgreSQL 16 database `pawnshop`:

```bash
psql -U pawn -d pawnshop -f sql/01_schema.sql
psql -U pawn -d pawnshop -f sql/02_seed.sql
```

On an existing database created by the application's SQLAlchemy startup hook, do **not**
run `01_schema.sql` again: run only `02_seed.sql` (it is idempotent on primary keys).
The SQL scripts are retained as the required standalone deployment route; `python seed.py`
provides a second method that initializes demo users for offline SQLite tests.

Demo credentials in `02_seed.sql` are from laboratory work 2. They are NOT safe
for publicly accessible services.
