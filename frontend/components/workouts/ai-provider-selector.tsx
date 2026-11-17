'use client';

import { useId } from 'react';

import { useAuth } from '@/components/auth-provider';
import { Label } from '@/components/ui/label';
import { AI_PROVIDER_LABELS, type AiProvider } from '@/lib/ai-provider';

export function AiProviderSelector({
  value,
  onChange,
  disabled,
}: {
  value: AiProvider;
  onChange: (provider: AiProvider) => void;
  disabled?: boolean;
}) {
  const user = useAuth();
  const id = useId();
  if (!user.permissions.includes('ai:ollama')) return null;

  return (
    <div className="my-4 space-y-2">
      <Label htmlFor={id}>Provedor de IA (piloto administrativo)</Label>
      <select
        id={id}
        value={value}
        disabled={disabled}
        onChange={(event) => {
          const provider = event.target.value;
          if (provider === 'gemini' || provider === 'ollama')
            onChange(provider);
        }}
        className="bg-elevated w-full rounded-md border p-3 text-sm"
      >
        <option value="gemini">{AI_PROVIDER_LABELS.gemini}</option>
        <option value="ollama">{AI_PROVIDER_LABELS.ollama}</option>
      </select>
      <p className="text-muted-foreground text-xs">
        Ollama está disponível somente para administradores. Falhas não
        encaminham os dados automaticamente ao outro provedor.
      </p>
    </div>
  );
}
