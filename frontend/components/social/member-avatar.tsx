import { cn } from '@/lib/utils';

export function MemberAvatar({
  name,
  className,
}: {
  name: string;
  className?: string;
}) {
  const initials = name
    .trim()
    .split(/\s+/)
    .slice(0, 2)
    .map((part) => Array.from(part)[0])
    .join('')
    .toLocaleUpperCase('pt-BR');

  return (
    <span
      aria-hidden
      className={cn(
        'bg-primary/10 text-primary ring-primary/20 inline-flex size-12 shrink-0 items-center justify-center rounded-full font-semibold ring-1',
        className
      )}
    >
      {initials}
    </span>
  );
}
