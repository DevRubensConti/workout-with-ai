import type { Metadata } from 'next';

import { CommunityCatalog } from '@/components/workouts/community-catalog';
import { getCurrentUser } from '@/lib/auth';
import { requirePermissions } from '@/lib/permissions';

export const metadata: Metadata = { title: 'Comunidade' };

export default async function CommunityPage() {
  const user = await getCurrentUser();
  if (!user) return null;
  requirePermissions(user.permissions, ['workouts:read']);

  return <CommunityCatalog />;
}
