import { listClientOrganizations } from '@/lib/server/agency';
import { handleApiError, requirePlatformStaff } from '@/lib/server/http';

export async function GET() {
  try {
    await requirePlatformStaff();
    const organizations = await listClientOrganizations();
    return Response.json({ organizations });
  } catch (error) {
    return handleApiError(error);
  }
}
