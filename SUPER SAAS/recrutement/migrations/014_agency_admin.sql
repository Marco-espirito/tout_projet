-- Ajoute un rôle Admin global (équipe agence Nexora), transverse à toutes les
-- organisations clientes, qui propose des candidats du vivier auto-inscrit
-- aux organisations clientes. Le client ne voit que les candidats proposés.

ALTER TABLE organizations
  ADD COLUMN IF NOT EXISTS is_agency boolean NOT NULL DEFAULT false;

-- Table système (comme worker_heartbeats) : marque un utilisateur comme
-- membre de l'équipe Agence, indépendamment de toute organisation. Pas de
-- organization_id, donc pas de RLS ici.
CREATE TABLE IF NOT EXISTS platform_staff (
  user_id uuid PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
  created_at timestamptz NOT NULL DEFAULT now()
);

-- Journal des propositions de candidats faites par l'Agence à une
-- organisation cliente. Scopée à l'organisation CLIENTE (organization_id)
-- pour que le client puisse consulter qui lui a été proposé et quand.
CREATE TABLE IF NOT EXISTS candidate_proposals (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  organization_id uuid NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
  candidate_profile_id uuid NOT NULL REFERENCES candidate_profiles(id) ON DELETE CASCADE,
  source_organization_id uuid NOT NULL REFERENCES organizations(id),
  candidate_id uuid NOT NULL REFERENCES candidates(id) ON DELETE CASCADE,
  opportunity_id uuid REFERENCES opportunities(id) ON DELETE SET NULL,
  proposed_by uuid NOT NULL REFERENCES users(id),
  created_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE (organization_id, candidate_profile_id)
);
CREATE INDEX IF NOT EXISTS candidate_proposals_org_idx
  ON candidate_proposals (organization_id, created_at DESC);

ALTER TABLE candidate_proposals ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS tenant_isolation ON candidate_proposals;
CREATE POLICY tenant_isolation ON candidate_proposals
  USING (organization_id = nullif(current_setting('app.organization_id', true), '')::uuid)
  WITH CHECK (organization_id = nullif(current_setting('app.organization_id', true), '')::uuid);

-- Lectures transverses pour l'espace Agence : un db() nu (sans
-- app.organization_id) ne voit aucune ligne sous RLS, donc ces agrégations
-- doivent être SECURITY DEFINER, comme run_retention_sweep()/
-- generate_reminder_notifications(). L'autorisation (est-ce bien un membre
-- de platform_staff ?) est vérifiée côté applicatif avant l'appel.
CREATE OR REPLACE FUNCTION admin_list_client_organizations()
RETURNS TABLE (
  organization_id uuid,
  name text,
  plan text,
  seats_used bigint,
  created_at timestamptz
)
LANGUAGE sql
SECURITY DEFINER
SET search_path = public
STABLE
AS $$
  SELECT
    o.id,
    o.name,
    coalesce(b.plan, 'FREE'),
    (SELECT count(*) FROM memberships m WHERE m.organization_id = o.id),
    o.created_at
  FROM organizations o
  LEFT JOIN organization_billing b ON b.organization_id = o.id
  WHERE o.is_agency = false
  ORDER BY o.created_at DESC;
$$;

CREATE OR REPLACE FUNCTION admin_list_candidate_pool()
RETURNS TABLE (
  candidate_profile_id uuid,
  organization_id uuid,
  user_id uuid,
  name text,
  email citext,
  headline text,
  location text,
  skills text[],
  salary_min integer,
  salary_max integer,
  remote_preference text,
  primary_document_id uuid,
  created_at timestamptz
)
LANGUAGE sql
SECURITY DEFINER
SET search_path = public
STABLE
AS $$
  SELECT
    cp.id,
    cp.organization_id,
    cp.user_id,
    u.name,
    u.email,
    cp.headline,
    cp.location,
    cp.skills,
    cp.salary_min,
    cp.salary_max,
    cp.remote_preference,
    cp.primary_document_id,
    cp.created_at
  FROM candidate_profiles cp
  JOIN users u ON u.id = cp.user_id
  ORDER BY cp.created_at DESC;
$$;
