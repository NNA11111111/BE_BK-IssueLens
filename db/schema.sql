CREATE TABLE rooms (
  code text PRIMARY KEY,
  block text NOT NULL,
  floor integer NOT NULL,
  kind text NOT NULL
);

CREATE TABLE accounts (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  email text NOT NULL UNIQUE,
  password_hash text NOT NULL,
  name text NOT NULL,
  role text NOT NULL CHECK (role IN ('technician', 'dispatcher')),
  team text
);

CREATE SEQUENCE ticket_number;

CREATE TABLE tickets (
  code text PRIMARY KEY,
  room_code text NOT NULL REFERENCES rooms,
  device text NOT NULL,
  symptom text NOT NULL,
  name text NOT NULL,
  priority text NOT NULL CHECK (priority IN ('urgent', 'high', 'normal', 'low')),
  status text NOT NULL DEFAULT 'waiting'
    CHECK (status IN ('waiting', 'assigned', 'doing', 'paused', 'done')),
  team text,
  reporter text NOT NULL,
  note text NOT NULL DEFAULT '',
  photo text,
  after_photo text,
  pause_reason text,
  close_note text NOT NULL DEFAULT '',
  used_parts jsonb NOT NULL DEFAULT '{}',
  reopened boolean NOT NULL DEFAULT false,
  reported_at timestamptz NOT NULL DEFAULT now(),
  assigned_at timestamptz,
  started_at timestamptz,
  closed_at timestamptz
);

CREATE UNIQUE INDEX one_open_ticket ON tickets (room_code, device, symptom)
  WHERE status <> 'done';
CREATE INDEX tickets_by_reporter ON tickets (reporter, reported_at);

CREATE TABLE confirmations (
  ticket_code text NOT NULL REFERENCES tickets ON DELETE CASCADE,
  reporter text NOT NULL,
  confirmed_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (ticket_code, reporter)
);

CREATE TABLE ticket_events (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  ticket_code text NOT NULL REFERENCES tickets ON DELETE CASCADE,
  account_id bigint REFERENCES accounts,
  action text NOT NULL,
  detail jsonb NOT NULL DEFAULT '{}',
  created_at timestamptz NOT NULL DEFAULT now()
);
