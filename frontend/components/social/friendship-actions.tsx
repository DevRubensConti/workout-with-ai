'use client';

import { UserPlus } from 'lucide-react';
import { useState } from 'react';
import { toast } from 'sonner';

import { ConfirmDialog } from '@/components/confirm-dialog';
import { Button } from '@/components/ui/button';
import { apiFetch } from '@/lib/api';
import type { Friendship, Member } from '@/lib/social';

export function FriendshipActions({
  member,
  disabled = false,
  onChange,
  onPendingChange,
}: {
  member: Member;
  disabled?: boolean;
  onChange: () => void;
  onPendingChange?: (pending: boolean) => void;
}) {
  const [pending, setPending] = useState(false);
  const [removing, setRemoving] = useState(false);

  async function act(action: 'send' | 'accept' | 'remove') {
    setPending(true);
    onPendingChange?.(true);
    try {
      if (action === 'send') {
        await apiFetch<Friendship>('/social/friendships', {
          method: 'POST',
          body: { user_id: member.user_id },
        });
        toast.success('Solicitação enviada. Aguarde a aprovação.');
      } else {
        if (!member.friendship_id) {
          throw new Error('Relacionamento indisponível. Atualize a página.');
        }
        await apiFetch(
          `/social/friendships/${encodeURIComponent(member.friendship_id)}${action === 'accept' ? '/accept' : ''}`,
          { method: action === 'accept' ? 'POST' : 'DELETE' }
        );
        toast.success(
          action === 'accept'
            ? 'Solicitação aceita. Vocês agora são amigos!'
            : member.friendship_status === 'friends'
              ? 'Amizade removida.'
              : member.friendship_status === 'outgoing'
                ? 'Solicitação cancelada.'
                : 'Solicitação recusada.'
        );
      }
      setRemoving(false);
      onChange();
    } catch (error) {
      toast.error(
        error instanceof Error
          ? error.message
          : 'Não foi possível concluir a ação.'
      );
    } finally {
      setPending(false);
      onPendingChange?.(false);
    }
  }

  return (
    <div className="flex flex-wrap gap-2">
      {member.friendship_status === 'none' && (
        <Button
          className="min-h-11"
          disabled={disabled || pending}
          onClick={() => act('send')}
        >
          <UserPlus aria-hidden />
          {pending ? 'Enviando…' : 'Adicionar amigo'}
        </Button>
      )}
      {member.friendship_status === 'incoming' && (
        <>
          <Button
            className="min-h-11"
            disabled={disabled || pending}
            onClick={() => act('accept')}
          >
            Aceitar solicitação
          </Button>
          <Button
            className="min-h-11"
            variant="outline"
            disabled={disabled || pending}
            onClick={() => act('remove')}
          >
            Recusar
          </Button>
        </>
      )}
      {member.friendship_status === 'outgoing' && (
        <Button
          className="min-h-11"
          variant="outline"
          disabled={disabled || pending}
          onClick={() => act('remove')}
        >
          Cancelar convite
        </Button>
      )}
      {member.friendship_status === 'friends' && (
        <Button
          className="min-h-11"
          variant="outline"
          disabled={disabled || pending}
          onClick={() => setRemoving(true)}
        >
          Remover amizade
        </Button>
      )}
      <ConfirmDialog
        open={removing}
        title="Remover amizade?"
        description={`Você e ${member.display_name} deixarão de ser amigos. Uma nova amizade exigirá outro convite e aceite.`}
        confirmLabel="Remover"
        destructive
        pending={pending}
        onCancel={() => setRemoving(false)}
        onConfirm={() => void act('remove')}
      />
    </div>
  );
}
