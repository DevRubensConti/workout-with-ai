'use client';

import {
  ArrowLeft,
  Check,
  Clock3,
  Grid3X3,
  LockKeyhole,
  Pencil,
} from 'lucide-react';
import Link from 'next/link';
import { useEffect, useState } from 'react';

import { FriendshipActions } from '@/components/social/friendship-actions';
import { MemberAvatar } from '@/components/social/member-avatar';
import { Button } from '@/components/ui/button';
import { CommunityPlanCard } from '@/components/workouts/community-plan-card';
import { ApiError, apiFetch } from '@/lib/api';
import type { MemberProfile } from '@/lib/social';
import type { CommunityPlanPage } from '@/lib/workouts';

const PAGE_SIZE = 12;

function PublishedPlans({
  username,
  isSelf,
}: {
  username: string;
  isSelf: boolean;
}) {
  const [page, setPage] = useState(0);
  const [retry, setRetry] = useState(0);
  const [state, setState] = useState<
    (CommunityPlanPage & { key: string; error?: string }) | null
  >(null);
  const key = `${username}:${page}:${retry}`;
  const visibleState = state?.key === key ? state : null;

  useEffect(() => {
    const controller = new AbortController();
    const params = new URLSearchParams({
      limit: String(PAGE_SIZE),
      offset: String(page * PAGE_SIZE),
    });
    apiFetch<CommunityPlanPage>(
      `/social/members/${encodeURIComponent(username)}/plans?${params}`,
      {
        cache: 'no-store',
        signal: controller.signal,
      }
    )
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
              : 'Não foi possível carregar os treinos.',
        });
      });
    return () => controller.abort();
  }, [username, page, retry, key]);

  if (!visibleState) {
    return (
      <p role="status" className="text-muted-foreground py-12 text-center">
        Carregando treinos…
      </p>
    );
  }
  if (visibleState.error) {
    return (
      <div role="alert" className="space-y-3 py-12 text-center">
        <p className="text-destructive text-sm">{visibleState.error}</p>
        <Button
          variant="outline"
          onClick={() => setRetry((value) => value + 1)}
        >
          Tentar novamente
        </Button>
      </div>
    );
  }
  return (
    <div className="space-y-6">
      {visibleState.items.length ? (
        <ul className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {visibleState.items.map((plan) => (
            <li key={plan.id}>
              <CommunityPlanCard plan={plan} />
            </li>
          ))}
        </ul>
      ) : (
        <div className="rounded-xl border border-dashed px-6 py-12 text-center">
          <Grid3X3
            aria-hidden
            className="text-muted-foreground mx-auto mb-4 size-10"
          />
          <p className="font-semibold">Nenhum treino publicado</p>
          <p className="text-muted-foreground mt-2 text-sm">
            {isSelf
              ? 'Você escolhe quais treinos compartilhar com a comunidade.'
              : 'Este membro ainda não publicou treinos.'}
          </p>
          {isSelf && (
            <Button asChild variant="outline" className="mt-4">
              <Link href="/workouts">Meus treinos</Link>
            </Button>
          )}
        </div>
      )}
      {(page > 0 || (page + 1) * PAGE_SIZE < visibleState.total) && (
        <div className="flex items-center justify-center gap-3">
          <Button
            variant="outline"
            disabled={page === 0}
            onClick={() => setPage((value) => value - 1)}
          >
            Anterior
          </Button>
          <span className="text-muted-foreground text-sm">
            Página {page + 1}
          </span>
          <Button
            variant="outline"
            disabled={(page + 1) * PAGE_SIZE >= visibleState.total}
            onClick={() => setPage((value) => value + 1)}
          >
            Próxima
          </Button>
        </div>
      )}
    </div>
  );
}

