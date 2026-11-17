export type AiProvider = 'gemini' | 'ollama';

export const AI_PROVIDER_LABELS: Record<AiProvider, string> = {
  gemini: 'Google Gemini',
  ollama: 'Ollama (infraestrutura configurada pelo administrador)',
};
