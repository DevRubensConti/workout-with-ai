import type { Metadata } from 'next';

import { MembersPanel } from '@/components/social/members-panel';
import { getCurrentUser } from '@/lib/auth';
import { requirePermissions } from '@/lib/permissions';

export const metadata: Metadata = { title: 'Membros e amizades' };

export default async function MembersPage() {
  const user = await getCurrentUser();
  if (!user) return null;
  requirePermissions(user.permissions, ['profile:read']);

  return <MembersPanel canWrite={user.permissions.includes('profile:write')} />;
}
