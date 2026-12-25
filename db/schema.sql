CREATE TABLE rooms (
  code text PRIMARY KEY,
  block text NOT NULL,
  floor integer NOT NULL,
  kind text NOT NULL,
  send_photos_to_ai boolean NOT NULL DEFAULT true
);

CREATE TABLE accounts (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  email text NOT NULL UNIQUE,
  password_hash text NOT NULL,
  name text NOT NULL,
  role text NOT NULL CHECK (role IN ('technician', 'dispatcher')),
  team text CHECK (team IN ('Điện', 'Điện lạnh', 'CNTT', 'Nội thất')),
  CHECK ((role = 'technician') = (team IS NOT NULL))
);

CREATE TABLE sessions (
  token_hash text PRIMARY KEY,
  account_id bigint NOT NULL REFERENCES accounts ON DELETE CASCADE,
  expires_at timestamptz NOT NULL
);

CREATE TABLE login_failures (
  email text NOT NULL,
  failed_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX login_failures_by_email ON login_failures (email, failed_at);

CREATE SEQUENCE ticket_number;

CREATE TABLE tickets (
  code text PRIMARY KEY,
  room_code text NOT NULL REFERENCES rooms,
  device text NOT NULL,
  symptom text NOT NULL,
  name text NOT NULL,
  priority text NOT NULL CHECK (priority IN ('urgent', 'high', 'normal', 'low')),
  priority_from text NOT NULL
    CHECK (priority_from IN ('default', 'rule', 'ai', 'staff')),
  status text NOT NULL DEFAULT 'waiting'
    CHECK (status IN ('waiting', 'assigned', 'doing', 'paused', 'done', 'dropped')),
  team text,
  reporter text NOT NULL,
  note text NOT NULL DEFAULT '',
  photo text,
  after_photo text,
  ai jsonb,
  pause_reason text,
  drop_reason text,
  close_note text NOT NULL DEFAULT '',
  used_parts jsonb NOT NULL DEFAULT '{}',
  reopened boolean NOT NULL DEFAULT false,
  reported_at timestamptz NOT NULL DEFAULT now(),
  assigned_at timestamptz,
  started_at timestamptz,
  closed_at timestamptz,
  dropped_at timestamptz
);

CREATE UNIQUE INDEX one_open_ticket ON tickets (room_code, device, symptom)
  WHERE status NOT IN ('done', 'dropped');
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
  before jsonb NOT NULL DEFAULT '{}',
  created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX events_by_ticket ON ticket_events (ticket_code, id);
