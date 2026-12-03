#!/bin/sh
set -eu

psql --set=ON_ERROR_STOP=1 \
  --set=conversation_password="$CONVERSATION_DB_PASSWORD" \
  --set=identity_password="$IDENTITY_DB_PASSWORD" \
  --set=ticket_password="$TICKET_DB_PASSWORD" \
  --set=booking_password="$BOOKING_DB_PASSWORD" \
  --set=agent_password="$AGENT_DB_PASSWORD" \
  --set=knowledge_password="$KNOWLEDGE_DB_PASSWORD" \
  --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" <<-'SQL'
SELECT 'CREATE ROLE conversation_user LOGIN' WHERE NOT EXISTS
  (SELECT FROM pg_roles WHERE rolname = 'conversation_user')\gexec
SELECT 'CREATE ROLE identity_user LOGIN' WHERE NOT EXISTS
  (SELECT FROM pg_roles WHERE rolname = 'identity_user')\gexec
SELECT 'CREATE ROLE ticket_user LOGIN' WHERE NOT EXISTS
  (SELECT FROM pg_roles WHERE rolname = 'ticket_user')\gexec
SELECT 'CREATE ROLE booking_user LOGIN' WHERE NOT EXISTS
  (SELECT FROM pg_roles WHERE rolname = 'booking_user')\gexec
SELECT 'CREATE ROLE agent_user LOGIN' WHERE NOT EXISTS
  (SELECT FROM pg_roles WHERE rolname = 'agent_user')\gexec
SELECT 'CREATE ROLE knowledge_user LOGIN' WHERE NOT EXISTS
  (SELECT FROM pg_roles WHERE rolname = 'knowledge_user')\gexec

ALTER ROLE conversation_user PASSWORD :'conversation_password';
ALTER ROLE identity_user PASSWORD :'identity_password';
ALTER ROLE ticket_user PASSWORD :'ticket_password';
ALTER ROLE booking_user PASSWORD :'booking_password';
ALTER ROLE agent_user PASSWORD :'agent_password';
ALTER ROLE knowledge_user PASSWORD :'knowledge_password';

SELECT 'CREATE DATABASE conversation_db OWNER conversation_user' WHERE NOT EXISTS
  (SELECT FROM pg_database WHERE datname = 'conversation_db')\gexec
SELECT 'CREATE DATABASE identity_db OWNER identity_user' WHERE NOT EXISTS
  (SELECT FROM pg_database WHERE datname = 'identity_db')\gexec
SELECT 'CREATE DATABASE ticket_db OWNER ticket_user' WHERE NOT EXISTS
  (SELECT FROM pg_database WHERE datname = 'ticket_db')\gexec
SELECT 'CREATE DATABASE booking_db OWNER booking_user' WHERE NOT EXISTS
  (SELECT FROM pg_database WHERE datname = 'booking_db')\gexec
SELECT 'CREATE DATABASE agent_db OWNER agent_user' WHERE NOT EXISTS
  (SELECT FROM pg_database WHERE datname = 'agent_db')\gexec
SELECT 'CREATE DATABASE knowledge_db OWNER knowledge_user' WHERE NOT EXISTS
  (SELECT FROM pg_database WHERE datname = 'knowledge_db')\gexec
SQL

psql --set=ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname booking_db <<-'SQL'
CREATE EXTENSION IF NOT EXISTS btree_gist;
SQL

