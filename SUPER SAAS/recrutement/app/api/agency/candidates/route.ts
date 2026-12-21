import { listCandidatePool } from '@/lib/server/agency';
import { handleApiError, requirePlatformStaff } from '@/lib/server/http';

export async function GET() {
  try {
    await requirePlatformStaff();
    const candidates = await listCandidatePool();
    return Response.json({ candidates });
  } catch (error) {
    return handleApiError(error);
  }
}
