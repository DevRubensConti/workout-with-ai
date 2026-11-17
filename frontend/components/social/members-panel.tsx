'use client';

import { ArrowLeft, Search } from 'lucide-react';
import Link from 'next/link';
import { useEffect, useState } from 'react';

import { FriendshipActions } from '@/components/social/friendship-actions';
import { MemberAvatar } from '@/components/social/member-avatar';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { ApiError, apiFetch } from '@/lib/api';
import type {
  Friendship,
  FriendshipKind,
  FriendshipPage,
  Member,
  MemberPage,
} from '@/lib/social';
import { cn } from '@/lib/utils';

const PAGE_SIZE = 20;
const TABS = [
  { id: 'members', label: 'Encontrar membros' },
  { id: 'incoming', label: 'Recebidos' },
  { id: 'outgoing', label: 'Enviados' },
  { id: 'friends', label: 'Meus amigos' },
] as const;
type Tab = 'members' | FriendshipKind;

interface State extends MemberPage {
  key: string;
  error?: string;
}

function fromFriendship(row: Friendship): Member {
  return {
    ...row.member,
    friendship_id: row.id,
    friendship_status: row.status === 'accepted' ? 'friends' : row.direction,
  };
}

export function MembersPanel({ canWrite }: { canWrite: boolean }) {
  const [tab, setTab] = useState<Tab>('members');
  const [query, setQuery] = useState('');
  const [page, setPage] = useState(0);
  const [retry, setRetry] = useState(0);
  const [state, setState] = useState<State | null>(null);
  const [pending, setPending] = useState<string | null>(null);
  const term = tab === 'members' ? query.trim() : '';
  const key = `${tab}:${term}:${page}:${retry}`;
  const visibleState = state?.key === key ? state : null;

  useEffect(() => {
    const controller = new AbortController();
    const timer = setTimeout(
      () => {
        const params = new URLSearchParams({
          limit: String(PAGE_SIZE),
          offset: String(page * PAGE_SIZE),
        });
        if (tab === 'members') params.set('q', term);
        else params.set('kind', tab);

        const request =
          tab === 'members'
            ? apiFetch<MemberPage>(`/social/members?${params}`, {
                cache: 'no-store',
                signal: controller.signal,
              })
            : apiFetch<FriendshipPage>(`/social/friendships?${params}`, {
                cache: 'no-store',
                signal: controller.signal,
              }).then((data): MemberPage => ({
                items: data.items.map(fromFriendship),
                total: data.total,
              }));

        request
          .then((data) => {
            if (!controller.signal.aborted) setState({ ...data, key });
          })
          .catch((error: unknown) => {
            if (controller.signal.aborted) return;
            setState({
              key,
              items: [],
              total: 0,
              error:
                error instanceof ApiError
                  ? error.message
                  : 'Não foi possível carregar os membros.',
            });
          });
      },
      tab === 'members' ? 250 : 0
    );
    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [tab, term, page, retry, key]);

  return (
    <div className="container mx-auto max-w-4xl space-y-6 px-4 py-8 md:px-6">
      <Link
        href="/community"
        className="text-muted-foreground hover:text-foreground inline-flex min-h-11 items-center gap-1 text-sm"
      >
        <ArrowLeft aria-hidden className="size-4" /> Comunidade
      </Link>
      <header className="flex flex-wrap items-start justify-between gap-4">
        <div className="space-y-2">
          <h1 className="text-2xl font-bold tracking-tight">
            Membros e amizades
          </h1>
          <p className="text-muted-foreground max-w-xl text-sm">
            Encontre outros membros e conheça seus perfis. Toda amizade começa
            com uma solicitação e precisa de aprovação.
          </p>
        </div>
        <Button variant="outline" asChild>
          <Link href="/account#social-profile">Meu perfil e @usuário</Link>
        </Button>
      </header>

      <div
        role="group"
        aria-label="Filtrar membros e solicitações"
        className="flex gap-2 overflow-x-auto pb-2"
      >
        {TABS.map((item) => (
          <Button
            key={item.id}
            variant={tab === item.id ? 'default' : 'outline'}
            aria-pressed={tab === item.id}
            disabled={pending !== null}
            className="min-h-11"
            onClick={() => {
              setTab(item.id);
              setPage(0);
            }}
          >
            {item.label}
          </Button>
        ))}
      </div>

      {tab === 'members' && (
        <div className="space-y-2">
          <label className="relative block">
            <span className="sr-only">Buscar membros</span>
            <Search
              aria-hidden
              className="text-muted-foreground absolute top-1/2 left-3 size-4 -translate-y-1/2"
            />
            <Input
              placeholder="Buscar por nome ou @usuário"
              value={query}
              maxLength={100}
              disabled={pending !== null}
              onChange={(event) => {
                setQuery(event.target.value);
                setPage(0);
              }}
              className="min-h-11 pl-9"
              aria-describedby="member-search-help"
            />
          </label>
          <p id="member-search-help" className="text-muted-foreground text-xs">
            Busque pelo nome ou @usuário. Perfis privados exibem apenas o
            cabeçalho até vocês se tornarem amigos.
          </p>
        </div>
      )}

      {visibleState?.error ? (
        <div
          role="alert"
          className="space-y-3 rounded-xl border p-6 text-center"
        >
          <p className="text-destructive text-sm">{visibleState.error}</p>
          <Button
            variant="outline"
            onClick={() => setRetry((value) => value + 1)}
          >
            Tentar novamente
          </Button>
        </div>
      ) : !visibleState ? (
        <p role="status" className="text-muted-foreground py-8 text-center">
          Carregando…
        </p>
      ) : (
        <>
          <p role="status" className="text-muted-foreground text-sm">
            {visibleState.total}{' '}
            {visibleState.total === 1 ? 'membro' : 'membros'}
          </p>
          {visibleState.items.length === 0 ? (
            <p className="text-muted-foreground rounded-xl border border-dashed p-8 text-center text-sm">
              {tab === 'incoming'
                ? 'Nenhuma solicitação recebida.'
                : tab === 'outgoing'
                  ? 'Nenhuma solicitação aguardando resposta.'
                  : tab === 'friends'
                    ? 'Você ainda não adicionou amigos. Encontre um membro para começar.'
                    : 'Nenhum membro encontrado. Tente outro nome ou @usuário.'}
            </p>
          ) : (
            <ul className="space-y-3">
              {visibleState.items.map((member) => (
                <li
                  key={member.user_id}
                  className="bg-card flex flex-wrap items-center justify-between gap-4 rounded-xl border p-4"
                >
                  <Link
                    href={`/community/members/${encodeURIComponent(member.username)}`}
                    className="focus-visible:ring-ring flex min-w-0 items-center gap-3 rounded-md hover:underline focus-visible:ring-2"
                  >
                    <MemberAvatar name={member.display_name} />
                    <div className="min-w-0 space-y-1">
                      <p className="font-semibold break-words">
                        {member.display_name}
                      </p>
                      <p className="text-muted-foreground text-sm break-all">
                        @{member.username}
                      </p>
                      <p
                        className={cn(
                          'text-xs',
                          member.friendship_status === 'friends'
                            ? 'text-primary font-medium'
                            : 'text-muted-foreground'
                        )}
                      >
                        {member.friendship_status === 'friends'
                          ? 'Vocês são amigos'
                          : member.is_private
                            ? 'Perfil privado'
                            : 'Perfil público'}
                      </p>
                    </div>
                  </Link>
                  {canWrite && (
                    <FriendshipActions
                      member={member}
                      disabled={pending !== null}
                      onPendingChange={(busy) =>
                        setPending(busy ? member.user_id : null)
                      }
                      onChange={() => {
                        setPage(0);
                        setRetry((value) => value + 1);
                      }}
                    />
                  )}
                </li>
              ))}
            </ul>
          )}
          {(page > 0 || (page + 1) * PAGE_SIZE < visibleState.total) && (
            <div className="flex items-center justify-center gap-3">
              <Button
                variant="outline"
                disabled={page === 0 || pending !== null}
                onClick={() => setPage((value) => value - 1)}
              >
                Anterior
              </Button>
              <span className="text-muted-foreground text-sm">
                Página {page + 1}
              </span>
              <Button
                variant="outline"
                disabled={
                  (page + 1) * PAGE_SIZE >= visibleState.total ||
                  pending !== null
                }
                onClick={() => setPage((value) => value + 1)}
              >
                Próxima
              </Button>
            </div>
          )}
        </>
      )}
    </div>
  );
}
