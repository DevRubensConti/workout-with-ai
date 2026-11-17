'use client';

import { ArrowLeft, Copy, Dumbbell } from 'lucide-react';
import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { useEffect, useState } from 'react';
import { toast } from 'sonner';

import { ExerciseImageViewer } from '@/components/exercises/exercise-image-viewer';
import { Button } from '@/components/ui/button';
import { ApiError, apiFetch } from '@/lib/api';
import {
  equipmentLabel,
  levelBadgeClass,
  levelLabel,
  muscleLabel,
} from '@/lib/exercises';
import {
  formatDate,
  formatReps,
  formatRest,
  type CommunityPlanDetail as CommunityPlan,
  type PlanDetail,
} from '@/lib/workouts';
import { cn } from '@/lib/utils';

interface State {
  plan?: CommunityPlan;
  error?: string;
  notFound?: boolean;
}

function Chip({ children }: { children: React.ReactNode }) {
  return (
    <span className="bg-muted rounded-full px-2.5 py-1 text-xs font-medium">
      {children}
    </span>
  );
}

export function CommunityPlanDetailView({ planId }: { planId: string }) {
  const router = useRouter();
  const [state, setState] = useState<State | null>(null);
  const [copying, setCopying] = useState(false);
  const [retry, setRetry] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    apiFetch<CommunityPlan>(
      `/workouts/community/${encodeURIComponent(planId)}?locale=pt-BR`,
      { cache: 'no-store', signal: controller.signal }
    )
      .then((plan) => {
        if (!controller.signal.aborted) setState({ plan });
      })
      .catch((error: unknown) => {
        if (controller.signal.aborted) return;
        if (error instanceof ApiError && error.status === 404) {
          setState({ notFound: true });
          return;
        }
        setState({
          error:
            error instanceof ApiError
              ? error.message
              : 'Não foi possível carregar a ficha.',
        });
      });
    return () => controller.abort();
  }, [planId, retry]);

  async function copyPlan() {
    setCopying(true);
    try {
      const copied = await apiFetch<PlanDetail>(
        `/workouts/community/${encodeURIComponent(planId)}/copy`,
        { method: 'POST' }
      );
      toast.success('Ficha copiada para seus treinos anteriores.');
      router.push(`/workouts/${copied.id}`);
      router.refresh();
    } catch (error) {
      toast.error(
        error instanceof ApiError
          ? error.message
          : 'Não foi possível copiar esta ficha.'
      );
      setCopying(false);
    }
  }

  if (state === null) {
    return (
      <div
        aria-hidden
        className="container mx-auto max-w-4xl space-y-4 px-4 py-8"
      >
        <div className="bg-muted h-10 w-1/2 animate-pulse rounded" />
        <div className="bg-muted h-24 animate-pulse rounded-xl" />
        <div className="bg-muted h-24 animate-pulse rounded-xl" />
      </div>
    );
  }

  if (state.notFound || state.error || !state.plan) {
    return (
      <div className="container mx-auto max-w-xl px-4 py-16 text-center">
        <p className="text-lg font-semibold">
          {state.notFound ? 'Ficha não encontrada' : 'Algo deu errado'}
        </p>
        <p className="text-muted-foreground mt-2 text-sm">
          {state.notFound
            ? 'A publicação pode ter sido retirada do catálogo.'
            : state.error}
        </p>
        <div className="mt-6 flex justify-center gap-2">
          <Button variant="outline" asChild>
            <Link href="/community">Voltar à Comunidade</Link>
          </Button>
          {state.error && (
            <Button
              onClick={() => {
                setState(null);
                setRetry((value) => value + 1);
              }}
            >
              Tentar novamente
            </Button>
          )}
        </div>
      </div>
    );
  }

  const { plan } = state;

  return (
    <div className="container mx-auto max-w-4xl space-y-6 px-4 py-8 md:px-6">
      <Link
        href="/community"
        className="text-muted-foreground hover:text-foreground inline-flex items-center gap-1 text-sm"
      >
        <ArrowLeft aria-hidden className="size-4" /> Comunidade
      </Link>

      <header className="flex flex-wrap items-start justify-between gap-4">
        <div className="min-w-0 flex-1 basis-64 space-y-3">
          <div className="space-y-1">
            <p className="text-muted-foreground text-sm">
              Compartilhado por {plan.author_name}
            </p>
            <h1 className="text-2xl font-bold tracking-tight md:text-3xl">
              {plan.name}
            </h1>
          </div>
          <div className="flex flex-wrap gap-2">
            {plan.goal && <Chip>{plan.goal}</Chip>}
            {plan.level && (
              <span
                className={cn(
                  'rounded-full px-2.5 py-1 text-xs font-medium',
                  levelBadgeClass(plan.level)
                )}
              >
                {levelLabel(plan.level)}
              </span>
            )}
          </div>
          <p className="text-muted-foreground text-xs">
            {plan.day_count} {plan.day_count === 1 ? 'dia' : 'dias'} ·{' '}
            {plan.exercise_count}{' '}
            {plan.exercise_count === 1 ? 'exercício' : 'exercícios'} · publicado
            em {formatDate(plan.published_at)}
          </p>
        </div>
        <Button onClick={copyPlan} disabled={copying}>
          <Copy aria-hidden />
          {copying ? 'Copiando…' : 'Copiar para meus treinos'}
        </Button>
      </header>

      <p className="bg-muted/60 text-muted-foreground rounded-lg border px-4 py-3 text-sm">
        A cópia será independente e ficará nos seus treinos anteriores. Revise
        a prescrição e adapte-a às suas necessidades antes de usar.
      </p>

      <div className="flex gap-2 overflow-x-auto pb-1 [&::-webkit-scrollbar]:hidden">
        {plan.days.map((day) => (
          <span
            key={`${day.position}-${day.name}`}
            className="bg-muted shrink-0 rounded-lg border px-4 py-2 text-sm font-medium whitespace-nowrap"
          >
            {day.name}
          </span>
        ))}
      </div>

      {plan.days.map((day) => (
        <section
          key={`${day.position}-${day.name}`}
          aria-labelledby={`community-day-${day.position}`}
          className="space-y-3"
        >
          <h2
            id={`community-day-${day.position}`}
            className="text-lg font-semibold"
          >
            {day.name}
          </h2>
          {day.exercises.length === 0 ? (
            <p className="text-muted-foreground rounded-xl border border-dashed px-6 py-10 text-center text-sm">
              Este dia ainda não tem exercícios.
            </p>
          ) : (
            <ol className="space-y-3">
              {day.exercises.map((item, index) => (
                <li
                  key={`${item.exercise_id}-${item.position}`}
                  className="bg-card flex gap-3 rounded-xl border p-3 md:gap-4 md:p-4"
                >
                  <div className="bg-muted relative h-16 w-16 shrink-0 overflow-hidden rounded-lg sm:h-20 sm:w-28">
                    <ExerciseImageViewer
                      images={item.images}
                      alt={item.exercise_name}
                      sizes="112px"
                    />
                    <span className="bg-overlay/70 text-overlay-foreground pointer-events-none absolute top-1.5 left-1.5 flex size-6 items-center justify-center rounded-full text-xs font-semibold">
                      {index + 1}
                    </span>
                  </div>
                  <div className="min-w-0 flex-1 space-y-2">
                    <div>
                      <p className="font-semibold">{item.exercise_name}</p>
                      <p className="text-muted-foreground text-sm">
                        {muscleLabel(item.muscle_group)}
                        {item.equipment
                          ? ` · ${equipmentLabel(item.equipment)}`
                          : ''}
                      </p>
                    </div>
                    <div className="flex flex-wrap gap-2">
                      <Chip>
                        {item.sets} {item.sets === 1 ? 'série' : 'séries'}
                      </Chip>
                      <Chip>
                        {formatReps(item.reps_min, item.reps_max)} reps
                      </Chip>
                      {item.rest_seconds !== null && (
                        <Chip>Descanso {formatRest(item.rest_seconds)}</Chip>
                      )}
                      {item.tempo && <Chip>Ritmo {item.tempo}</Chip>}
                    </div>
                  </div>
                </li>
              ))}
            </ol>
          )}
        </section>
      ))}

      <div className="flex justify-center">
        <Button variant="outline" onClick={copyPlan} disabled={copying}>
          <Dumbbell aria-hidden />
          {copying ? 'Copiando…' : 'Copiar esta ficha'}
        </Button>
      </div>
    </div>
  );
}
