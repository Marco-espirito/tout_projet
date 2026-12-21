# NEXUS Identity v0.3 — Organizations

Local development update for v0.2. Keep the existing `.env`, Git repository and database volume. Commit v0.2 before applying; back up PostgreSQL. Extract this archive into the existing project root, then `docker compose up --build -d`.

## Features
- Create organizations, list memberships, create/list shared workspaces independent from personal workspaces.
- Owner, Admin, Member, Viewer roles. Owners manage roles and removal. Admins invite Member/Viewer, owners can also invite Admin. Only Owner/Admin see the member list. Viewer cannot create shared workspaces. Owner cannot be removed/demoted.
- Invitation token (256 bits of random entropy), stored as SHA-256 digest, bound to account email, expires after 24 hours and single use. Share privately with the intended recipient; no automatic email delivery. Demotion/removal revokes pending invitations from that admin; removal revokes pending invitations addressed to that member.
- Tenant permissions verified on API calls. Tenant writes serialized on organization row in PostgreSQL. Existing personal workspaces unchanged. Application-level tenant isolation, not PostgreSQL RLS.

## API (prefix /api/v1/organizations)
GET / ; POST / (actual path without trailing slash)
GET /{org_id}/members
GET, POST /{org_id}/workspaces
POST /{org_id}/invitations
POST /accept-invitation
PATCH, DELETE /{org_id}/members/{member_id}
All mutations require X-Nexus-Request: 1 and authentication cookies. See Swagger.

## Tests
13 pytest tests passed in SQLite including existing v0.2 tests, unauthorized access, viewer write rejection, role escalation rejection, invite email binding, single use, owner protection, admin demotion, and membership removal. Migration 0002 -> 0003 verified on SQLite with an existing workspace. PostgreSQL runtime, concurrent transactions, TypeScript/Vite build and browser interactions not verified here (npm dependencies unavailable in offline cache). Run `docker compose exec frontend npm run build` locally. Do not deploy publicly. Still needed: verified emails, password recovery, rate limits, audit trail, invitation listing/manual cancellation, MFA, tenant-specific teams and PostgreSQL integration tests; production security review. Owner transfer and organization deletion are intentionally omitted. No new environment variables.
