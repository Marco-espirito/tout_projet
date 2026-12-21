import { beforeEach, describe, expect, it } from 'vitest';
import { GET as me } from '@/app/api/auth/me/route';
import { PATCH as patchProfile } from '@/app/api/candidate/profile/route';
import { POST as createCandidate } from '@/app/api/candidates/route';
import { GET as listCandidates } from '@/app/api/candidates/route';
import { createSession } from '@/lib/server/auth';
import {
  listCandidatePool,
  listClientOrganizations,
} from '@/lib/server/agency';
import { db, tenantTransaction } from '@/lib/server/db';
import { jsonRequest, registerAccount, resetTestCookies } from './helpers';

async function currentUser() {
  const response = await me();
  const body = (await response.json()) as {
    user: { id: string; organizationId: string };
  };
  return body.user;
}

beforeEach(() => {
  resetTestCookies();
});

describe('Agency propose flow against a real database', () => {
  it('proposes a candidate profile to a client organization, idempotently', async () => {
    await registerAccount({ accountType: 'CANDIDATE' });
    const candidateUser = await currentUser();
    const profileResponse = await patchProfile(
      jsonRequest('/api/candidate/profile', 'PATCH', {
        headline: 'Ingénieure logiciel',
        skills: ['TypeScript', 'PostgreSQL'],
      }),
    );
    const { profile } = (await profileResponse.json()) as {
      profile: { id: string };
    };

    resetTestCookies();
    await registerAccount({ accountType: 'RECRUITER' });
    const clientUser = await currentUser();
    const recruiterProfileResponse = await patchProfile(
      jsonRequest('/api/candidate/profile', 'PATCH', {
        headline: 'Profil interne recruteur',
      }),
    );
    const recruiterProfile = (await recruiterProfileResponse.json()) as {
      profile: { id: string };
    };
    const [legacy] = await tenantTransaction(
      clientUser.organizationId,
      (sql) => sql<Array<{ id: string }>>`
        insert into candidates (organization_id, first_name, last_name)
        values (${clientUser.organizationId}, 'Ancien', 'Candidat') returning id`,
    );

    resetTestCookies();
    await registerAccount({ accountType: 'RECRUITER' });
    const staffUser = await currentUser();
    await db()`insert into platform_staff (user_id) values (${staffUser.id})`;
    const poolIds = (await listCandidatePool()).map(
      (item) => item.candidateProfileId,
    );
    expect(poolIds).toContain(profile.id);
    expect(poolIds).not.toContain(recruiterProfile.profile.id);
    const clients = await listClientOrganizations();
    expect(clients.map((item) => item.organizationId)).toContain(
      clientUser.organizationId,
    );
    expect(clients.map((item) => item.organizationId)).not.toContain(
      candidateUser.organizationId,
    );

    const { POST: propose } = await import('@/app/api/agency/propose/route');
    const first = await propose(
      jsonRequest('/api/agency/propose', 'POST', {
        candidateProfileId: profile.id,
        sourceOrganizationId: candidateUser.organizationId,
        targetOrganizationId: clientUser.organizationId,
      }),
    );
    expect(first.status).toBe(201);
    const firstBody = (await first.json()) as {
      candidateId: string;
      duplicate: boolean;
    };
    expect(firstBody.duplicate).toBe(false);

    const second = await propose(
      jsonRequest('/api/agency/propose', 'POST', {
        candidateProfileId: profile.id,
        sourceOrganizationId: candidateUser.organizationId,
        targetOrganizationId: clientUser.organizationId,
      }),
    );
    expect(second.status).toBe(200);
    const secondBody = (await second.json()) as {
      candidateId: string;
      duplicate: boolean;
    };
    expect(secondBody.duplicate).toBe(true);
    expect(secondBody.candidateId).toBe(firstBody.candidateId);

    const [opportunity] = await tenantTransaction(
      clientUser.organizationId,
      async (sql) => {
        const [company] = await sql<Array<{ id: string }>>`
          insert into companies (organization_id, name)
          values (${clientUser.organizationId}, 'Entreprise test') returning id`;
        return sql<Array<{ id: string }>>`
          insert into opportunities (organization_id, company_id, title)
          values (${clientUser.organizationId}, ${company.id}, 'Poste test') returning id`;
      },
    );
    const proposedForJob = await propose(
      jsonRequest('/api/agency/propose', 'POST', {
        candidateProfileId: profile.id,
        sourceOrganizationId: candidateUser.organizationId,
        targetOrganizationId: clientUser.organizationId,
        opportunityId: opportunity.id,
      }),
    );
    expect(proposedForJob.status).toBe(200);
    expect((await proposedForJob.json()).applicationCreated).toBe(true);
    const proposedAgain = await propose(
      jsonRequest('/api/agency/propose', 'POST', {
        candidateProfileId: profile.id,
        sourceOrganizationId: candidateUser.organizationId,
        targetOrganizationId: clientUser.organizationId,
        opportunityId: opportunity.id,
      }),
    );
    expect((await proposedAgain.json()).applicationCreated).toBe(false);

    const wrongTarget = await propose(
      jsonRequest('/api/agency/propose', 'POST', {
        candidateProfileId: profile.id,
        sourceOrganizationId: candidateUser.organizationId,
        targetOrganizationId: candidateUser.organizationId,
      }),
    );
    expect(wrongTarget.status).toBe(404);

    resetTestCookies();
    await createSession(clientUser.id, clientUser.organizationId);
    const visible = await listCandidates();
    const listed = (await visible.json()) as {
      candidates: Array<{ id: string }>;
    };
    expect(listed.candidates.map((item) => item.id)).toContain(
      firstBody.candidateId,
    );
    expect(listed.candidates.map((item) => item.id)).not.toContain(legacy.id);
  });

  it('rejects a proposal from a session that is not platform staff', async () => {
    await registerAccount({ accountType: 'RECRUITER' });
    const { POST: propose } = await import('@/app/api/agency/propose/route');
    const response = await propose(
      jsonRequest('/api/agency/propose', 'POST', {
        candidateProfileId: '00000000-0000-0000-0000-000000000000',
        sourceOrganizationId: '00000000-0000-0000-0000-000000000000',
        targetOrganizationId: '00000000-0000-0000-0000-000000000000',
      }),
    );
    expect(response.status).toBe(403);
  });

  it('blocks a client organization from creating a candidate directly', async () => {
    await registerAccount({ accountType: 'RECRUITER' });
    const response = await createCandidate(
      jsonRequest('/api/candidates', 'POST', {
        firstName: 'Jean',
        lastName: 'Dupont',
      }),
    );
    expect(response.status).toBe(403);
  });
});
