import { z } from 'zod';
import { audit } from '@/lib/server/audit';
import { tenantTransaction } from '@/lib/server/db';
import {
  ApiError,
  handleApiError,
  requirePlatformStaff,
} from '@/lib/server/http';

export async function GET(
  request: Request,
  context: { params: Promise<{ id: string }> },
) {
  try {
    const session = await requirePlatformStaff();
    const { id } = await context.params;
    const organizationId = new URL(request.url).searchParams.get(
      'organizationId',
    );
    if (
      !z.uuid().safeParse(id).success ||
      !z.uuid().safeParse(organizationId).success
    )
      throw new ApiError(400, 'Profil candidat invalide', 'VALIDATION_ERROR');

    const [document] = await tenantTransaction(
      organizationId!,
      (sql) => sql<
        Array<{ documentId: string; name: string; content: Buffer }>
      >`
        select d.id as "documentId", d.name, b.content
        from candidate_profiles cp
        join organizations o on o.id = cp.organization_id
        join documents d on d.id = cp.primary_document_id and d.organization_id = cp.organization_id
        join document_blobs b on b.document_id = d.id
        where cp.id = ${id} and cp.organization_id = ${organizationId}
          and o.is_agency = false and d.mime_type = 'application/pdf'
          and exists (select 1 from memberships m where m.organization_id = cp.organization_id
            and m.user_id = cp.user_id and m.role = 'CANDIDATE')
          and not exists (select 1 from memberships m where m.organization_id = cp.organization_id
            and m.role in ('OWNER', 'ADMIN', 'RECRUITER'))`,
    );
    if (!document)
      throw new ApiError(404, 'CV principal introuvable', 'NOT_FOUND');
    await audit({
      organizationId: organizationId!,
      actorId: session.id,
      action: 'agency.candidate_cv.downloaded',
      entityType: 'document',
      entityId: document.documentId,
      request,
    });
    return new Response(new Uint8Array(document.content), {
      headers: {
        'content-type': 'application/pdf',
        'content-disposition': `attachment; filename*=UTF-8''${encodeURIComponent(document.name)}`,
        'cache-control': 'private, no-store',
        'x-content-type-options': 'nosniff',
      },
    });
  } catch (error) {
    return handleApiError(error);
  }
}
