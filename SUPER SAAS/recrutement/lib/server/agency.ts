import 'server-only';
import { db, jsonValue, tenantTransaction } from './db';
import { ApiError } from './http';

function splitName(fullName: string) {
  const parts = fullName.trim().split(/\s+/);
  return {
    firstName: parts.length > 1 ? parts.slice(0, -1).join(' ') : parts[0],
    lastName: parts.length > 1 ? (parts.at(-1) ?? '') : '',
  };
}

export type ClientOrganization = {
  organizationId: string;
  name: string;
  plan: string;
  seatsUsed: number;
  createdAt: Date;
};

export async function listClientOrganizations() {
  return db()<Array<ClientOrganization>>`
    select organization_id as "organizationId", name, plan,
      seats_used as "seatsUsed", created_at as "createdAt"
    from admin_list_client_organizations()`;
}

export type PooledCandidate = {
  candidateProfileId: string;
  organizationId: string;
  userId: string;
  name: string;
  email: string;
  headline: string | null;
  location: string | null;
  skills: string[];
  salaryMin: number | null;
  salaryMax: number | null;
  remotePreference: string;
  primaryDocumentId: string | null;
  createdAt: Date;
};

export async function listCandidatePool() {
  return db()<Array<PooledCandidate>>`
    select candidate_profile_id as "candidateProfileId", organization_id as "organizationId",
      user_id as "userId", name, email::text, headline, location, skills,
      salary_min as "salaryMin", salary_max as "salaryMax",
      remote_preference as "remotePreference", primary_document_id as "primaryDocumentId",
      created_at as "createdAt"
    from admin_list_candidate_pool()`;
}

export type OpenOpportunity = {
  id: string;
  title: string;
  companyName: string;
};

export async function listOpenOpportunities(organizationId: string) {
  return tenantTransaction(
    organizationId,
    (sql) => sql<Array<OpenOpportunity>>`
      select o.id, o.title, c.name as "companyName"
      from opportunities o join companies c on c.id = o.company_id
      join organizations client on client.id = o.organization_id
      where o.organization_id = ${organizationId} and o.status = 'OPEN'
        and client.is_agency = false
        and exists (select 1 from memberships m where m.organization_id = client.id
          and m.role in ('OWNER', 'ADMIN', 'RECRUITER'))
      order by o.updated_at desc limit 100`,
  );
}

export async function proposeCandidate(input: {
  candidateProfileId: string;
  sourceOrganizationId: string;
  targetOrganizationId: string;
  proposedByUserId: string;
  opportunityId?: string;
}) {
  const [profile] = await tenantTransaction(
    input.sourceOrganizationId,
    (sql) => sql<
      Array<{
        userId: string;
        name: string;
        email: string;
        headline: string | null;
        location: string | null;
        skills: string[];
      }>
    >`
      select cp.user_id as "userId", u.name, u.email::text, cp.headline, cp.location, cp.skills
      from candidate_profiles cp
      join users u on u.id = cp.user_id
      join organizations source_org on source_org.id = cp.organization_id
      where cp.id = ${input.candidateProfileId} and cp.organization_id = ${input.sourceOrganizationId}
        and source_org.is_agency = false
        and exists (select 1 from memberships m where m.organization_id = cp.organization_id
          and m.user_id = cp.user_id and m.role = 'CANDIDATE')
        and not exists (select 1 from memberships m where m.organization_id = cp.organization_id
          and m.role in ('OWNER', 'ADMIN', 'RECRUITER'))`,
  );
  if (!profile)
    throw new ApiError(404, 'Profil candidat introuvable', 'NOT_FOUND');

  return tenantTransaction(input.targetOrganizationId, async (sql) => {
    const [target] = await sql`
      select id from organizations o where o.id = ${input.targetOrganizationId}
        and o.is_agency = false
        and exists (select 1 from memberships m where m.organization_id = o.id
          and m.role in ('OWNER', 'ADMIN', 'RECRUITER'))`;
    if (!target)
      throw new ApiError(404, 'Organisation cliente introuvable', 'NOT_FOUND');

    // Serialize concurrent proposals for the same pair before checking for an
    // existing row; otherwise two requests can race on the unique constraint.
    await sql`select pg_advisory_xact_lock(hashtextextended(${`${input.targetOrganizationId}:${input.candidateProfileId}`}, 0))`;

    async function attachOpportunity(candidateId: string) {
      if (!input.opportunityId) return false;
      const [opportunity] = await sql<
        Array<{ title: string; companyId: string }>
      >`select title, company_id as "companyId" from opportunities
        where id = ${input.opportunityId} and organization_id = ${input.targetOrganizationId}
          and status = 'OPEN'`;
      if (!opportunity)
        throw new ApiError(404, 'Opportunité ouverte introuvable', 'NOT_FOUND');
      const [application] = await sql<Array<{ id: string }>>`
        insert into applications (organization_id, candidate_id, opportunity_id, company_id, role_title, stage)
        select ${input.targetOrganizationId}, ${candidateId}, ${input.opportunityId},
          ${opportunity.companyId}, ${opportunity.title}, 'TO_APPLY'
        where not exists (
          select 1 from applications where organization_id = ${input.targetOrganizationId}
            and candidate_id = ${candidateId} and opportunity_id = ${input.opportunityId}
        ) returning id`;
      return Boolean(application);
    }

    const [existing] = await sql<Array<{ candidateId: string }>>`
      select candidate_id as "candidateId" from candidate_proposals
      where organization_id = ${input.targetOrganizationId}
        and candidate_profile_id = ${input.candidateProfileId}`;
    if (existing)
      return {
        candidateId: existing.candidateId,
        duplicate: true,
        applicationCreated: await attachOpportunity(existing.candidateId),
      };

    const { firstName, lastName } = splitName(profile.name);
    const [candidate] = await sql<Array<{ id: string }>>`
      insert into candidates (organization_id, first_name, last_name, email, headline, location, skills, source)
      values (
        ${input.targetOrganizationId}, ${firstName}, ${lastName}, ${profile.email},
        ${profile.headline ?? null}, ${profile.location ?? null},
        ${sql.json(jsonValue(profile.skills))}, 'agency_proposal'
      )
      returning id`;

    await sql`insert into candidate_proposals
      (organization_id, candidate_profile_id, source_organization_id, candidate_id, opportunity_id, proposed_by)
      values (
        ${input.targetOrganizationId}, ${input.candidateProfileId}, ${input.sourceOrganizationId},
        ${candidate.id}, ${input.opportunityId ?? null}, ${input.proposedByUserId}
      )`;

    return {
      candidateId: candidate.id,
      duplicate: false,
      applicationCreated: await attachOpportunity(candidate.id),
    };
  });
}
