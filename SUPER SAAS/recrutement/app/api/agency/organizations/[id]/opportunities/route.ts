import { z } from 'zod';
import { listOpenOpportunities } from '@/lib/server/agency';
import {
  ApiError,
  handleApiError,
  requirePlatformStaff,
} from '@/lib/server/http';

export async function GET(
  _request: Request,
  { params }: { params: Promise<{ id: string }> },
) {
  try {
    await requirePlatformStaff();
    const { id } = await params;
    if (!z.uuid().safeParse(id).success)
      throw new ApiError(400, 'Organisation invalide', 'VALIDATION_ERROR');
    const opportunities = await listOpenOpportunities(id);
    return Response.json({ opportunities });
  } catch (error) {
    return handleApiError(error);
  }
}
