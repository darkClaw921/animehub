import { useState } from 'react'
import type { FormEvent } from 'react'
import { CirclePlay, Layers, ShieldCheck, Zap } from 'lucide-react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'

import { useAuthPolicy, useLogin, useRegister } from '@/features/auth/useAuth'
import { ApiError } from '@/shared/api/client'
import { NeonStreaks } from '@/components/layout/NeonStreaks'
import { Button } from '@/ui/Button'
import { PasswordField, TextField } from '@/ui/TextField'

/* Экранов входа и регистрации в макете нет — они собраны из его же
   компонентов и токенов: та же сетка, те же кегли, тот же акцент. */

const BENEFITS = [
  {
    icon: Layers,
    title: 'Одна отметка на все источники',
    text: 'Отметили серию просмотренной в одном плеере — она отмечена везде.',
  },
  {
    icon: Zap,
    title: 'Мгновенное переключение',
    text: 'Не устраивает озвучка — меняете источник и продолжаете с той же секунды.',
  },
  {
    icon: ShieldCheck,
    title: 'Только логин и пароль',
    text: 'Ни почты, ни привязки к соцсетям — аккаунт живёт на вашем сервере.',
  },
]

interface AuthPageProps {
  mode: 'login' | 'register'
}

export function AuthPage({ mode }: AuthPageProps) {
  const isLogin = mode === 'login'
  const navigate = useNavigate()
  const [searchParams] = useSearchParams()
  const redirectTo = searchParams.get('next') || '/'

  const { data: policy } = useAuthPolicy()
  const login = useLogin()
  const register = useRegister()
  const mutation = isLogin ? login : register

  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [inviteCode, setInviteCode] = useState('')

  const error = mutation.error instanceof ApiError ? mutation.error : null
  const fieldErrors = error?.fields ?? {}
  const generalError = error && Object.keys(fieldErrors).length === 0 ? error.message : null

  function handleSubmit(event: FormEvent) {
    event.preventDefault()
    const payload = isLogin
      ? { username, password, remember_me: true }
      : { username, password, invite_code: inviteCode || undefined }

    mutation.mutate(payload, {
      onSuccess: () => navigate(redirectTo, { replace: true }),
    })
  }

  return (
    <div className="relative flex min-h-screen flex-col bg-bg">
      <NeonStreaks className="h-[720px]" />

      {/* Поля держим синхронно с Header: они выравниваются друг с другом только пока
          заданы одинаково (см. комментарий там же). */}
      <div className="relative mx-auto grid w-full max-w-canvas flex-1 items-center gap-16 px-6 py-16 tv:px-safe-x lg:grid-cols-[1fr_minmax(420px,460px)] xl:px-[100px]">
        <section className="hidden flex-col gap-10 lg:flex">
          <Link to="/" className="flex items-center gap-2 self-start">
            <CirclePlay size={22} className="text-accent" aria-hidden />
            <span className="text-[18px] font-bold tracking-[-0.4px]">animehub</span>
          </Link>

          <div className="flex flex-col gap-5">
            <span className="kicker">Одна ссылка — все эпизоды</span>
            <h1 className="max-w-[520px] text-title-lg font-semibold text-fg">
              {isLogin ? 'С возвращением' : 'Соберите свою библиотеку аниме'}
            </h1>
            <p className="max-w-[460px] text-body text-fg-muted">
              {isLogin
                ? 'Продолжите с той секунды, на которой остановились — независимо от того, на каком сайте смотрели серию.'
                : 'Вставляйте ссылки с любых сайтов: мы разберём страницы, найдём серии и сведём их в одну карточку с общим прогрессом.'}
            </p>
          </div>

          <ul className="flex max-w-[520px] flex-col gap-5">
            {BENEFITS.map((benefit) => (
              <li key={benefit.title} className="flex gap-4">
                <span className="mt-0.5 flex h-9 w-9 shrink-0 items-center justify-center rounded border border-border bg-surface text-accent">
                  <benefit.icon size={17} aria-hidden />
                </span>
                <span className="flex flex-col gap-1">
                  <span className="text-ui font-medium text-fg">{benefit.title}</span>
                  <span className="text-ui-sm leading-[21px] text-fg-muted">{benefit.text}</span>
                </span>
              </li>
            ))}
          </ul>
        </section>

        <section className="panel w-full self-center p-8 shadow-panel">
          <div className="mb-7 flex flex-col gap-2">
            <span className="kicker">{isLogin ? 'Вход' : 'Регистрация'}</span>
            <h2 className="text-h4 font-semibold text-fg">
              {isLogin ? 'Войдите в аккаунт' : 'Создайте аккаунт'}
            </h2>
            <p className="text-ui-sm text-fg-muted">
              {isLogin
                ? 'Только логин и пароль — восстановление по почте не предусмотрено.'
                : `Логин от ${policy?.username.min ?? 3} символов, пароль от ${policy?.password.min ?? 10}.`}
            </p>
          </div>

          <form onSubmit={handleSubmit} className="flex flex-col gap-5" noValidate>
            <TextField
              label="Логин"
              name="username"
              autoComplete="username"
              autoFocus
              required
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              error={fieldErrors.username}
              placeholder="igor"
            />

            <PasswordField
              label="Пароль"
              name="password"
              autoComplete={isLogin ? 'current-password' : 'new-password'}
              required
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              error={fieldErrors.password}
              hint={
                isLogin
                  ? undefined
                  : 'Длинная фраза надёжнее коротких наборов символов со спецзнаками'
              }
              placeholder="••••••••••"
            />

            {!isLogin && policy?.invite_required && (
              <TextField
                label="Код приглашения"
                name="invite_code"
                required
                value={inviteCode}
                onChange={(e) => setInviteCode(e.target.value)}
                error={fieldErrors.invite_code}
              />
            )}

            {generalError && (
              <p
                role="alert"
                className="rounded border border-danger/40 bg-danger-surface px-3.5 py-3 text-ui-sm text-danger"
              >
                {generalError}
                {error?.code === 'account_locked' && typeof error.payload.retry_after === 'number'
                  ? ` Повторите через ${Math.ceil((error.payload.retry_after as number) / 60)} мин.`
                  : ''}
              </p>
            )}

            <Button type="submit" fullWidth loading={mutation.isPending}>
              {isLogin ? 'Войти' : 'Создать аккаунт'}
            </Button>
          </form>

          <p className="mt-6 text-center text-ui-sm text-fg-muted">
            {isLogin ? (
              <>
                Ещё нет аккаунта?{' '}
                <Link to="/register" className="text-accent hover:underline">
                  Зарегистрироваться
                </Link>
              </>
            ) : (
              <>
                Уже есть аккаунт?{' '}
                <Link to="/login" className="text-accent hover:underline">
                  Войти
                </Link>
              </>
            )}
          </p>

          <p className="mt-4 text-center text-ui-sm text-fg-dim">
            <Link to="/import" className="hover:text-fg">
              Импорт по ссылке доступен и без входа
            </Link>
          </p>
        </section>
      </div>
    </div>
  )
}
