'use client';

import { EyeOff, Share2 } from 'lucide-react';
import { useState } from 'react';
import { toast } from 'sonner';

import { Button } from '@/components/ui/button';
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogTitle,
} from '@/components/ui/dialog';
import { ApiError, apiFetch } from '@/lib/api';
import { levelLabel } from '@/lib/exercises';
import type { PlanDetail } from '@/lib/workouts';

export function WorkoutPublicationControl({
  plan,
  onChanged,
}: {
  plan: PlanDetail;
  onChanged: (plan: PlanDetail) => void;
}) {
  const [open, setOpen] = useState(false);
  const [pending, setPending] = useState(false);

  async function updatePublication() {
    setPending(true);
    try {
      const updated = await apiFetch<PlanDetail>(
        `/workouts/${encodeURIComponent(plan.id)}/publication`,
        {
          method: 'PATCH',
          body: { is_public: !plan.is_public },
        }
      );
      onChanged(updated);
      setOpen(false);
      toast.success(
        updated.is_public
          ? 'Treino publicado no catálogo.'
          : 'Treino retirado do catálogo.'
      );
    } catch (error) {
      toast.error(
        error instanceof ApiError
          ? error.message
          : 'Não foi possível atualizar a publicação.'
      );
    } finally {
      setPending(false);
    }
  }

  return (
    <>
      <Button variant="outline" onClick={() => setOpen(true)}>
        {plan.is_public ? <EyeOff /> : <Share2 />}
        {plan.is_public ? 'Retirar do catálogo' : 'Publicar ficha'}
      </Button>

      <Dialog
        open={open}
        onOpenChange={(next) => !next && !pending && setOpen(false)}
      >
        <DialogContent className="max-w-lg">
          <div className="space-y-5 p-6">
            <div className="space-y-2 pr-8">
              <DialogTitle>
                {plan.is_public ? 'Retirar do catálogo?' : 'Prévia da publicação'}
              </DialogTitle>
              <DialogDescription>
                {plan.is_public
                  ? 'A ficha deixará de aparecer na Comunidade. Cópias que outras pessoas já fizeram continuarão nos treinos delas.'
                  : 'Esta ficha ficará disponível para membros autenticados encontrarem e copiarem. Você pode retirar a publicação quando quiser.'}
              </DialogDescription>
            </div>

            <section
              aria-label="Prévia da ficha no catálogo"
              className="bg-card space-y-3 rounded-xl border p-4"
            >
              <div>
                <h3 className="font-semibold">{plan.name}</h3>
                <p className="text-muted-foreground text-sm">
                  {plan.goal ?? 'Objetivo não informado'}
                  {plan.level ? ` · ${levelLabel(plan.level)}` : ''}
                </p>
              </div>
              <p className="text-muted-foreground text-sm">
                {plan.day_count} {plan.day_count === 1 ? 'dia' : 'dias'} ·{' '}
                {plan.exercise_count}{' '}
                {plan.exercise_count === 1 ? 'exercício' : 'exercícios'}
              </p>
              <ol className="space-y-2">
                {plan.days.map((day) => (
                  <li key={day.id} className="bg-muted/60 rounded-lg px-3 py-2">
                    <p className="text-sm font-medium">{day.name}</p>
                    <p className="text-muted-foreground text-xs">
                      {day.exercises.length}{' '}
                      {day.exercises.length === 1 ? 'exercício' : 'exercícios'}
                    </p>
                  </li>
                ))}
              </ol>
            </section>

            {!plan.is_public && (
              <div className="bg-muted/60 space-y-2 rounded-lg border p-3 text-sm">
                <p>
                  <strong>Será exibido:</strong> nome, objetivo, nível, dias,
                  exercícios e prescrições de séries, repetições, descanso e
                  ritmo.
                </p>
                <p className="text-muted-foreground">
                  Cargas-alvo, notas, alertas, dados de sessão e informações da
                  geração por IA não serão compartilhados. Alterações futuras
                  na ficha publicada aparecem no catálogo.
                </p>
              </div>
            )}

            <div className="flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">
              <Button
                variant="outline"
                onClick={() => setOpen(false)}
                disabled={pending}
              >
                Cancelar
              </Button>
              <Button onClick={updatePublication} disabled={pending}>
                {pending
                  ? 'Aguarde…'
                  : plan.is_public
                    ? 'Retirar publicação'
                    : 'Confirmar publicação'}
              </Button>
            </div>
          </div>
        </DialogContent>
      </Dialog>
    </>
  );
}
