'use client';

import Link from 'next/link';
import { useEffect, useState } from 'react';
import { toast } from 'sonner';

import { Button } from '@/components/ui/button';
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '@/components/ui/card';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { ApiError, apiFetch } from '@/lib/api';
import type { SocialProfile } from '@/lib/social';

export function SocialProfileForm() {
  const [profile, setProfile] = useState<SocialProfile | null>(null);
  const [error, setError] = useState('');
  const [retry, setRetry] = useState(0);
  const [saving, setSaving] = useState(false);
  const [savedUsername, setSavedUsername] = useState('');

  useEffect(() => {
    const controller = new AbortController();
    apiFetch<SocialProfile>('/social/profile', {
      cache: 'no-store',
      signal: controller.signal,
    })
      .then((data) => {
        if (!controller.signal.aborted) {
          setProfile(data);
          setSavedUsername(data.username);
          setError('');
        }
      })
      .catch((error: unknown) => {
        if (controller.signal.aborted) return;
        setError(
          error instanceof ApiError
            ? error.message
            : 'Não foi possível carregar o perfil social.'
        );
      });
    return () => controller.abort();
  }, [retry]);

  async function save(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!profile) return;
    setSaving(true);
    try {
      const saved = await apiFetch<SocialProfile>('/social/profile', {
        method: 'PUT',
        body: {
          username: profile.username,
          display_name: profile.display_name,
          is_private: profile.is_private,
          bio: profile.bio,
        },
      });
      setProfile(saved);
      setSavedUsername(saved.username);
      toast.success('Perfil social atualizado.');
    } catch (error) {
      toast.error(
        error instanceof ApiError
          ? error.message
          : 'Não foi possível salvar o perfil social.'
      );
    } finally {
      setSaving(false);
    }
  }

  return (
    <Card id="social-profile">
      <CardHeader>
        <CardTitle>Perfil na comunidade</CardTitle>
        <CardDescription>
          Todos os membros têm um perfil. Seu nome de exibição e @usuário são
          separados dos dados do cadastro.
        </CardDescription>
      </CardHeader>
      <CardContent>
        {error ? (
          <div role="alert" className="space-y-3">
            <p className="text-destructive text-sm">{error}</p>
            <Button
              variant="outline"
              onClick={() => setRetry((value) => value + 1)}
            >
              Tentar novamente
            </Button>
          </div>
        ) : !profile ? (
          <p role="status" className="text-muted-foreground text-sm">
            Carregando perfil…
          </p>
        ) : (
          <form onSubmit={save} className="space-y-4">
            <fieldset disabled={saving} className="space-y-4">
              <div className="space-y-2">
                <Label htmlFor="social-display-name">Nome de exibição</Label>
                <Input
                  id="social-display-name"
                  required
                  maxLength={120}
                  value={profile.display_name}
                  onChange={(event) =>
                    setProfile({ ...profile, display_name: event.target.value })
                  }
                />
              </div>
              <div className="space-y-2">
                <Label htmlFor="social-bio">Bio</Label>
                <textarea
                  id="social-bio"
                  rows={3}
                  maxLength={300}
                  value={profile.bio ?? ''}
                  onChange={(event) =>
                    setProfile({ ...profile, bio: event.target.value })
                  }
                  aria-describedby="social-bio-help"
                  className="bg-elevated focus-visible:ring-ring w-full rounded-md border p-3 text-sm focus-visible:ring-2"
                />
                <p
                  id="social-bio-help"
                  className="text-muted-foreground text-xs"
                >
                  Conte um pouco sobre você. Até 300 caracteres.
                </p>
              </div>
              <div className="space-y-2">
                <Label htmlFor="social-username">@usuário</Label>
                <Input
                  id="social-username"
                  required
                  minLength={3}
                  maxLength={30}
                  pattern="[a-z0-9_]{3,30}"
                  autoCapitalize="none"
                  autoCorrect="off"
                  spellCheck={false}
                  aria-describedby="social-username-help"
                  value={profile.username}
                  onChange={(event) =>
                    setProfile({
                      ...profile,
                      username: event.target.value.toLowerCase(),
                    })
                  }
                />
                <p
                  id="social-username-help"
                  className="text-muted-foreground text-xs"
                >
                  De 3 a 30 letras minúsculas, números ou sublinhados.
                  Compartilhe este @ para receber convites.
                </p>
              </div>
              <div className="space-y-2">
                <Label htmlFor="social-privacy">Privacidade do perfil</Label>
                <select
                  id="social-privacy"
                  value={profile.is_private ? 'private' : 'public'}
                  onChange={(event) =>
                    setProfile({
                      ...profile,
                      is_private: event.target.value === 'private',
                    })
                  }
                  className="bg-elevated min-h-11 w-full rounded-md border p-2 text-sm"
                  aria-describedby="social-privacy-help"
                >
                  <option value="private">
                    Privado — conteúdo apenas para amigos
                  </option>
                  <option value="public">
                    Público — conteúdo visível para membros
                  </option>
                </select>
                <p
                  id="social-privacy-help"
                  className="text-muted-foreground text-xs"
                >
                  {profile.is_private
                    ? 'Seu nome, @ e avatar aparecem na busca. Apenas amigos veem sua bio e a grade de treinos no perfil.'
                    : 'Todos os membros podem ver sua bio e a grade de treinos publicados no perfil.'}{' '}
                  Toda amizade exige aceite. A visibilidade de cada treino é
                  independente: publicar um treino o disponibiliza na
                  Comunidade, mesmo com o perfil privado. Treinos não publicados
                  e dados pessoais nunca são liberados pela amizade.
                </p>
              </div>
            </fieldset>
            <div className="flex flex-wrap gap-2">
              <Button type="submit" disabled={saving}>
                {saving ? 'Salvando…' : 'Salvar perfil social'}
              </Button>
              <Button variant="outline" asChild>
                <Link
                  href={`/community/members/${encodeURIComponent(savedUsername)}`}
                >
                  Ver meu perfil
                </Link>
              </Button>
            </div>
          </form>
        )}
      </CardContent>
    </Card>
  );
}
