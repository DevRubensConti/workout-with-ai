import type { Metadata } from 'next';

import { CommunityPlanDetailView } from '@/components/workouts/community-plan-detail';
import { getCurrentUser } from '@/lib/auth';
import { requirePermissions } from '@/lib/permissions';

export const metadata: Metadata = { title: 'Ficha da comunidade' };

export default async function CommunityPlanPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const user = await getCurrentUser();
  if (!user) return null;
  requirePermissions(user.permissions, ['workouts:read']);
  const { id } = await params;

  return <CommunityPlanDetailView planId={id} />;
}
