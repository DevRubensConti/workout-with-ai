import { CalendarDays, Dumbbell } from 'lucide-react';
import Link from 'next/link';

import { levelBadgeClass, levelLabel } from '@/lib/exercises';
import type { CommunityPlanSummary } from '@/lib/workouts';

export function CommunityPlanCard({ plan }: { plan: CommunityPlanSummary }) {
  return (
    <Link
      href={`/community/${plan.id}`}
      className="bg-card hover:border-primary/50 focus-visible:ring-ring flex h-full flex-col gap-4 rounded-xl border p-5 transition-colors focus-visible:ring-2"
    >
      <div className="space-y-2">
        <h2 className="text-lg font-semibold break-words">{plan.name}</h2>
        <p className="text-muted-foreground text-sm">por {plan.author_name}</p>
        <div className="flex flex-wrap gap-2">
          {plan.goal && (
            <span className="bg-muted rounded-full px-2.5 py-1 text-xs font-medium">
              {plan.goal}
            </span>
          )}
          {plan.level && (
            <span
              className={`rounded-full px-2.5 py-1 text-xs font-medium ${levelBadgeClass(plan.level)}`}
            >
              {levelLabel(plan.level)}
            </span>
          )}
        </div>
      </div>
      <div className="text-muted-foreground mt-auto flex flex-wrap gap-x-4 gap-y-2 text-sm">
        <span className="inline-flex items-center gap-1">
          <CalendarDays aria-hidden className="size-4" />
          {plan.day_count} {plan.day_count === 1 ? 'dia' : 'dias'}
        </span>
        <span className="inline-flex items-center gap-1">
          <Dumbbell aria-hidden className="size-4" />
          {plan.exercise_count}{' '}
          {plan.exercise_count === 1 ? 'exercício' : 'exercícios'}
        </span>
      </div>
    </Link>
  );
}
