import type { Metadata } from 'next';

import { MemberProfileView } from '@/components/social/member-profile';
import { getCurrentUser } from '@/lib/auth';
import { requirePermissions } from '@/lib/permissions';

export const metadata: Metadata = { title: 'Perfil na comunidade' };

export default async function MemberProfilePage({
  params,
}: {
  params: Promise<{ username: string }>;
}) {
  const user = await getCurrentUser();
  if (!user) return null;
  requirePermissions(user.permissions, ['profile:read']);
  const { username } = await params;

  return (
    <MemberProfileView
      key={username}
      username={username}
      canWrite={user.permissions.includes('profile:write')}
      canReadPlans={user.permissions.includes('workouts:read')}
    />
  );
}
