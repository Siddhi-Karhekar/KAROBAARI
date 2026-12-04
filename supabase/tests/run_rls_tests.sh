#!/usr/bin/env bash
# Runs the RLS checks against a throwaway local PostgreSQL cluster.
# Requires PostgreSQL 15+ server binaries (initdb, pg_ctl) on PATH or in PG_BIN.
set -euo pipefail

script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
repo_root="$(cd "${script_dir}/../.." && pwd)"
pg_bin="${PG_BIN:-$(dirname "$(command -v initdb || echo /usr/lib/postgresql/16/bin/initdb)")}"
data_dir="$(mktemp -d)"
port="${PG_TEST_PORT:-54329}"

cleanup() {
    "${pg_bin}/pg_ctl" -D "${data_dir}" stop -m immediate >/dev/null 2>&1 || true
    rm -rf "${data_dir}"
}
trap cleanup EXIT

"${pg_bin}/initdb" -D "${data_dir}" -U postgres --auth=trust >/dev/null
"${pg_bin}/pg_ctl" -D "${data_dir}" -o "-p ${port} -k ${data_dir}" -w start >/dev/null

run_sql() {
    psql -v ON_ERROR_STOP=1 -q -h "${data_dir}" -p "${port}" -U postgres -d postgres -f "$1"
}

run_sql "${script_dir}/local_supabase_stub.sql"
for migration in "${repo_root}"/supabase/migrations/*.sql; do
    run_sql "${migration}"
done
run_sql "${script_dir}/rls_test.sql"
