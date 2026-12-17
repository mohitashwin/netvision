#!/bin/sh
# First-boot provisioning for the NetVision database (runs once per volume).
# Creates a dedicated non-superuser RUNTIME role and a separate MIGRATION role.
set -e

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "postgres" <<EOSQL
CREATE ROLE ${NV_MIGRATION_DB_USER} LOGIN PASSWORD '${NV_MIGRATION_DB_PASSWORD}' CREATEDB;
CREATE ROLE ${NV_DB_USER} LOGIN PASSWORD '${NV_DB_PASSWORD}';
CREATE DATABASE ${NV_DB_NAME} OWNER ${NV_MIGRATION_DB_USER};
GRANT CONNECT ON DATABASE ${NV_DB_NAME} TO ${NV_DB_USER};
EOSQL

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "${NV_DB_NAME}" <<EOSQL
-- Migration role owns the schema (database owner => owns public) and may CREATE.
GRANT ALL ON SCHEMA public TO ${NV_MIGRATION_DB_USER};
-- Runtime role: DML only. Default privileges cover tables/sequences created later
-- by the migration role, so the app never needs DDL rights.
GRANT USAGE ON SCHEMA public TO ${NV_DB_USER};
ALTER DEFAULT PRIVILEGES FOR ROLE ${NV_MIGRATION_DB_USER} IN SCHEMA public
    GRANT ALL ON TABLES TO ${NV_DB_USER};
ALTER DEFAULT PRIVILEGES FOR ROLE ${NV_MIGRATION_DB_USER} IN SCHEMA public
    GRANT ALL ON SEQUENCES TO ${NV_DB_USER};
ALTER DEFAULT PRIVILEGES FOR ROLE ${NV_MIGRATION_DB_USER} IN SCHEMA public
    GRANT USAGE ON SEQUENCES TO ${NV_DB_USER};
EOSQL

echo "NetVision roles provisioned: ${NV_MIGRATION_DB_USER} (ddl), ${NV_DB_USER} (dml)"
