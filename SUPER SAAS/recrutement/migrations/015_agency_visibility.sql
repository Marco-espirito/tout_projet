-- Keep 014 immutable: it may already be recorded by the Docker migrator.
-- Candidate-only organizations are not client organizations.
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
  SELECT o.id, o.name, coalesce(b.plan, 'FREE'),
    (SELECT count(*) FROM memberships m WHERE m.organization_id = o.id),
    o.created_at
  FROM organizations o
  LEFT JOIN organization_billing b ON b.organization_id = o.id
  WHERE o.is_agency = false
    AND EXISTS (
      SELECT 1 FROM memberships m
      WHERE m.organization_id = o.id AND m.role IN ('OWNER', 'ADMIN', 'RECRUITER')
    )
  ORDER BY o.created_at DESC;
$$;

-- The global pool contains only self-registered candidates, not profiles
-- belonging to recruiters or the agency team.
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
  SELECT cp.id, cp.organization_id, cp.user_id, u.name, u.email,
    cp.headline, cp.location, cp.skills, cp.salary_min, cp.salary_max,
    cp.remote_preference, cp.primary_document_id, cp.created_at
  FROM candidate_profiles cp
  JOIN users u ON u.id = cp.user_id
  JOIN organizations o ON o.id = cp.organization_id
  WHERE o.is_agency = false
    AND EXISTS (
      SELECT 1 FROM memberships m
      WHERE m.organization_id = cp.organization_id
        AND m.user_id = cp.user_id AND m.role = 'CANDIDATE'
    )
    AND NOT EXISTS (
      SELECT 1 FROM memberships m
      WHERE m.organization_id = cp.organization_id
        AND m.role IN ('OWNER', 'ADMIN', 'RECRUITER')
    )
  ORDER BY cp.created_at DESC;
$$;

CREATE INDEX IF NOT EXISTS candidate_proposals_candidate_idx
  ON candidate_proposals (organization_id, candidate_id);
