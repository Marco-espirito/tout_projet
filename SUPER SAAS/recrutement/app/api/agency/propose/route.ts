import { z } from 'zod';
import { proposeCandidate } from '@/lib/server/agency';
import { audit } from '@/lib/server/audit';
import {
  handleApiError,
  readJson,
  requirePlatformStaff,
} from '@/lib/server/http';

const proposal = z.object({
  candidateProfileId: z.uuid(),
  sourceOrganizationId: z.uuid(),
  targetOrganizationId: z.uuid(),
  opportunityId: z.uuid().optional(),
});

export async function POST(request: Request) {
  try {
    const session = await requirePlatformStaff();
    const body = await readJson(request, proposal);
    const result = await proposeCandidate({
      candidateProfileId: body.candidateProfileId,
      sourceOrganizationId: body.sourceOrganizationId,
      targetOrganizationId: body.targetOrganizationId,
      opportunityId: body.opportunityId,
      proposedByUserId: session.id,
    });
    await audit({
      organizationId: body.targetOrganizationId,
      actorId: session.id,
      action: 'agency.candidate_proposed',
      entityType: 'candidate',
      entityId: result.candidateId,
      request,
      metadata: {
        candidateProfileId: body.candidateProfileId,
        duplicate: result.duplicate,
      },
    });
    return Response.json(result, { status: result.duplicate ? 200 : 201 });
  } catch (error) {
    return handleApiError(error);
  }
}
