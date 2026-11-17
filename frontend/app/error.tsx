'use client';

import { useRouter } from 'next/navigation';
import { startTransition, useEffect } from 'react';

import { Button } from '@/components/ui/button';

export default function ErrorPage({
  error,
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  const router = useRouter();

  useEffect(() => {
    console.error(error);
  }, [error]);

  return (
    <main className="flex min-h-dvh flex-col items-center justify-center gap-4 px-4 text-center">
      <h1 className="text-xl font-semibold">
        Não foi possível carregar esta página
      </h1>
      <p className="text-muted-foreground max-w-md">
        O serviço pode estar temporariamente indisponível. Tente novamente em
        instantes.
      </p>
      <Button
        onClick={() => {
          startTransition(() => {
            router.refresh();
            reset();
          });
        }}
      >
        Tentar novamente
      </Button>
    </main>
  );
}