export function MemberProfileView({
  username,
  canWrite,
  canReadPlans,
}: {
  username: string;
  canWrite: boolean;
  canReadPlans: boolean;
}) {
  const [profile, setProfile] = useState<MemberProfile | null>(null);
  const [error, setError] = useState('');
  const [retry, setRetry] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    apiFetch<MemberProfile>(`/social/members/${encodeURIComponent(username)}`, {
      cache: 'no-store',
      signal: controller.signal,
    })
      .then((data) => {
        if (!controller.signal.aborted) setProfile(data);
      })
      .catch((error: unknown) => {
        if (controller.signal.aborted) return;
        setError(
          error instanceof ApiError
            ? error.message
            : 'Não foi possível carregar este perfil.'
        );
      });
    return () => controller.abort();
  }, [username, retry]);

  function reload() {
    setProfile(null);
    setError('');
    setRetry((value) => value + 1);
  }

  return (
    <div className="container mx-auto max-w-5xl space-y-8 px-4 py-8 md:px-6">
      <Link
        href="/community/members"
        className="text-muted-foreground hover:text-foreground inline-flex min-h-11 items-center gap-1 text-sm"
      >
        <ArrowLeft aria-hidden className="size-4" /> Membros e amizades
      </Link>
      {error ? (
        <div
          role="alert"
          className="space-y-3 rounded-xl border p-8 text-center"
        >
          <h1 className="text-lg font-semibold">Perfil indisponível</h1>
          <p className="text-destructive text-sm">{error}</p>
          <Button variant="outline" onClick={reload}>
            Tentar novamente
          </Button>
        </div>
      ) : !profile ? (
        <p role="status" className="text-muted-foreground py-12 text-center">
          Carregando perfil…
        </p>
      ) : (
        <>
          <header className="space-y-6">
            <div className="flex items-start gap-5 md:gap-10">
              <MemberAvatar
                name={profile.display_name}
                className="size-20 text-2xl md:size-32 md:text-4xl"
              />
              <div className="min-w-0 flex-1 space-y-4">
                <div className="flex flex-wrap items-center gap-3">
                  <h1 className="min-w-0 text-xl font-semibold break-all md:text-2xl">
                    @{profile.username}
                  </h1>
                  <span className="bg-muted text-muted-foreground inline-flex items-center gap-1 rounded-full px-2.5 py-1 text-xs">
                    {profile.is_private && (
                      <LockKeyhole aria-hidden className="size-3" />
                    )}
                    {profile.is_private ? 'Privado' : 'Público'}
                  </span>
                </div>
                <dl className="flex flex-wrap gap-x-6 gap-y-3 text-sm">
                  <div className="flex gap-1.5">
                    <dt className="order-last">
                      {profile.friend_count === 1 ? 'amigo' : 'amigos'}
                    </dt>
                    <dd className="font-semibold">{profile.friend_count}</dd>
                  </div>
                  {profile.published_plan_count !== null && (
                    <div className="flex gap-1.5">
                      <dt className="order-last">
                        {profile.published_plan_count === 1
                          ? 'treino publicado'
                          : 'treinos publicados'}
                      </dt>
                      <dd className="font-semibold">
                        {profile.published_plan_count}
                      </dd>
                    </div>
                  )}
                </dl>
                <div className="hidden md:block">
                  <p className="font-semibold break-words">
                    {profile.display_name}
                  </p>
                </div>
              </div>
            </div>
            <div className="space-y-2">
              <p className="font-semibold break-words md:hidden">
                {profile.display_name}
              </p>
              {profile.can_view_content && profile.bio && (
                <p className="max-w-2xl text-sm break-words whitespace-pre-wrap">
                  {profile.bio}
                </p>
              )}
            </div>
            {profile.is_self ? (
              <div className="flex flex-wrap gap-2">
                {canWrite && (
                  <Button variant="outline" asChild>
                    <Link href="/account#social-profile">
                      <Pencil aria-hidden /> Editar perfil
                    </Link>
                  </Button>
                )}
                <Button variant="outline" asChild>
                  <Link href="/community/members">Gerenciar amizades</Link>
                </Button>
              </div>
            ) : (
              <div className="space-y-3">
                {profile.friendship_status === 'friends' && (
                  <p className="text-primary inline-flex items-center gap-1.5 text-sm font-medium">
                    <Check aria-hidden className="size-4" /> Vocês são amigos
                  </p>
                )}
                {profile.friendship_status === 'outgoing' && (
                  <p
                    role="status"
                    className="text-muted-foreground flex items-center gap-1.5 text-sm"
                  >
                    <Clock3 aria-hidden className="size-4" /> Solicitação
                    enviada · aguardando aprovação
                  </p>
                )}
                {profile.friendship_status === 'incoming' && (
                  <p className="text-muted-foreground text-sm">
                    Este membro quer ser seu amigo.
                  </p>
                )}
                {canWrite && (
                  <FriendshipActions member={profile} onChange={reload} />
                )}
              </div>
            )}
          </header>
          <section
            aria-labelledby="profile-workouts"
            className="space-y-6 border-t pt-6"
          >
            <h2
              id="profile-workouts"
              className="flex items-center justify-center gap-2 text-sm font-semibold tracking-wide uppercase"
            >
              <Grid3X3 aria-hidden className="size-4" /> Treinos publicados
            </h2>
            {!profile.can_view_content ? (
              <div className="space-y-3 rounded-xl border px-6 py-12 text-center">
                <LockKeyhole
                  aria-hidden
                  className="mx-auto size-12 rounded-full border p-3"
                />
                <h3 className="text-lg font-semibold">Este perfil é privado</h3>
                <p className="text-muted-foreground mx-auto max-w-md text-sm">
                  Apenas amigos podem ver a bio e a grade de treinos deste
                  perfil.
                </p>
                <p className="text-muted-foreground mx-auto max-w-md text-xs">
                  A publicação de cada treino é independente: treinos
                  compartilhados por este membro continuam disponíveis na
                  Comunidade.
                </p>
              </div>
            ) : canReadPlans ? (
              <PublishedPlans
                username={profile.username}
                isSelf={profile.is_self}
              />
            ) : (
              <p
                role="alert"
                className="text-muted-foreground text-center text-sm"
              >
                Sua conta não tem permissão para consultar treinos.
              </p>
            )}
          </section>
        </>
      )}
    </div>
  );
}
