import { useState } from 'react'
import type { FormEvent } from 'react'
import { useNavigate } from 'react-router-dom'
import Clipboard from 'lucide-react/dist/esm/icons/clipboard'
import Link2 from 'lucide-react/dist/esm/icons/link-2'

import { cn } from '@/shared/lib/cn'
import { looksLikeUrl, normalizeUrl } from '@/shared/lib/url'
import { Button } from '@/ui/Button'

interface QuickImportCardProps {
  variant?: 'accent' | 'plain'
  title?: string
  subtitle?: string
  className?: string
}

/** Быстрый импорт по ссылке: поле ведёт на /import с уже подставленным адресом. */
export function QuickImportCard({
  variant = 'accent',
  title = 'Добавить аниме по ссылке',
  subtitle,
  className,
}: QuickImportCardProps) {
  const navigate = useNavigate()
  const [value, setValue] = useState('')
  const [error, setError] = useState<string | null>(null)

  function submit(event: FormEvent) {
    event.preventDefault()
    const raw = value.trim()
    if (!raw) {
      setError('Вставьте ссылку на страницу тайтла')
      return
    }
    if (!looksLikeUrl(raw)) {
      setError('Похоже, это не ссылка — нужен адрес страницы тайтла')
      return
    }
    navigate(`/import?url=${encodeURIComponent(normalizeUrl(raw))}`)
  }

  async function pasteFromClipboard() {
    try {
      const text = await navigator.clipboard.readText()
      if (text) {
        setValue(text.trim())
        setError(null)
      }
    } catch {
      // браузер может не дать доступ к буферу — тогда пользователь вставит руками
      setError('Браузер не дал доступ к буферу — вставьте ссылку вручную')
    }
  }

  return (
    <form
      onSubmit={submit}
      className={cn(
        'flex w-full flex-col gap-3.5 rounded-lg border p-5',
        variant === 'accent' ? 'border-accent bg-grad-panel' : 'border-border bg-surface',
        className,
      )}
    >
      <div className="flex items-center gap-2.5">
        <Link2 size={15} className="shrink-0 text-accent-2" aria-hidden />
        <h3 className="text-body font-semibold text-fg">{title}</h3>
      </div>

      {subtitle && <p className="text-mono leading-[18px] text-fg-muted">{subtitle}</p>}

      <div className="flex items-center gap-2 rounded border border-border bg-scrim/80 px-3 py-2.5 focus-within:border-accent">
        <input
          value={value}
          onChange={(event) => {
            setValue(event.target.value)
            if (error) setError(null)
          }}
          placeholder="https://animego.org/anime/..."
          aria-label="Ссылка на страницу тайтла"
          aria-invalid={error ? true : undefined}
          inputMode="url"
          className="w-full bg-transparent font-mono text-mono text-fg outline-none placeholder:text-fg-dim"
        />
        {typeof navigator !== 'undefined' && navigator.clipboard && (
          <button
            type="button"
            onClick={pasteFromClipboard}
            aria-label="Вставить из буфера обмена"
            className="shrink-0 rounded p-1 text-fg-dim transition-colors hover:text-fg"
          >
            <Clipboard size={14} aria-hidden />
          </button>
        )}
      </div>

      {error && (
        <p className="text-ui-sm text-danger" role="alert">
          {error}
        </p>
      )}

      <Button type="submit" fullWidth>
        Распарсить серии
      </Button>
    </form>
  )
}
