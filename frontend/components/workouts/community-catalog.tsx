'use client';

import { Search, Users } from 'lucide-react';
import Link from 'next/link';
import { useEffect, useState } from 'react';
import { toast } from 'sonner';

import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { CommunityPlanCard } from '@/components/workouts/community-plan-card';
import { ApiError, apiFetch } from '@/lib/api';
import type { CommunityPlanPage, CommunityPlanSummary } from '@/lib/workouts';

const PAGE_SIZE = 24;

interface CatalogState {
  query: string;
  items: CommunityPlanSummary[];
  total: number;
  error?: string;
}

export function CommunityCatalog() {
  const [query, setQuery] = useState('');
  const [retry, setRetry] = useState(0);
  const [state, setState] = useState<CatalogState | null>(null);
  const [loadingMore, setLoadingMore] = useState(false);
  const term = query.trim();
  const visibleState = state?.query === term ? state : null;

  useEffect(() => {
    const controller = new AbortController();
    const timer = setTimeout(() => {
      const params = new URLSearchParams({ limit: String(PAGE_SIZE) });
      if (term) params.set('q', term);
      apiFetch<CommunityPlanPage>(`/workouts/community?${params}`, {
        cache: 'no-store',
        signal: controller.signal,
      })
        .then((page) => {
          if (!controller.signal.aborted) {
            setState({ query: term, items: page.items, total: page.total });
          }
        })
        .catch((error: unknown) => {
          if (controller.signal.aborted) return;
          setState({
            query: term,
            items: [],
            total: 0,
            error:
              error instanceof ApiError
                ? error.message
                : 'Não foi possível carregar o catálogo.',
          });
        });
    }, 250);
    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [term, retry]);

  async function loadMore() {
    if (!visibleState || loadingMore) return;
    setLoadingMore(true);
    try {
      const params = new URLSearchParams({
        limit: String(PAGE_SIZE),
        offset: String(visibleState.items.length),
      });
      if (term) params.set('q', term);
      const page = await apiFetch<CommunityPlanPage>(
        `/workouts/community?${params}`,
        { cache: 'no-store' }
      );
      setState((current) =>
        current?.query === term
          ? {
              ...current,
              items: [...current.items, ...page.items],
              total: page.total,
            }
          : current
      );
    } catch (error) {
      toast.error(
        error instanceof ApiError
          ? error.message
          : 'Não foi possível carregar mais fichas.'
      );
    } finally {
      setLoadingMore(false);
    }
  }

  return (
    <div className="container mx-auto max-w-5xl space-y-6 px-4 py-8 md:px-6">
      <header className="space-y-2">
        <h1 className="text-2xl font-bold tracking-tight md:text-3xl">
          Comunidade
        </h1>
        <p className="text-muted-foreground max-w-2xl text-sm">
          Encontre fichas compartilhadas por outros membros e copie uma para
          adaptar aos seus treinos.
        </p>
        <Button variant="outline" asChild>
          <Link href="/community/members">
            <Users aria-hidden /> Membros e amizades
          </Link>
        </Button>
      </header>

      <label className="relative block max-w-xl">
        <span className="sr-only">Buscar fichas</span>
        <Search
          aria-hidden
          className="text-muted-foreground absolute top-1/2 left-3 size-4 -translate-y-1/2"
        />
        <Input
          value={query}
          onChange={(event) => setQuery(event.target.value)}
          placeholder="Buscar por nome ou objetivo"
          className="pl-9"
        />
      </label>

      {visibleState?.error ? (
        <div
          role="alert"
          className="bg-card flex flex-col items-center gap-3 rounded-xl border px-6 py-12 text-center"
        >
          <p className="text-destructive text-sm">{visibleState.error}</p>
          <Button
            variant="outline"
            onClick={() => {
              setState(null);
              setRetry((value) => value + 1);
            }}
          >
            Tentar novamente
          </Button>
        </div>
      ) : !visibleState ? (
        <div aria-hidden className="grid gap-4 sm:grid-cols-2">
          {[1, 2, 3, 4].map((item) => (
            <div
              key={item}
              className="bg-muted h-44 animate-pulse rounded-xl"
            />
          ))}
        </div>
      ) : visibleState.items.length === 0 ? (
        <div className="bg-card rounded-xl border px-6 py-12 text-center">
          <p className="font-semibold">Nenhuma ficha encontrada</p>
          <p className="text-muted-foreground mt-1 text-sm">
            {term
              ? 'Tente outra busca ou confira a grafia.'
              : 'Ainda não há fichas publicadas. Você pode publicar uma dos seus treinos.'}
          </p>
        </div>
      ) : (
        <>
          <p className="text-muted-foreground text-sm">
            {visibleState.total}{' '}
            {visibleState.total === 1 ? 'ficha publicada' : 'fichas publicadas'}
          </p>
          <ul className="grid gap-4 sm:grid-cols-2">
            {visibleState.items.map((plan) => (
              <li key={plan.id}>
                <CommunityPlanCard plan={plan} />
              </li>
            ))}
          </ul>
          {visibleState.items.length < visibleState.total && (
            <div className="flex justify-center">
              <Button
                variant="outline"
                onClick={loadMore}
                disabled={loadingMore}
              >
                {loadingMore ? 'Carregando…' : 'Mostrar mais'}
              </Button>
            </div>
          )}
        </>
      )}
    </div>
  );
}
