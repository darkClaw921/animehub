# AnimeHub — единый план реализации

Документ отменяет и заменяет четыре проработки. Где они расходились — решение принято здесь и помечено **[выбор]**. Всё, что не вошло, перечислено в §10.

---

## 0. Сквозные решения (фиксируются до первой строки кода)

| # | Вопрос | Решение | Почему |
|---|---|---|---|
| 0.1 | Схема БД | Именование и состав таблиц **плана 1** (мн. число, `title_ru/title_romaji`), долитый `anime_alias`, `sync_runs`, `episode_events`, `domain_blocklist` из плана 2 и `source_health`-логика (в памяти) из плана 4 | План 1 единственный выведен из всех 7 экранов; SSE/polling-resume и фильтры импорта требуют нормализованных `import_job_*` |
| 0.2 | Номер серии | `number INTEGER NOT NULL` + `sub_number INTEGER NOT NULL DEFAULT 0` + `category` в ключе. Никаких `REAL` | float в UNIQUE-ключе SQLite = потерянные спецвыпуски и коллизии |
| 0.3 | Исходящий HTTP | **Один** клиент `app/net/client.py::SafeAsyncClient` (SSRF-пиннинг, ручные редиректы). robots/throttle/cache — слои поверх. `parsers/http.py` и `ingest/http.py` не существуют | Импорт по пользовательской ссылке — главный SSRF-вектор, не прокси |
| 0.4 | Запись в SQLite | Один `Engine`, `PRAGMA busy_timeout=5000`, `BEGIN IMMEDIATE` в write-сервисах, декоратор `@retry_on_locked`. **`WriteGate` удалён** | `asyncio.Lock` недостижим из sync-роутов в threadpool — конструкция нерабочая |
| 0.5 | Live-лог импорта | **v1 — polling** `GET /import/jobs/{pid}?after_seq=N` (1 c, 5 c при `document.hidden`). Таблица `import_job_events` остаётся. SSE `/events` — P2, поверх тех же `seq` и того же словаря событий | Убирает event_bus, heartbeat, лимиты соединений, двойной реконнект, буферизацию за прокси. Лог живёт 15 секунд |
| 0.6 | Словарь событий импорта | `step_changed, source_state, match_result, progress, episode, counters, log, summary, error, done`. Коды плана 1 (`page_loaded`, `episode_duplicate`, …) — внутрь `log.payload.code` + `params` | Фронт собирает текст сам (антифрод XSS, i18n) |
| 0.7 | Стрим-токен | Один подписанный **контекст** + относительный путь в URL: `/api/v1/stream/{ctx}/s/{b64url(rel)}`. Привязка к `user_id`, не к сессии | 360 msgpack-токенов на эпизод не нужны; хост всё равно собирает сервер из `ctx.origin_base` |
| 0.8 | Пароль | argon2id `t=3, m=65536, p=2`, **без pepper**. Политика: 10–128, без композиционных правил, блоклист 10k, `GET /auth/policy` для фронта | Pepper из `SECRET_KEY` рядом с БД = нулевая защита, риск невосстановимой потери всех паролей |
| 0.9 | CSRF | Stateless double-submit: cookie `ah_csrf = HMAC(K_CSRF, session_hash)` + заголовок `X-CSRF-Token` + проверка `Origin`/`Sec-Fetch-Site`. Колонка `csrf_secret` не заводится. `sendBeacon` **запрещён**, вместо него `fetch(..., {keepalive:true})` | Beacon не умеет заголовки → терялся бы прогресс на закрытии вкладки |
| 0.10 | Cookie | Имя **всегда** `ah_session`, `Secure` по флагу `COOKIE_SECURE`. Префикс `__Host-` не используем | Динамическое имя куки = «в проде не логинится» |
| 0.11 | Гостевой импорт | `/import` **публичен** для шагов 1–3, `POST /confirm` → `401 login_required` + `POST /claim` после логина | 01-home дословно: «Без регистрации: вставьте адрес тайтла» |
| 0.12 | robots.txt | **Не применяется** к URL, введённому пользователем руками. Применяется к пагинации (стр. 2..N), `source.resync`, фоновым задачам. `Crawl-delay` — нижняя граница троттла всегда | Иначе главная функция продукта отвечает «robots запрещает» на ссылку, которую пользователь сам открывает в браузере |
| 0.13 | Видео v1 | **AniLibria** (`anilibria.top/api/v1`) — единственный поставщик потоков. Kodik/VK/aniboom — не в v1 (`kodik.info/.cc/aniqit.com` — NXDOMAIN) | Проверено живыми запросами |
| 0.14 | Метаданные | **AniList** primary (стабилен, без антибота), **Shikimori** best-effort (DDoS-Guard, cookie-jar `__ddg*`, деградация в «источник недоступен»), **Jikan** только `/anime/{id}` (эндпоинт `/episodes` отдаёт 504) | |
| 0.15 | «18/14/9 сайтов» | `source_sites.support_level ∈ ('api','profile','generic','drm_blocked','unsupported')`, 18 строк в сиде. Цифры считаются из БД, констант в JSX нет. 14 «поддерживается» обеспечиваются **декларативными профилями** `parsers/profiles/*.yaml` | Crunchyroll = `drm_blocked`, исключён из resync и резолва |
| 0.16 | Фасеты каталога | **Глобальные**, из ночной таблицы `facet_counts`. Контекстный запрос — только `relaxed_total`, и только при `total < 20` | Дизайн 03 показывает суммы = 12 847 (глобальные) |
| 0.17 | Здоровье зеркал | EWMA **в памяти** из фактического проксирования, батч-флаш в `episode_sources` раз в 60 с. Активный `mirror.probe` удалён | Простукивание чужих CDN = бан IP ради косметической колонки |
| 0.18 | Тема | Только **dark**. Токены в CSS двухтемные, светлые значения берутся из `.pen` скриптом, не на глаз | Светлой темы в экспорте нет |
| 0.19 | Отклонения от дизайна | Ровно три: гостевая шапка (Войти/Регистрация вместо аватара), экраны `/login` + `/register`, страница `/schedule` (собрана из блоков 01/07, ссылка есть в шапке всех экранов). `/sources` — публичная страница футера, не выдумка | Записывается в `docs/deviations.md` |
| 0.20 | Контракт | Префикс `/api/v1` везде, тело **snake_case**. `frontend/src/shared/api/schema.d.ts` генерируется `openapi-typescript` из `openapi.json` на этапе сборки → расхождение ломает `npm run build` | Закрывает весь класс расхождений фронт↔бэк |
| 0.21 | Headless-сайдкар | **Нет.** Ни в v1, ни в compose | Иначе обоснование «второй контейнер нарушает требование» противоречит само себе; playwright = +1.5 ГБ |

---

## 1. Архитектура и структура репозитория

Один процесс `uvicorn --workers 1`: FastAPI (sync-роуты в threadpool + async для стрима/воркеров), in-process durable-очередь на таблице, планировщик-корутина, статика фронта. Один контейнер, один порт.

```
animehub/
├── docker-compose.yml                 # 1 сервис app, 1 маппинг порта, named volume ah-data
├── docker-compose.override.yml        # dev: тот же 1 порт, vite внутри контейнера на 127.0.0.1:5173
├── Dockerfile                         # frontend-build → deps(uv export) → runtime
├── .dockerignore .gitignore .env.example Makefile README.md
├── docs/
│   ├── schema.md                      # ЕДИНСТВЕННЫЙ источник правды по БД
│   ├── api.md                         # генерируется из openapi.json
│   ├── deviations.md                  # 3 отклонения от дизайна
│   └── legal.md                       # правовой раздел, takedown
├── docker/entrypoint.sh
│
├── frontend/
│   ├── index.html vite.config.ts tailwind.config.ts postcss.config.js tsconfig.json package.json
│   └── src/
│       ├── main.tsx App.tsx
│       ├── styles/{index.css,tokens.css,fonts.css}
│       ├── app/{providers.tsx,queryClient.ts,router.tsx}
│       ├── shared/
│       │   ├── api/{client.ts,endpoints.ts,queryKeys.ts,schema.d.ts,poll.ts}
│       │   ├── lib/{cn.ts,format.ts,time.ts,url.ts,storage.ts}
│       │   ├── hooks/{useDebouncedValue,useInterval,useAutoScroll,useHotkeys,useDocumentVisibility,usePageTitle}.ts
│       │   └── types/domain.ts
│       ├── ui/                        # Button IconButton SourceChip StatusPill MetaBadge Chip SelectChip
│       │                              # Checkbox Radio Switch Tabs ProgressBar Skeleton Avatar Panel
│       │                              # SectionHead DataTable Popover Dropdown Dialog Tooltip TextField
│       │                              # PasswordField Toast EmptyState ErrorState Spinner Kicker
│       ├── components/
│       │   ├── layout/   Header HeaderSearch UserMenu Footer PageShell NeonStreaks
│       │   ├── anime/    AnimeCard AnimeCardGrid EpisodeRow EpisodeList SourceTable SourceRow
│       │   ├── schedule/ ScheduleWeek ScheduleDay ScheduleEpisode CountdownTimer CountdownCard CountdownPanel
│       │   ├── lists/    WatchlistTable WatchlistRow ListTabs ContinueCard ContinueHero StatStrip
│       │   │             SourcesPanel QuickImportCard
│       │   ├── import/   Stepper LinkInputCard DetectedTitleCard AlternativesCard ProgressCard
│       │   │             LogConsole ImportEpisodesTable ImportFilters SummaryBar SuccessBanner
│       │   ├── player/   PlayerSurface PlayerControls SkipIntroButton QualityMenu AudioTrackMenu
│       │   │             SubtitleMenu StreamSourceTable NextUpPanel AutoplayToggle AboutEpisodeCard
│       │   └── catalog/  CatalogFilterBar CatalogSidebar ActiveFilterChips Pagination NoResultsHint PromoImportTile
│       ├── features/{auth,catalog,anime,lists,import,player,schedule,meta}/
│       └── pages/{home,auth,catalog,anime,player,import,lists,schedule,sources,legal,NotFoundPage}
│
└── backend/
    ├── pyproject.toml uv.lock requirements.txt   # requirements.txt = uv export --frozen (для Docker)
    ├── alembic.ini
    ├── alembic/{env.py,script.py.mako,versions/}
    │       0001_initial.py · 0002_fts5.py (условная) · 0003_seed_reference.py
    ├── tests/
    │   ├── conftest.py fixtures/http/*.json fixtures/m3u8/*.m3u8
    │   ├── test_ssrf.py           # ОБЯЗАТЕЛЕН, пишется первым
    │   ├── test_proxy_range.py test_hls_rewrite.py test_tokens.py
    │   ├── test_auth.py test_csrf.py test_ratelimit.py
    │   ├── test_normalize.py test_matching.py test_dedup.py
    │   └── test_import_flow.py test_catalog.py
    └── app/
        ├── main.py config.py logging_conf.py seed.py
        ├── core/keys.py                       # HKDF: K_SESSION, K_CSRF, K_STREAM, K_IPSALT
        ├── db/
        │   ├── base.py                        # DeclarativeBase + MetaData(naming_convention)
        │   ├── session.py                     # ОДИН engine, get_db
        │   ├── pragmas.py retry.py            # @retry_on_locked, tx_immediate()
        │   └── types.py                       # UtcDateTime, JSONText
        ├── models/{user,anime,source,episode,userdata,importing,schedule,system}.py
        ├── schemas/{common,auth,user,anime,episode,source,catalog,lists,progress,schedule,importing,stream,meta}.py
        ├── api/
        │   ├── router.py deps.py errors.py    # RFC 9457 problem+json
        │   └── routes/{auth,users,catalog,anime,episodes,sources,lists,progress,imports,schedule,stream,meta,health}.py
        ├── net/
        │   ├── ssrf.py transport.py client.py # SafeAsyncClient — ЕДИНСТВЕННЫЙ egress
        │   ├── throttle.py robots.py cache.py # cache: метаданные в БД, тела на диск
        │   └── encoding.py                    # charset из заголовка → meta → cp1251 fallback
        ├── parsers/
        │   ├── types.py base.py registry.py normalize.py matching.py dedup.py pipeline.py resync.py
        │   ├── adapters/{anilist,anilibria,shikimori,jikan}.py
        │   ├── generic/{__init__,jsonld,microdata,opengraph,anchors,players,pagination,profile_runner}.py
        │   └── profiles/*.yaml                # 14 деклараций сайтов
        ├── resolvers/
        │   ├── base.py registry.py unpackers.py
        │   └── {anilibria,sovetromantica,aniboom,sibnet,generic}.py
        ├── stream/
        │   ├── tokens.py context.py proxy.py hls.py subtitles.py concurrency.py health.py img.py
        ├── security/{passwords,sessions,csrf,ratelimit,headers,sanitize}.py
        ├── services/{auth_service,catalog_service,anime_service,episode_service,list_service,
        │             progress_service,schedule_service,import_service,facets_service,meta_service}.py
        ├── workers/
        │   ├── queue.py scheduler.py
        │   └── tasks/{import_validate,import_match,import_parse,import_apply,source_resync,
        │              schedule_refresh,facets_rebuild,cleanup}.py
        ├── data/common_passwords.txt
        └── static/                            # сюда кладётся фронт в образе (в git — .gitignore)
```

---

## 2. Схема БД

Правила: PK `id INTEGER PRIMARY KEY AUTOINCREMENT`; даты `DATETIME` UTC (`datetime.now(timezone.utc)`, линт `ruff DTZ`); булевы `INTEGER CHECK (x IN (0,1))`; JSON — `TEXT`; **все колонки, входящие в UNIQUE, — `NOT NULL DEFAULT ''`** (в SQLite `NULL != NULL`, иначе дедуп не работает); `PRAGMA foreign_keys=ON`.

### 2.1 Пользователи

**`users`** — `id`, `username`, `username_norm UNIQUE`, `password_hash`, `display_name` (= username при регистрации), `avatar_initials` (2 символа username), `plan_badge NULL` (декоративно), `is_active`, `failed_login_count`, `locked_until`, `settings_json` (`{tz, autoplay, preferred_quality, preferred_audio, list_sort, per_page}`), `password_changed_at`, `created_at`, `updated_at`, `last_login_at`.
Индекс: `ux_users_username_norm`. *`role` не заводится (§10).*

**`auth_sessions`** — `id`, `user_id → users CASCADE`, `token_hash UNIQUE` (sha256), `created_at`, `last_seen_at` (апдейт не чаще 5 мин), `expires_at`, `absolute_expires_at`, `ip TEXT`, `user_agent TEXT`, `revoked_at`.
Индексы: `ix_as_user`, `ix_as_expires`. *`csrf_secret` нет — CSRF stateless.*

### 2.2 Каталог

**`anime`** — `id`, `slug UNIQUE`, `title_ru`, `title_romaji`, `title_en`, `title_native`, `title_norm`, `synonyms_json`, `kind CHECK IN ('tv','movie','ova','ona','special','music')`, `status CHECK IN ('announced','ongoing','released','paused')`, `season_year`, `season_code`, `aired_on`, `released_on`, `episodes_total`, `episodes_aired`, `duration_min`, `description`, `poster_url`, `backdrop_url`, `poster_source_slug`, `rating_score REAL`, `rating_votes`, `age_rating`, `studios_json`, `airing_day_of_week`, `airing_time_local`, `airing_tz`, `next_episode_no`, `next_episode_at`, `airing_checked_at` (когда каталог последний раз спрашивали о дате), `sources_count`, `episodes_count`, `audio_tracks_count`, `sub_tracks_count`, `max_quality`, `has_ru_dub`, `has_ru_sub`, `has_orig_sub`, `is_complete`, `popularity`, `favorites`, `created_by_user_id → users SET NULL`, `created_at`, `updated_at`, `meta_synced_at`.
Индексы: `ix_anime_title_norm`, `ix_anime_status_sources(status, sources_count DESC)`, `ix_anime_rating_score`, `ix_anime_updated_at`, `ix_anime_season_year`, `ix_anime_kind`.

**`anime_alias`** — `id`, `anime_id CASCADE`, `alias_norm`, `lang`, `source`. Индекс `ix_alias_norm`. Источник контента для FTS и recall матчинга.

**`anime_fts`** — обычная (**не** external-content) `CREATE VIRTUAL TABLE anime_fts USING fts5(anime_id UNINDEXED, ru, romaji, en, native, aliases, tokenize='unicode61 remove_diacritics 2')`. Наполняется в `anime_service.upsert()`/`reindex()`. Триггеров нет → batch-миграции Alembic безопасны. При отсутствии FTS5 в сборке SQLite (проверка `sqlite_compileoption_used('ENABLE_FTS5')` в entrypoint) — таблица не создаётся, поиск падает на `LIKE` по `anime_alias`.

**`anime_external_ids`** — `id`, `anime_id CASCADE`, `provider CHECK IN ('shikimori','mal','anilist','kitsu','anidb','anilibria','other')`, `external_id`, `url`, `confidence REAL`, `verified`, `created_at`. `ux_aei_provider_external(provider, external_id)`, `ux_aei_anime_provider(anime_id, provider)`.

**`genres`** — `id`, `slug UNIQUE`, `name_ru`, `name_en`, `kind`, `anime_count`.
**`anime_genres`** — `anime_id`, `genre_id`, **`rank INTEGER NOT NULL DEFAULT 100`**, `is_primary`. PK(anime_id, genre_id). `rank` решает «прыгающую» хлебную крошку «Каталог / Приключения / Frieren» на 04.

**`facet_counts`** — `dimension` (`genre|kind|sources_bucket|audio|quality|year`), `code`, `label`, `count`, `rebuilt_at`. PK(dimension, code). Перестраивается ночным `facets_rebuild`.

### 2.3 Источники

**`source_sites`** (сид 18 строк) — `id`, `slug UNIQUE`, `name`, `domain`, `domains_json` (алиасы: `anilibria.top` + `['anilibria.tv','aniliberty.top']`), `adapter` (`anilist|anilibria|shikimori|jikan|profile|generic`), `profile_key` (имя yaml), **`support_level CHECK IN ('api','profile','generic','drm_blocked','unsupported')`**, `capabilities_json`, `provides_metadata/provides_episodes/provides_video`, `logo_letter`, `accent_color`, `is_enabled`, `health_status CHECK IN ('ok','degraded','down')`, `health_checked_at`, `last_error`, `rate_limit_rpm`, `default_sync_interval_sec`, `requires_referer`, `titles_count`, `episodes_count` (глобальные, для `/status`), `created_at`, `updated_at`.

**`anime_sources`** — `id`, `anime_id CASCADE`, `site_id → source_sites RESTRICT`, `url`, `external_key NOT NULL DEFAULT ''`, `title_on_source`, `role CHECK IN ('video','metadata','both')`, `episodes_found`, `episodes_expected`, `missing_numbers_json`, `tracks_summary`, `audio_tracks_count`, `sub_tracks_count`, `tracks_json`, `status CHECK IN ('synced','syncing','stale','error','disabled')`, `last_synced_at`, `last_success_at`, `next_sync_at`, `sync_interval_sec`, `error_code`, `error_message`, `fail_count`, `added_by_user_id → users SET NULL`, `created_at`, `updated_at`.
Уникальность: **`ux_as_anime_url(anime_id, url)`** и `ux_as_key(anime_id, site_id, external_key)` — **не глобальная по url**; `import.apply` делает `INSERT … ON CONFLICT DO UPDATE`, второй пользователь получает «источник уже подключён», а не 409.
Индексы: `ix_as_anime`, `ix_as_next_sync`, `ix_as_added_by`.

**`domain_blocklist`** — `domain PK`, `until`, `reason`. Применяется мгновенно (takedown), читается перед каждым egress.

### 2.4 Серии и зеркала

**`episodes`** — `id`, `anime_id CASCADE`, `season_no INTEGER NOT NULL DEFAULT 1`, **`number INTEGER NOT NULL`**, **`sub_number INTEGER NOT NULL DEFAULT 0`** (12.5 → 12/5), `number_abs`, `category NOT NULL DEFAULT 'regular' CHECK IN ('regular','movie','special','ova')`, `title_ru`, `title_romaji`, `title_en`, `description`, `duration_sec`, `aired_at`, `thumbnail_url`, `skips_checked_at` (когда у внешнего каталога таймингов последний раз спрашивали про эту серию), `mirrors_count`, `status CHECK IN ('published','placeholder','needs_review')`, `meta_updated_at`, `created_at`, `updated_at`. Тайминги пропуска живут не здесь, а в `episode_skips` (см. 4.7): у одного опенинга бывает несколько вариантов от разных источников.
**Ключ дедупликации: `ux_ep_key(anime_id, season_no, category, number, sub_number)`**.
Индексы: `ix_ep_order(anime_id, season_no, category, number, sub_number)`, `ix_ep_aired_at`.

**`episode_sources`** — `id`, `episode_id CASCADE`, `anime_source_id CASCADE`, `site_id RESTRICT`, `page_url`, `embed_url`, `external_key NOT NULL DEFAULT ''`, `title_on_source`, `quality_max`, `qualities_json`, `audio_label`, `audio_lang`, `audio_kind CHECK IN ('dub','voiceover','original','none')`, `duration_sec`, `filesize_bytes` (только mp4 через HEAD; для HLS `NULL` + `filesize_is_estimate`), `filesize_is_estimate`, **`stream_kind CHECK IN ('hls','mp4','dash')`**, **`is_playable INTEGER DEFAULT 1`** (0 = только на сайте источника; `iframe` из enum убран, `frame-src 'none'`), `health CHECK IN ('stable','slow','unavailable','geo_blocked','unknown')`, `block_reason`, `reliability_pct`, `latency_ms`, `probe_ok_count`, `probe_fail_count`, `report_count`, `priority`, `last_ok_at`, `last_seen_at`, `created_at`, `updated_at`.
`ux_es_key(episode_id, site_id, external_key)`, `ux_es_page(episode_id, page_url)`; `ix_es_episode_priority(episode_id, priority)`.
`reliability_pct/latency_ms` — батч-флаш из памяти раз в 60 с и на shutdown. «Выбран/Резерв» — вычисляемая роль, не колонка.

**`episode_source_tracks`** (закрывает дыру «субтитры») — `id`, `episode_source_id CASCADE`, `kind CHECK IN ('audio','sub')`, `lang`, `label` («Оригинал + субтитры RU»), `url`, `format CHECK IN ('vtt','srt','ass','embedded')`, `is_default`, `is_supported` (ass → 0, кнопка disabled). Индекс `ix_est_source_kind`.

### 2.5 Стрим

**`stream_contexts`** — `id TEXT PK` (16 байт b64url), `user_id`, `episode_source_id`, `origin_base` (префикс, дальше нельзя), `host`, `extra_hosts_json`, `headers_json` (referer/origin/UA/cookies), `stream_kind`, `depth`, `created_at`, `expires_at`, `revoked_at`. Индекс `ix_sc_expires`.
**`resolved_streams`** — `id`, `episode_source_id CASCADE`, `quality`, `stream_url`, `stream_kind`, `base_url`, `req_headers_json`, `bytes_total`, `resolver`, `resolved_at`, `expires_at`, `last_used_at`. `ix_rs_source_quality`.

### 2.6 Пользовательские данные

**`user_anime_list`** — `id`, `user_id CASCADE`, `anime_id CASCADE`, `status CHECK IN ('watching','planned','completed','on_hold','dropped')`, `score REAL CHECK (0..10)`, `episodes_watched`, `rewatch_count`, `is_favorite`, `notify_new_episodes`, `preferred_site_id → source_sites SET NULL`, `preferred_audio_label`, `preferred_quality`, `note`, `added_at`, `updated_at`, `completed_at`, `last_watched_at`.
`ux_ual(user_id, anime_id)`; `ix_ual_user_status_updated`, `ix_ual_user_last_watched`.

**`watch_progress`** — `id`, `user_id CASCADE`, `episode_id CASCADE`, `anime_id CASCADE` (денорм), `position_sec`, `duration_sec`, `percent`, `is_watched`, `watched_at`, `last_episode_source_id SET NULL`, `last_site_id SET NULL`, `audio_label`, `quality`, `created_at`, `updated_at`.
**`ux_wp(user_id, episode_id)` — ключ «единого прогресса»**: позиция привязана к канонической серии, а не к зеркалу.
`ix_wp_user_updated`, `ix_wp_user_anime`.

**`episode_events`** — `id`, `anime_id`, `episode_id`, `kind CHECK IN ('new_episode','source_added','source_error')`, `created_at`. Питает «Новые серии», «Вышло, пока вас не было», «Сегодня в эфире». Заменяет `user_activity`+`user_reminders` (§10).

### 2.7 Импорт

**`import_jobs`** — `id`, `public_id UNIQUE`, `user_id NULL CASCADE`, `anon_key NULL`, `status CHECK IN ('draft','validating','matching','parsing','awaiting_confirm','applying','completed','failed','cancelled')`, `current_step CHECK IN ('link','recognize','episodes','confirm')`, `step_states_json`, `detected_site_id`, `anime_id SET NULL`, `target_mode CHECK IN ('new','existing')`, `match_confidence`, `episodes_expected`, `episodes_processed`, `found_count`, `duplicate_count`, `error_count`, `needs_review_count`, `pages_total`, `pages_done`, `progress_pct`, `eta_sec`, `existing_episodes_count`, `will_add_count`, `will_total_count`, `selected_count`, `integrity_ok`, `integrity_report_json`, `draft_saved_at`, `error_code`, `error_message`, `last_event_seq`, `created_at`, `started_at`, `finished_at`, `updated_at`, `expires_at` (TTL 24 ч).
`ix_ij_user_created`, `ix_ij_status`, `ix_ij_expires`.
**«Библиотека» для чисел «8 уже есть / 14 станет»** = `user_anime_list` ∪ `anime_sources.added_by_user_id = me`; счётчики шага 4 считаются по этому множеству. `will_add` **исключает** `needs_review` и `error`.

**`import_job_links`** — `id`, `job_id CASCADE`, `url`, `site_id`, `detected_site_name`, `is_primary`, `status CHECK IN ('pending','validating','valid','parsing','done','error','removed')`, `validation_note`, `http_status`, `error_code`, `error_message`, `episodes_listed`, `retry_count`, `created_at`, `updated_at`. `ux_ijl(job_id, url)`.

**`import_job_candidates`** — `id`, `job_id CASCADE`, `anime_id SET NULL`, `provider`, `external_id`, `title`, `year`, `kind`, `episodes_total`, `poster_url`, `confidence`, `rank`, `is_selected`. `ix_ijc_job_rank`.

**`import_job_episodes`** — `id`, `job_id CASCADE`, `link_id CASCADE`, `season_no`, `number`, `sub_number`, `category`, `title`, `source_labels`, `site_ids_json`, `duration_sec`, `aired_at`, `status CHECK IN ('found','duplicate','error','needs_review')`, `error_message`, `matched_episode_id SET NULL`, `page_url`, `embed_url`, `quality`, `audio_label`, **`selected INTEGER DEFAULT 0`** (ставится в 1 только для `status='found'` → «ВЫБРАНО 6 ИЗ 9»), `created_at`.
`ux_ije(job_id, link_id, season_no, category, number, sub_number)`, `ix_ije_job_status`.

**`import_job_events`** — `id`, `job_id CASCADE`, `seq`, `ts`, `level`, `event` (§0.6), `code`, `params_json`. `ux_ije_seq(job_id, seq)`.

### 2.8 Системные

**`task_queue`** — `id`, `kind`, `payload_json`, `priority`, `status CHECK IN ('queued','running','done','failed','cancelled')`, `run_at`, `attempts`, `max_attempts`, `locked_at`, `locked_by`, `dedup_key`, `last_error`, `created_at`, `updated_at`, `finished_at`.
Индексы: `ix_tq_ready(status, run_at, priority)`, **`ux_tq_dedup(dedup_key) UNIQUE WHERE dedup_key IS NOT NULL AND status IN ('queued','running')`**.

**`parse_cache`** — `url_hash PK`, `url`, `etag`, `last_modified`, `content_hash`, `status_code`, **`body_path`** (тело на диске `/data/cache/http/<hh>/<hash>`, в БД только метаданные), `size_bytes`, `fetched_at`, `expires_at`.

**`schedule`** — `id`, `anime_id CASCADE`, `season_no`, `episode_no`, `episode_id SET NULL`, `airs_at`, `tz`, `status CHECK IN ('scheduled','aired','delayed','cancelled')`, **`sources_count`** (факт: `episodes.mirrors_count`), **`expected_sites_count`** + `expected_site_ids_json` (прогноз: сайты, выкладывавшие предыдущие серии этого тайтла, `anime_sources.role IN ('video','both') AND status != 'error'`), `source_of_truth`, `confidence`, `created_at`, `updated_at`. `ux_sch(anime_id, season_no, episode_no)`, `ix_sch_airs_at`.

**`sync_runs`** — `id`, `anime_source_id CASCADE`, `started_at`, `finished_at`, `added`, `duplicates`, `errors`, `status`, `log_json`.

---

## 3. Контракт API (`/api/v1`, ошибки RFC 9457 `application/problem+json`, тело snake_case)

Права: `—` публично · `A` сессия · `A?` публично, с сессией обогащается · `O` владелец.

### 3.0 Мета и системные
| Метод | Путь | Ответ |
|---|---|---|
| GET | `/meta/features` | `{proxy:'proxy'\|'redirect'\|'off', download:bool, import:bool, registration:bool, invite_required:bool}` — фронт кеширует со `staleTime: Infinity`, рефетч при `503 proxy_disabled` |
| GET | `/meta/summary` | `{titles_total, sites_known:18, sites_supported:14, sources_active:9, parsers_health:'ok'\|'degraded'\|'down', updated_at}` — строка футера «18 источников · парсеры в норме» |
| GET | `/meta/sites` | 18 сайтов: `{slug,name,domain,logo_letter,support_level,capabilities,health_status,titles_count,episodes_count,last_error}` |
| GET | `/healthz` `/readyz` | liveness / БД+миграции+FTS5+очередь |

### 3.1 Вход / регистрация (экранов в дизайне нет — §0.19)
| Метод | Путь | Вход → Ответ | Права |
|---|---|---|---|
| GET | `/auth/policy` | `{username:{min:3,max:32,pattern}, password:{min:10,max:128,deny_common:true}, invite_required:bool}` | — |
| GET | `/auth/csrf` | 204 + `Set-Cookie: ah_csrf` — **вызывается фронтом до первого POST** | — |
| POST | `/auth/register` | `{username,password,invite_code?}` → 201 `User` + Set-Cookie | — |
| POST | `/auth/login` | `{username,password,remember_me}` → 200 `User`. `401 invalid_credentials` (одинаково для «нет юзера»/«неверный пароль», dummy-verify), **`423 account_locked` + `retry_after`** | — |
| POST | `/auth/logout` · `/auth/logout-all` | 204 (logout-all → `stream_contexts.revoked_at`) | A |
| GET | `/auth/me` | `User{id,username,display_name,avatar_initials,plan_badge,settings,sources_connected,created_at}` — **исключён из глобального перехвата 401** | A |
| PATCH | `/auth/me` | `{settings}` только (редактора профиля нет) | A |
| POST | `/auth/password` | `{current_password,new_password}` → 204 + отзыв прочих сессий | A |

### 3.2 01-home (лендинг) и 07-myhome
| Метод | Путь | Ответ |
|---|---|---|
| GET | `/home/landing` | `{popular:[AnimeCard], sites:[SiteChip×18], summary}` — гостевая главная |
| GET | `/me/home` | `{greeting, metrics{new_episodes,in_progress,sources}, continue:[ContinueItem], next_release, today_on_air:[], week_schedule, missed:[]}` (A) |
| GET | `/schedule/week` | `?from&scope=all\|my\|watching` → 7 дней × `ScheduleEpisode{time_local, episode_no, anime, status, relative_label, sources_count, expected_sites_count, is_today}` |
| GET | `/schedule/today` · `/schedule/upcoming` | «Сегодня в эфире · 2 серии» / «Дальше в ваших тайтлах · 9 серий» |
| GET | `/schedule/next` | `{anime, episode_no, season_no, airs_at, airs_at_label, sites, sites_more, **server_time**}` — клиент считает offset один раз, дальше тикает от него |
| GET | `/progress/continue` | `?limit=4` → Continue Cards (A) |
| POST | `/me/new-episodes/mark-all-watched` | `{ids?[], watched:true\|false}` — undo для тоста (A) |

**tz:** сервер всегда берёт `user.settings.tz` (fallback `Europe/Moscow`); query-параметр `tz` принимается только от анонима.

### 3.3 02-import
| Метод | Путь | Вход → Ответ | Права |
|---|---|---|---|
| POST | `/import/detect` | `{url}` → `{site{slug,name,support_level,logo_letter}, url_kind:'title'\|'episode'\|'unknown', normalized_url, supported:bool}` | — |
| GET | `/import/sites` | 18 + `supported_count:14` | — |
| POST | `/import/jobs` | `{url \| urls[], anime_id?}` → 202 `ImportJob` | A? (гость: `ah_anon`, 3/час на IP) |
| GET | `/import/jobs/{pid}` | **`?after_seq=N`** → полное состояние + `events[]` после `seq` + `last_event_seq`. Это и есть «live»-канал (polling 1 c) | O |
| GET | `/import/jobs/{pid}/episodes` | `?filter=all\|new\|duplicates\|errors\|needs_review&page` + счётчики фильтров | O |
| PATCH | `/import/jobs/{pid}/episodes/{eid}` | `{selected}` | O |
| POST | `/import/jobs/{pid}/episodes/select` | `{mode:'all'\|'new'\|'none', ids?[]}` | O |
| POST | `/import/jobs/{pid}/links` · `/links/{lid}/retry` · DELETE `/links/{lid}` | вторая ссылка / «Повторить» после 403 / «Убрать источник» — разбор продолжается | O |
| GET | `/import/jobs/{pid}/candidates` | `?q` — альтернативы 96/84/61/47 % + «Найти вручную» | O |
| POST | `/import/jobs/{pid}/match` | `{anime_id \| candidate_id \| external:{provider,id}}` → пишет `anime_external_ids.verified=1` | O |
| POST | `/import/jobs/{pid}/stop` | → `awaiting_confirm` с тем, что успели | O |
| GET | `/import/jobs/{pid}/report` | `integrity_report_json`: `{gaps:[…], out_of_range:[…], dup_titles:[…], streams_ok:n, checked_at}` | O |
| POST | `/import/jobs/{pid}/claim` | привязывает гостевую job к user после логина | A |
| POST | `/import/jobs/{pid}/confirm` | `{add_to_list:'watching'}` → 202, итог `{anime_id, added:6, skipped:2, total:14}`. Гость → `401 login_required` + `job_public_id` | A |
| POST | `/import/jobs/{pid}/cancel` | 204 | O |

### 3.4 03-catalog
| Метод | Путь | Параметры / ответ |
|---|---|---|
| GET | `/catalog` | `q, genre[], year_from, year_to, status, kind[], site[], min_sources, audio, quality[], score_min, score_max, complete_only, sort(sources\|score\|updated\|year\|title\|popularity), order, page(≤200), per_page(12\|24\|48), similar_to` → `Page[AnimeCard]` + `hint{relax:{dimension,label,extra_count}}` при `total<20` |
| GET | `/catalog/facets` | **без параметров** — глобальные счётчики из `facet_counts` |
| GET | `/catalog/filters` | справочники: жанры, годы, статусы, сайты, сортировки |
| GET | `/search` | `q` → `{kind:'query'\|'url', items, detected_site?}` — поле в шапке принимает и ссылку |

`page ≤ 200`, дальше `422 too_deep` с подсказкой «уточните фильтры».

### 3.5 04-anime
| Метод | Путь | Ответ / примечание | Права |
|---|---|---|---|
| GET | `/anime/{id_or_slug}` | полная карточка + `primary_genre` (по `anime_genres.rank`) + `metrics{episodes_collected, episodes_announced, sources_total, sources_active, sources_error, audio_tracks, sub_tracks, progress_pct, episodes_watched, remaining_minutes}` + `user{list_status, score, continue{episode_id, number, position_sec, site, audio_label}}` | A? |
| GET | `/anime/{id}/seasons` | `[{season_no,label,episodes_count},{category:'movie',label:'Фильмы'}]` | — |
| GET | `/anime/{id}/episodes` | `season, category, sort, page` → `EpisodeRow{id, number, sub_number, title, duration_sec, aired_at, mirrors[], mirrors_more, action:'watch'\|'continue'\|'rewatch', progress_pct}` | A? |
| GET | **`/anime/{id}/episodes/lookup`** | `?season=2&number=12&sub_number=0&category=regular` → полный `Episode` + `prev_id/next_id`. **Резолвер URL плеера → episode_id** | A? |
| GET | `/anime/{id}/sources` | `AnimeSourceRow{…, status, status_label, error_message}` — RU-подписи с сервера, клиентского маппинга нет | — |
| GET | `/anime/{id}/sources/status` | лёгкий polling: `[{id,status,episodes_found,last_synced_at}]` | — |
| POST | `/anime/{id}/sources` | `{url}` → 202 `{import_job}` | A |
| POST | `/anime/{id}/sources/refresh` · `/sources/{sid}/refresh` | 202 | A |
| PATCH/DELETE | `/anime/{id}/sources/{sid}` | `{is_enabled?, role?, url?}` / 204 | A |
| GET | `/anime/{id}/similar` | `?limit=6`; «Смотреть все» → `/catalog?similar_to={id}` | — |

### 3.6 05-player
| Метод | Путь | Ответ |
|---|---|---|
| GET | `/episodes/{id}` | + `description`, `meta_updated_at`, `intro_start_sec/intro_end_sec`, `prev_episode_id`, `next_episode_id`, `progress{}` |
| GET | `/episodes/{id}/mirrors` | `[{id, site, quality_max, audio_label, reliability_pct, latency_ms, health, block_reason, filesize_bytes, filesize_is_estimate, is_playable, role:'selected'\|'fallback'\|'slow'\|'unavailable'}]` + **`audio_options:[{audio_label, audio_lang, audio_kind, mirror_ids[], best_quality}]`** + `subtitle_options:[{lang,label,format,is_supported,mirror_id}]` |
| **GET** | `/episodes/{id}/stream` | `?mirror_id&quality` — **GET, идемпотентно** (иначе нельзя префетчить следующий эпизод) → `{ctx_token, playback_url, kind, duration_sec, quality, audio_label, subtitle_tracks:[{lang,label,url}], expires_at}`. Ошибка: **`409 no_playable_mirror {tried:[…]}`** |
| POST | `/episodes/{id}/mirrors/rescan` | 202 (20/час) |
| POST | `/episodes/{id}/mirrors/{mid}/report` | `{reason}` → 204, `health='unavailable'` |
| GET | `/episodes/{id}/next` | `?limit=8` — автоплей-лист |
| GET | `/stream/{ctx}/p.m3u8?u=<b64rel>` | переписанный плейлист |
| GET/HEAD | `/stream/{ctx}/s/{b64rel}` | сегмент / ключ / mp4, Range проброшен |
| GET | `/stream/{ctx}/sub/{b64rel}.vtt` | субтитры, SRT→VTT на лету |
| GET | `/img?u=<signed>` | постеры через тот же guard (CSP `img-src 'self'`) |

### 3.7 Прогресс (единый между источниками)
| Метод | Путь | Вход → Ответ |
|---|---|---|
| PUT | `/progress/episodes/{id}` | `{position_sec, duration_sec, mirror_id?, quality?, audio_label?}` → **`{saved_at, percent, skipped:bool}`** — `saved_at` всегда эффективный (при пропуске записи возвращается прежний), UI не «замирает» |
| POST | `/progress/episodes/{id}/watched` | `{watched}` → обновляет `user_anime_list.episodes_watched`, `last_watched_at` |
| DELETE | `/progress/episodes/{id}` | «Пересмотреть» |
| POST | `/progress/bulk-watched` | `{anime_id?, episode_ids?[], up_to_number?, scope:'new_episodes', watched:true\|false}` |

### 3.8 06-lists
| Метод | Путь | Ответ |
|---|---|---|
| GET | `/me/lists/counts` | `{watching:24, planned:61, completed:48, on_hold:9, dropped:6}` |
| GET | `/me/lists` | `status,q,sort,page,per_page` → `Page[WatchlistRow]` (+ «Показать ещё» = page+1, склейка на клиенте) |
| PUT | `/me/lists/{anime_id}` | `{status?, score?, episodes_watched?, notify_new_episodes?, preferred_site_id?, preferred_audio_label?}`. **`status` необязателен**: дефолт `watching` при наличии прогресса, иначе `planned`; в ответе — итоговый статус (кнопка «В мой список» переименовывается) |
| DELETE | `/me/lists/{anime_id}` | 204 |
| GET | `/me/stats` | `{titles, episodes_watched, hours, sources, avg_score}` |
| GET | `/me/history` | `?cursor` — «Вся история» из `watch_progress ORDER BY updated_at DESC` |
| GET | `/me/new-episodes` | + `total` |
| GET | `/me/sources` | **пользовательские** счётчики: `COUNT(DISTINCT anime_id) WHERE added_by_user_id=me` |

### 3.9 Публичные страницы футера
`GET /meta/sites` → `/sources`; `GET /meta/summary` → `/status`; `/about`, `/legal/copyright`, `/legal/terms` — статические страницы фронта; `POST /meta/site-request {domain, note}` → «Запросить сайт» (пишет в лог + `task_queue` kind `noop`, без UI администратора).

---

## 4. Движок парсинга

### 4.1 DTO (`parsers/types.py`)
```python
class Capability(StrEnum): TITLE; EPISODE_LIST; EPISODE_TITLES; AIR_DATES; STREAMS; SEARCH; SCHEDULE
class MatchStrength(IntEnum): NONE=0; WEAK=1; STRONG=2

@dataclass(slots=True)
class TitleCandidate:
    source: SourceRef
    title_ru/title_romaji/title_en/title_native: str|None; synonyms: list[str]
    year, season, kind, status, episodes_total, episodes_aired, duration_min
    poster_url, description, genres, studios
    external_ids: dict[str,str]          # {"mal","shikimori","anilist","anilibria"}

@dataclass(slots=True)
class EpisodeRef:
    season: int; number: int; sub_number: int = 0; category: str = "regular"
    absolute_number: int|None
    title/title_ru/title_en: str|None
    aired_at, duration_sec, page_url, embed_url, thumbnail
    opening: tuple[int,int]|None; ending: tuple[int,int]|None
    streams: list[StreamRef]; tracks: list[TrackRef]
    confidence: float; issues: list[str]   # ["synthetic","no_title","no_stream"]
```

### 4.2 Адаптеры (проверенные эндпоинты)
| Адаптер | База | Даёт | Лимит |
|---|---|---|---|
| **anilist** (primary metadata) | `POST https://graphql.anilist.co` | `Media{id idMal title{romaji english native} synonyms format status episodes duration seasonYear startDate airingSchedule nextAiringEpisode}`; `Media(idMal:)` — мост MAL→AniList | **25 rpm** (заголовок отдаёт 30) |
| **anilibria** (единственный поставщик видео) | `https://anilibria.top/api/v1` | `/anime/releases/{alias}` → `episodes[]{ordinal,name,name_english,duration,hls_480/720/1080,opening{start,stop},ending}`; `/app/search/releases`; `/anime/schedule/week`; `is_blocked_by_geo` | 3 rps / 60 rpm |
| **shikimori** (best-effort) | REST `https://shikimori.one/api`, GraphQL строго `POST https://shikimori.io/api/graphql` **без follow_redirects** | `/animes/{id}` (ru/ja/en, `myanimelist_id`, `next_episode_at`), `/external_links` (автопредложение соседних источников). **Списка серий нет** → синтетика `confidence=0.4, issues=["synthetic","no_title"]` → «нужна проверка» | 5 rps / 90 rpm; за DDoS-Guard: персистентная cookie-jar `__ddg*`, при челлендже → `status='error'`, `error_message='сайт закрыл доступ'` |
| **jikan** | `https://api.jikan.moe/v4/anime/{id}` **только** | тайтл en/ja. `/episodes` не используется (504). Требует сжатия: с `Accept-Encoding: identity` шлюз стабильно отвечает 504 | 3 rps / 60 rpm |
| **anime365** | `https://smotret-anime.online/api/series/{id}` | тайтл (ru/romaji/ja), `episodes[]{episodeInt, episodeTitle, firstUploadedDateTime}` без трейлеров. Сам сайт закрыт формой входа, API открыто | 30 rpm |
| **animelib** | `https://api.cdnlibs.org/api` | `/anime/{slug_url}` + `/episodes?anime_id=` → номер, сезон, название. Описание приходит деревом узлов редактора | 30 rpm |
| **yummyanime** | `https://api.yani.tv` | `/anime/{alias}` + `/anime/{id}/videos` → номер, длительность, тайминги опенинга и эндинга | 30 rpm |
| **profile** (4 сайта) | `parsers/profiles/<slug>.yaml` | декларативно, см. 4.3 | из `source_sites.rate_limit_rpm` |
| **generic** | любой домен | каскад эвристик, см. 4.4 | 1 rps |

### 4.3 Профили сайтов — декларативный разбор без Python
`parsers/profiles/jutsu.yaml`:
```yaml
slug: jutsu
domains: [jut.su]
encoding: windows-1251           # подсказка на случай, если сайт кодировку не объявит
title:
  selector: "h1.header_video, h1"
  strip: ["Смотреть", "все серии и сезоны"]
episodes:
  link: "a.short-btn.video"
  number_regex: '/episode-(\d{1,4})\.html'
  season_regex: '/season-(\d{1,4})/'
```
Runner: `parsers/generic/profile_runner.py` — исполняет yaml, никакого Python на сайт. Добавление сайта = один файл + строка в сиде `source_sites`.

**Кодировка — подсказка, а не приказ.** Порядок: заголовок ответа → `<meta charset>` → `encoding` из
профиля → utf-8 → cp1251. Сайты переезжают на utf-8 не предупреждая, и записанная в профиле cp1251
превратила бы исправленную страницу обратно в мусор (так сломался разбор `animevost.org`).

**Три способа хранить список серий**, все декларируются в том же yaml:

| Способ | Ключ | Кто так делает |
|---|---|---|
| ссылки в разметке | `link` + `number_regex` | jut.su, amd.online |
| строка javascript | `script_map: {var, number_regex}` | animevost.org — `var data = {"1 серия":"id"}` |
| страница встроенного плеера | `player: {iframe, link, number_regex}` | online.anidub.com — на странице тайтла списка нет вовсе |

Разбор пар ключ-значение в `script_map` идёт регулярным выражением, а не `json.loads`: в таких
объектах регулярно встречается запятая перед закрывающей скобкой. Для `player` ссылкой серии
остаётся страница тайтла — адрес внутри плеера живёт недолго.

**Чистка заголовка**: `strip` (точные подстроки), `strip_regex` (меняющееся — счётчик серий вида
`[1-6 из 12+]`), `split` + `take` (заголовок «Русское название / Romaji» разводится по двум полям).

### 4.4 GenericHtmlAdapter (каскад, `priority=1000`)
1. `JsonLdStrategy` (0.95) — `TVSeries|TVSeason|Movie|VideoObject`, `@graph`, `episode[]`, `episodeNumber/name/datePublished/timeRequired`.
2. `MicrodataStrategy` (0.85) — `schema.org/TVEpisode`.
3. `OpenGraphStrategy` (0.6) — только тайтл.
4. `EpisodeAnchorHeuristic` (0.5) — рабочая лошадка: группировка `<a>` по (CSS-путь родителей, шаблон href с `\d+→#`), крупнейшая группа ≥3 с монотонными числами. `EP_PATTERNS`: `(?:серия|серию)\s*[№#]?\s*(\d{1,4})`, `(\d{1,4})\s*(?:-я\s*)?серия`, `episode\s*(\d{1,4})`, `\bep\.?\s*(\d{1,4})\b`, `第(\d{1,4})話`, `/episode[-_/](\d{1,4})`, `/(?:seriya|series)-(\d{1,4})`, `^\s*(\d{1,4})\s*$`.
5. `EmbeddedPlayerStrategy` (0.7) — `iframe[src]`, `data-src|data-player|data-file`, inline JSON c `.m3u8`/`file:` → отдаёт `embed_url` в `resolvers.registry`.
6. `PaginationStrategy` — `link[rel=next]`, `.pagination a`, `?page=N`, `/page/N/`. `MAX_PAGES=20`, `MAX_EPISODES=2000`. Со страницы 2 включается robots.

`normalize.py`: `normalize_title` (NFKC, lower, ё→е, снятие «смотреть онлайн», «1-12 серия», тегов качества), `parse_episode_number → (season, number, sub_number, category)` (12.5 → `sub_number=5`, «Фильм» → `category='movie'`), `parse_duration`, `parse_air_date` (dateparser ru/en/ja), `absolute_to_seasonal`.

### 4.5 Матчинг (`parsers/matching.py`) — калибровка плана 2
Recall: FTS5 top-50 → rapidfuzz. Скоринг:
```
S = 1.00 при совпадении external_id (mal|anilist|shikimori|anilibria)
иначе:  0.55·title(0.6·token_set_ratio + 0.4·partial_ratio по всем названиям и алиасам)
      + 0.15·year(1.0 точно | 0.6 ±1 | 0.5 если None)
      + 0.10·kind(1.0 | 0.3 tv↔ona | 0.0 tv↔movie)
      + 0.10·episodes(1.0 | 0.7 ±2 | 0.5 None)
      + 0.10·season_no
Штрафы: −0.25 movie(episodes==1) vs >3 серий; −0.15 при |Δyear|>2
```
Пороги: `≥0.90` AUTO (дизайн 96 %), `0.70–0.89` SUGGEST (84/61/47 %), `<0.70` MANUAL. Гард: `top1−top2 < 0.05` → принудительно SUGGEST.

### 4.6 Дедупликация (`parsers/dedup.py`)
Ключ `(anime_id, season_no, category, number, sub_number)`. Исходы: `FOUND` / `DUPLICATE` (добавляется только зеркало + трек) / `ERROR` («плеер не отдал ссылку», зеркало не создаётся) / `NEEDS_REVIEW` (нет названия, дыра в нумерации, `number > episodes_total`, выброс длительности).
Поля серии не затираются: заполненное остаётся, пустое дополняется первым источником, который его назвал. Тайминги пропуска — исключение: у них своя таблица `episode_skips`, где вариант каждого источника лежит отдельно и выбирается в момент воспроизведения (см. 4.7).
`IntegrityReport(gaps, out_of_range, dup_titles, streams_ok)` → «Проверка целостности пройдена» + `GET /report`.

### 4.7 Тайминги пропуска (`services/skips_service.py`)
Таблица `episode_skips(episode_id, kind ∈ opening|ending|recap|preview, start_sec, end_sec, provider ∈ site|aniskip|user, source_slug, ref_duration_sec, user_id)`, ключ `(episode_id, kind, provider, source_slug)` — строка это последний ответ провайдера, а не архив.
Границы верны для конкретного рипа, поэтому вместе с ними хранится длина серии, на которой их измерили. Выбор варианта: отметка зрителя → сайт играющего зеркала → другой сайт → каталог; расхождение длины больше `DURATION_TOLERANCE_SEC` снимает `auto_ok` — кнопка остаётся, автопропуск нет.
Внешний каталог — `api.aniskip.com` по MAL id, только `season_no == 1` и `category == 'regular'`: нумерация у каталога внутрисезонная, а идентификатор у тайтла один, и для второго сезона пришли бы чужие тайминги. Пустой ответ помечает `episodes.skips_checked_at` (не спрашиваем неделю), сетевая ошибка — нет.
`GET /episodes/{id}/skips?duration_sec=&mirror_id=` (длина приходит от плеера — у зеркал она заполнена редко), `PUT`/`DELETE` — отметки зрителя, общие для всех, как жалоба на зеркало.

### 4.8 Пайплайн импорта
**Логика** — `parsers/pipeline.py::ImportPipeline`. **Исполнитель** — `task_queue` (durable), не `asyncio.Task`. `JobManager` не существует.

```
POST /import/jobs → job(status='validating') + task import.validate_link → 202 {public_id}

import.validate_link   normalize_user_url() → SafeAsyncClient GET (robots НЕ применяется)
                       → detect_site → LinkVerdict → «Ссылка валидна · страница тайтла · 12 эпизодов»
                       → event step_changed(link=done) → ставит import.match_title
import.match_title     fetch_title сильнейшего адаптера + обогащение (external_links, Media(idMal:))
                       → TitleMatcher → AUTO: anime_id, SUGGEST: candidates, MANUAL: ждём /match
                       → event match_result → ставит import.parse_episodes
import.parse_episodes  async-генератор EpisodeRef → dedup → import_job_episodes + event episode
                       → каждые N: counters, progress(page X/Y, eta = EWMA·остаток)
                       → status='awaiting_confirm', event summary{will_add, existing, will_total}
import.apply           одна транзакция BEGIN IMMEDIATE: upsert anime/episodes/episode_sources/
                       episode_source_tracks + anime_sources ON CONFLICT DO UPDATE
                       + user_anime_list(add_to_list) + episode_events + anime_service.recount()
                       → status='completed', event done
```
Каждый шаг — короткая write-транзакция; внешний HTTP всегда **до** её открытия. `seq` инкрементируется в той же транзакции, что и событие. Рестарт контейнера: `running` с `locked_at < now-10мин` возвращаются в `queued` — разбор продолжается, «Черновик сохранён 12:04» честен.

**403-путь (основной сценарий, не редкий):** `detect_block()` (403/503 + `cf-mitigated`/`cf-ray`/`<title>Just a moment`/DDoS-Guard) → `import_job_links.status='error'`, `error_code='http_403'`, текст «Дополнительный источник недоступен — сайт закрыл доступ. Импорт продолжится без него.», `actions=['retry','remove']`, **джоба продолжается**. «Повторить» = одна попытка с browser-like UA + `Referer: origin` + свежей cookie-jar. Три 403 за 24 ч → `domain_blocklist`.
**Фолбэк на метаданные:** если ссылка не разобралась, но из URL/`<title>` вытащено название — матчим через AniList/Shikimori и всё равно строим тайтл со списком серий; исходная ссылка сохраняется как `anime_sources(role='video', status='error')`. Пользователь получает результат, а не пустой экран.

### 4.9 Ресинхронизация (`workers/scheduler.py`, тик 60 с)
`source.resync` для `next_sync_at <= now AND status != 'disabled'`. Интервалы: ongoing 3 ч, released 7 д, announced 24 ч; выравнивание по `nextAiringEpisode.airingAt` / `publish_day`. Провалы: `interval *= 2**fail_count`, потолок 7 д, `fail_count ≥ 5` → `disabled`. `stale` при `now − last_success > 24 ч` (ongoing) / 14 д (released). Дешёвый `probe()` (ETag, `updated_at`/`fresh_at` AniLibria, `updated_at` Shikimori) до полного разбора. Новые серии → `episode_events(kind='new_episode')`.
`schedule_refresh` — раз в час, двумя шагами. **Сетевой:** у AniList пачками по 50 (`id_in` / `idMal_in`, только поля `status episodes nextAiringEpisode`) спрашиваются даты следующих серий. Дата живёт до выхода этой серии, поэтому одного похода при импорте не хватает: без переспроса расписание застывает на первой же неделе. Частота — `airing_checked_at`: выходящие 3 ч, остальные 24 ч. Редкий обход завершённых нужен ради статуса: плееры и разборщики по профилю статуса не знают и оставляют `released` по умолчанию, а с ним тайтл выглядит завершённым. Молчание каталога о тайтле — ответ (отметка ставится), недоступность каталога — нет (иначе авария закрыла бы тайтл на сутки). **Локальный:** `anime.next_episode_at` разворачивается в записи `schedule`, прошедшие закрываются в `aired` с пересчётом зеркал. Отбор строго по наличию даты, без оглядки на статус: статус приходит от источника и врёт чаще самой даты.
`facets_rebuild`, `cleanup` — раз в сутки.

---

## 5. Видео-прокси и SSRF

### 5.1 Принцип
Прокси **никогда** не принимает URL от клиента. Клиент получает `ctx_token` (подписанный контекст, созданный сервером после резолва) и относительные пути внутри `ctx.origin_base`. Абсолютный URL собирает сервер. Подмена хоста структурно невозможна.

### 5.2 `net/ssrf.py`
```python
BLOCKED_V4 = 0.0.0.0/8 10/8 100.64/10 127/8 169.254/16 172.16/12 192.0.0/24 192.0.2/24
             192.88.99/24 192.168/16 198.18/15 198.51.100/24 203.0.113/24 224/4 240/4 255.255.255.255/32
BLOCKED_V6 = ::/128 ::1/128 ::ffff:0:0/96 64:ff9b::/96 64:ff9b:1::/48 100::/64
             2001:db8::/32 2002::/16 fc00::/7 fe80::/10 ff00::/8
BLOCKED_HOST_EXACT   = localhost, metadata.google.internal, metadata, instance-data, kubernetes.default
BLOCKED_HOST_SUFFIX  = .local .internal .localdomain .onion .arpa
ALLOWED_PORTS = {80, 443}          # переменной STREAM_ALLOW_PRIVATE_NETWORKS НЕ СУЩЕСТВУЕТ

validate_url_shape(raw) -> httpx.URL
    len ≤ 4096; scheme ∈ {http,https}; userinfo запрещён; IDNA(uts46) нормализация;
    запрет \r\n\t\0 в хосте; порт ∈ ALLOWED_PORTS; domain_blocklist; PROXY_HOST_DENY/ALLOWLIST

resolve_and_pin(u) -> PinnedTarget
    IP-литерал → _ip_is_public() (ipv4_mapped/sixtofour/teredo разворачиваются)
    иначе getaddrinfo(timeout=3) → ЕСЛИ ХОТЬ ОДИН ответ приватный — отказ целиком
    → список кандидатов (перебирается при ConnectError, не берётся good[0])
```
Проверяется **результат DNS**, а не строка хоста — это закрывает `0177.0.0.1`, `2130706433`, `0x7f000001`, `localtest.me`, `*.nip.io`, `*.sslip.io` разом.

### 5.3 `net/transport.py` + `net/client.py`
```python
class PinnedTransport(httpx.AsyncHTTPTransport):
    # request.url.host := target.ip; headers['Host'] := original; extensions['sni_hostname'] := original
    # → TLS-сертификат проверяется по настоящему имени, DNS-rebinding невозможен (повторного резолва нет)

class SafeAsyncClient:
    # ОДИН долгоживущий экземпляр на приложение (app.state.http), не на запрос:
    #   HLS = ~360 запросов на эпизод, новый TLS-handshake каждый — недопустимо
    follow_redirects=False, http2=False, Accept-Encoding: identity
    async def stream_with_redirects(method, url, headers, max_redirects=3) -> (resp, final_url)
        # каждый хоп: validate_url_shape + resolve_and_pin; кросс-хост → сброс Cookie/Authorization
        # возвращает КОРТЕЖ, не динамический атрибут на httpx.Response
    async def fetch_text_capped(url, max_bytes, allow_types)   # счёт по РАСПАКОВАННЫМ байтам
```
Лимиты тел: HTML 2 MiB, JSON 1 MiB, m3u8 4 MiB (и 50 000 строк), ключ 1 KiB, субтитры 512 KiB, картинка 5 MiB.
`net/encoding.py`: `charset` из заголовка → `<meta charset>` → **cp1251 fallback** (jut.su, sibnet).

### 5.4 Токены (`stream/tokens.py`)
```
ctx_token = b64url(json{v:1, c:ctx_id, u:user_id, e:exp}) + "." + b64url(hmac_sha256(K_STREAM, payload))
URL сегмента:   /api/v1/stream/{ctx_token}/s/{b64url(rel)}
URL плейлиста:  /api/v1/stream/{ctx_token}/p.m3u8?u={b64url(rel)}
URL субтитров:  /api/v1/stream/{ctx_token}/sub/{b64url(rel)}.vtt
```
Проверка: HMAC (`compare_digest`) → `exp` → `u == current_user.id` (**не** session_hash: ротация сессии не должна ронять просмотр) → `ctx.revoked_at IS NULL` → `rel` не содержит `..`, ведущего `/`, `\`, CR/LF → `urljoin(ctx.origin_base, rel)` обязан начинаться с `ctx.origin_base` и иметь хост из `{ctx.host} ∪ ctx.extra_hosts`.
TTL: `ctx` 6 ч, плейлист-ответы `no-store`. `403 token_expired` — отдельный код; фронт перезапрашивает `GET /episodes/{id}/stream` и восстанавливает `currentTime`.

### 5.5 `stream/proxy.py`
```python
ALLOWED_UPSTREAM_RESP = {content-type, content-length, content-range, accept-ranges, etag, last-modified}
SAFE_CT = video/ audio/ application/octet-stream application/vnd.apple.mpegurl
          application/x-mpegurl audio/mpegurl text/vtt application/x-subrip
RANGE_RE      = ^bytes=(\d{1,15})-(\d{1,15})?$
RANGE_SUFFIX  = ^bytes=-(\d{1,15})$        # ОБЯЗАТЕЛЬНО: Safari дочитывает moov хвостом
CHUNK = 256 * 1024                          # не 64 KiB — меньше переключений GIL
```
- Range: одиночный и суффиксный проксируются как есть; multi-range → `416`; битый → игнор. Если апстрим не поддерживает Range (`Accept-Ranges` отсутствует) — зеркало помечается `no_seek`, UI отключает перемотку (эмуляцию отбрасыванием байт **не делаем**).
- Заголовки апстриму: `User-Agent`, `Referer`, `Origin`, `Cookie` из `ctx.headers_json`, `Accept-Encoding: identity`.
- Ответ: только allowlist заголовков + `Content-Type` из allowlist, `X-Content-Type-Options: nosniff`, `Content-Security-Policy: sandbox; default-src 'none'`, `Cross-Origin-Resource-Policy: same-origin`, `Set-Cookie` вырезается.
- `401/403/404/410` от апстрима → `record_fail` + **`502 upstream_unavailable`** → фронт уходит на следующее зеркало. Один раз синхронно пробуется перерезолв при протухшей CDN-ссылке.
- Ресурсы — только в `AsyncExitStack`; при disconnect клиента Starlette отменяет таск, `finally` закрывает upstream и семафор; каждые ~2 МБ проверяется `request.is_disconnected()`. Сторож `STREAM_MAX_SECONDS=14400`.
- Таймауты: `connect=5, read=20, write=10, pool=5` (read — между чанками).

### 5.6 Параллелизм (`stream/concurrency.py`)
`asyncio.BoundedSemaphore` + `try: await asyncio.wait_for(sem.acquire(), 0) except TimeoutError: 429` — **без `sem._value`**.
Считаются только `kind ∈ {segment, mp4}`; `playlist`, `key`, `sub` из семафора исключены (иначе hls.js упирается в лимит в середине серии: видео + аудио + ключ + refresh = 4 запроса).
Дефолты: `PROXY_MAX_CONCURRENT_PER_USER=6`, **`PROXY_MAX_CONCURRENT_GLOBAL=8`** (1080p ≈ 2.5 Мбит/с ⇒ 8 зрителей ≈ 20 Мбит/с в каждую сторону; README содержит таблицу «зритель-час = 2.2 ГБ трафика»).

### 5.7 HLS (`stream/hls.py`)
Переписываются строки-URI и атрибуты `URI="…"` в `EXT-X-KEY, EXT-X-SESSION-KEY, EXT-X-MAP, EXT-X-MEDIA, EXT-X-I-FRAME-STREAM-INF, EXT-X-PART, EXT-X-PRELOAD-HINT, EXT-X-RENDITION-REPORT`. `EXT-X-BYTERANGE` не трогается (клиент пришлёт Range, прокси пробросит).
- `base_url` = **URL после всех редиректов** (`final_url` из кортежа).
- Строка после `#EXT-X-STREAM-INF` → `kind='playlist'` (суффикс `/p.m3u8`, `Content-Type: application/vnd.apple.mpegurl`), иначе `segment`.
- `guard_assert_same_origin` на этапе **переписывания**: сегмент вне `ctx.host ∪ extra_hosts` выбрасывается ещё до запроса.
- LIVE (нет `#EXT-X-ENDLIST`) → `no-store`, микрокеш 2 с. VOD → микрокеш 5 мин.
- `METHOD=SAMPLE-AES-CTR` + `KEYFORMAT=urn:uuid:edef8ba9…` (Widevine) → `BLOCKED`, зеркало `unavailable`, в UI «Недоступен» (Crunchyroll = ровно этот кейс из дизайна).
- Глубина ≤3, размер ≤4 MiB / 50 000 строк.

### 5.8 Субтитры (`stream/subtitles.py`)
`SRT → VTT` конвертация на лету (тривиальная), `VTT` — как есть, `ASS` → `is_supported=0`, кнопка в UI disabled с тултипом. Отдаётся `<track src="/api/v1/stream/{ctx}/sub/{rel}.vtt">` — same-origin, CSP не мешает.

### 5.9 Безопасность приложения
- **Пароли**: argon2id `t=3, m=65536 KiB, p=2, hash_len=32`; `needs_rehash` при логине; блоклист 10k; NFKC; dummy-verify при отсутствии юзера.
- **Сессии**: `secrets.token_urlsafe(32)`, в БД `sha256`; cookie `ah_session` HttpOnly/SameSite=Lax/Path=/, `Secure` по флагу; idle 30 д, абсолют 90 д; ротация при логине и смене пароля.
- **CSRF**: `ah_csrf = HMAC(K_CSRF, session_hash)` (не HttpOnly) + `X-CSRF-Token` + `Origin`/`Sec-Fetch-Site` (нет обоих → отказ для unsafe). Исключения: `/auth/login`, `/auth/register` (только Origin + rate limit).
- **Rate limit** (`security/ratelimit.py`, единая таблица, in-memory bucket + `users.failed_login_count/locked_until` в БД; таблицы `login_attempts` нет):

| Область | Лимит | Реакция |
|---|---|---|
| `POST /auth/login` per IP | 5 / мин | 429 + Retry-After |
| `POST /auth/login` per username | 10 неудач → 1→2→5→15→60 мин | **423 account_locked** + `retry_after` |
| `POST /auth/register` per IP | 3 / час | 429 |
| `POST /import/jobs` | user 10/час (гость 3/час на IP), 1 параллельный | 429 «Импорт уже выполняется» |
| `GET /episodes/*/stream` | 60 / мин на пользователя | 429 |
| `GET /stream/*` | 300 req/мин + семафоры §5.6 | 429 без очереди |
| весь API | 600 / мин на IP | 429 |

Ключ: `user_id` либо `blake2b(ip + K_IPSALT)`. **`X-Forwarded-For` не доверяется**, пока `TRUSTED_PROXIES` пуст; `--forwarded-allow-ips="${TRUSTED_PROXIES:-127.0.0.1}"`.
- **Санитизация** парсинга (`security/sanitize.py`): NFC, вырезание BiDi (U+202A–202E, U+2066–2069), C0/C1, снятие тегов, лимиты (названия 300, описания 5000, лог 500).
- **CSP** (объединённая, единственно рабочая):
```
default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline';
img-src 'self' data: blob:; media-src 'self' blob:; worker-src 'self' blob:;
connect-src 'self'; font-src 'self'; object-src 'none'; frame-src 'none';
frame-ancestors 'none'; base-uri 'none'; form-action 'self'
```
`'unsafe-inline'` в `style-src` — потому что все прогресс-бары дизайна это `style={{width}}` (атрибут → `style-src-attr` → fallback на `style-src`). `worker-src blob:` — потому что hls.js создаёт воркер из blob. `upgrade-insecure-requests` и HSTS выдаются **только при `HTTPS_ENABLED=1`** (иначе self-hosted на `http://192.168.1.10:8080` получает белый экран).
Прочие заголовки: `X-Content-Type-Options`, `Referrer-Policy: no-referrer`, `X-Frame-Options: DENY`, `Permissions-Policy`, `COOP: same-origin`, `CORP: same-origin`, `X-Robots-Tag: noindex`, `robots.txt: Disallow: /`.
- **Gzip**: свой `ConditionalGZipMiddleware` по `content-type` (`application/json|text/html|text/css|application/javascript`) и с исключением путей `/api/v1/stream`, `/api/v1/img`, `/api/v1/import/*/events` — штатный `GZipMiddleware` снял бы `Content-Length` и убил 206.
- **Логи**: токены редактируются (`/api/v1/stream/<redacted>`), апстрим-URL — только при `DEBUG=1`; IP только хешем в rate-limit (в `auth_sessions` — открытым, это данные владельца для «Активные сессии»).

---

## 6. Фронтенд

### 6.1 Токены (`src/styles/tokens.css`) — RGB-триплеты + `rgb(var(--x) / <alpha-value>)`
Даёт бесплатно все полупрозрачные наложения дизайна (`#582CFF1F` → `bg-accent/12`, `#FFFFFF33` → `bg-veil/20`, `#0A0A0ACC` → `bg-scrim/80`).
```css
:root, [data-theme='dark'] {
  --ah-bg:10 10 10;               --ah-surface:18 18 22;        --ah-surface-2:23 23 28;
  --ah-surface-sunken:12 12 17;   --ah-surface-violet:23 16 48; --ah-chip-violet:28 17 64;
  --ah-chip-violet-border:74 42 204; --ah-chip-violet-fg:138 122 204; --ah-today:18 16 42;
  --ah-fg:255 255 255; --ah-fg-muted:161 161 161; --ah-fg-dim:107 107 117; --ah-fg-faint:85 85 95;
  --ah-border:34 34 51; --ah-accent:88 44 255; --ah-accent-2:191 64 255; --ah-accent-3:0 242 255;
  --ah-success:34 197 94; --ah-warning:245 158 11; --ah-danger:239 68 68; --ah-danger-surface:26 18 20;
  --ah-skeleton:34 34 43; --ah-veil:255 255 255; --ah-scrim:10 10 10;
  --ah-panel-a:#1B1140; --ah-panel-b:#101018; --ah-promo-a:#2A1160; --ah-promo-b:#101018;
  --ah-thumb-a:#241748; --ah-thumb-b:#0E0E14; --ah-poster-a:#2B1A63; --ah-poster-b:#0D0D13;
}
[data-theme='light'] { /* генерируется скриптом из .pen, в v1 не подключается */ }
.on-media { --ah-fg:255 255 255; --ah-veil:255 255 255; --ah-scrim:10 10 10; }  /* оверлеи плеера */
```

### 6.2 `tailwind.config.ts` — ключевое
Цвета — через `c('--ah-x')`. Шрифты: `@fontsource-variable/geist` + `geist-mono` (локально, `font-src 'self'`, кириллица проверяется, иначе ручные `@font-face`).
Кегли сняты с экспорта 1:1: `display 68/73/-2`, `title-xl 52/55/-1.6`, `title-lg 38`, `title 32`, `h4 24/30/-0.6`, `h6 19/25`, `stat-xl 38/38/-1.4`, `stat-lg 34`, `timer 30`, `stat 26`, `stat-xs 22`, `lead 17/27`, `body 15/24`, `body-sm 14/23`, `ui 14`, `ui-sm 13`, `card 14/19`, `mono 12/.3`, `mono-sm 11/.4`, `mono-xs 10/.3`, `mono-2xs 9/1`.
`borderRadius {DEFAULT:4px, lg:8px, pill:999px}`; `maxWidth {page:1240px, canvas:1440px, card:420px}`; `width {sidebar:264, panel:380, player:856, list:832}`.
Тени: `hero-input, card-accent, poster, panel, summary, step-active, focus, glow-dot`. Градиенты: `grad-avatar, grad-panel, grad-promo, grad-progress, grad-played, grad-thumb, grad-poster, grad-hero-scrim`.
Анимации: `shimmer, pulse-dot, caret`. `backdropBlur.header: 10px`.
**Правки по критике:** отступы-алиасы `sm/md/lg/xl` в `spacing` **не заводим** (конфликт `w-sm` ↔ `max-w-sm`) — используем `p-2/p-4/p-6/p-10`. `@tailwindcss/forms` не подключаем (не используется). `lucide-react` импортируется по путям (`lucide-react/dist/esm/icons/circle-play`) — барел даёт 10–20 с холодного старта Vite.
**Инвентарь иконок (сверен с экспортом):** `circle-play, layers, star, play, pause, check, refresh-cw, clock-alert, triangle-alert, circle-alert, arrow-right, arrow-left-right, arrow-down, arrow-up-down, arrow-down-narrow-wide, chevron-left/right/up/down, chevrons-right, x, search, search-x, list, list-filter, layout-grid, link, link-2, link-2-off, clipboard, git-merge, sparkles, copy, circle, circle-check, circle-check-big, circle-x, circle-dot, ellipsis, ellipsis-vertical, shield-check, zap, moon, bell, captions, settings, picture-in-picture-2, maximize, volume-2, skip-back, skip-forward, history, plus, scan-line, download, flag, bookmark-plus`. `funnel` в дизайне **нет** — это `list-filter`.

### 6.3 Маршруты
```tsx
createBrowserRouter([{ path:'/', element:<RootLayout/>, errorElement:<RouteError/>, children:[
  { index:true,                     element:<HomeRoute/> },        // guest→01, auth→07
  { element:<RequireGuest/>, children:[
      { path:'login',    element:<LoginPage/> },
      { path:'register', element:<RegisterPage/> }]},
  { path:'catalog',                 element:<CatalogPage/> },      // 03
  { path:'anime/:animeId',          element:<AnimePage/> },        // 04
  { path:'schedule',                element:<SchedulePage/> },     // из блоков 01/07
  { path:'import',                  element:<ImportPage/> },       // 02 — ПУБЛИЧНЫЙ
  { path:'import/:jobId',           element:<ImportPage/> },
  { path:'sources',                 element:<SourcesPage/> },      // публичная, футер
  { path:'status',                  element:<StatusPage/> },
  { path:'about',                   element:<AboutPage/> },
  { path:'legal/copyright',         element:<CopyrightPage/> },
  { path:'legal/terms',             element:<TermsPage/> },
  { element:<RequireAuth/>, children:[
      { path:'lists',                            element:<ListsPage/> },   // 06
      { path:'watch/:animeId/s:season/e:number', element:<PlayerPage/> },  // 05, ?mirror=&t=
      { path:'history',                          element:<HistoryPage/> }]},
  { path:'*', element:<NotFoundPage/> }]}])
```
Пока `useMe()` в `pending` — `AppBootSkeleton`, не редирект. Гостевая шапка: «Войти» (ghost) + «Регистрация» (primary), «Добавить ссылку» → `/import`. Поиск в шапке: похоже на URL → `/import?url=`, иначе `/catalog?q=`. Футер — только на лендинге. Ленивые чанки: `PlayerPage` (hls.js), `ImportPage`, `CatalogPage`.

### 6.4 Слой данных
`QueryClient`: `staleTime 60s, gcTime 5m, retry: (n,e)=>e.status>=500 && n<2, refetchOnWindowFocus:false`.
`client.ts`: `fetch(..., {credentials:'include'})`, автоматический `X-CSRF-Token` из cookie, `ApiError{status,code,message,fields}`. Глобальный перехват 401 → `setQueryData(qk.auth.me,null)` + редирект на `/login` — **кроме `/auth/*`** (иначе бутстрап зациклится).
Ключи: `qk.auth.me`, `qk.meta.features`, `qk.catalog.list(f)`, `qk.catalog.facets` (статический — фасеты глобальные), `qk.anime.detail/episodes/sources/similar`, `qk.episode.detail(id)/mirrors(id)/stream(id,mirrorId,q)`, `qk.lists.*`, `qk.home.feed`, `qk.schedule.week(iso)`, `qk.import.job(pid)`.
Оптимистичные: `toggleWatched`, `setListStatus` (перенос строки между табами + счётчики), `rate`. `saveProgress` — без инвалидации, `setQueryData` тихо.

### 6.5 Ключевой интерактив
**Импорт (polling).** `useImportJob(pid)`: `useQuery` с `refetchInterval: status running ? (document.hidden ? 5000 : 1000) : false`, параметр `after_seq` = `lastSeq` из предыдущего ответа, события накапливаются в `useReducer` (кольцевой буфер 500). F5 и возврат на вкладку — бесплатно. Автопрокрутка лога включена, пока `scrollHeight - scrollTop - clientHeight < 24`; ручной скролл вверх выключает, лейбл «АВТОПРОКРУТКА» — кликабельный тумблер. Последняя строка — каретка `animate-caret`. `role="log" aria-live="polite"`, объявляются только `error`/`done`. Уход при `running` → `useBlocker` + Dialog «Разбор продолжится в фоне».
**Плеер.** `useHlsPlayer`: нативный HLS в Safari, иначе динамический `import('hls.js')` (`enableWorker:true, maxBufferLength:30, backBufferLength:60, xhrSetup: x=>x.withCredentials=true`). **Три независимых измерения:** качество = `hls.currentLevel`; **озвучка = другое зеркало** (`audio_options[].mirror_ids` → `useMirrorSwitch`); субтитры = `<track>` из `subtitle_tracks`. Смена зеркала: `t=currentTime` → `switching` → `loadSource` → `MANIFEST_PARSED` → `currentTime=t` → `play()`; таймаут 8 с → откат. Автофоллбек: `NETWORK_ERROR`→`startLoad()`, `MEDIA_ERROR`→`recoverMediaError()`, `403 token_expired`→ перезапрос `GET /episodes/{id}/stream` + восстановление позиции, иначе следующее зеркало по `reliability_pct`, максимум 3 → `ErrorState` «Ни один источник не отдал ссылку» + «Пересканировать»/«Сообщить». Прогресс: throttle 10 с + `pause/seeked/ended/visibilitychange/beforeunload` через **`fetch(..., {keepalive:true})`**. **Пропуск заставок** — по `GET /episodes/{id}/skips`, запрос уходит после `loadedmetadata`, когда известна фактическая длительность файла; кнопка живёт в границах отрезка, эндинг до конца файла превращается в «Следующая серия», автопропуск работает только по точным отрезкам и один раз на серию (перемотка назад внутрь заставки отменяет его). Меню «Пропуск» — режим (`skip_mode` в настройках) и ручная отметка границ. Горячие клавиши: `Space/K, ←/→ ±5, J/L ±10, ↑/↓ vol, M, F, C, N, 0–9` — **реализованы** (`VideoPlayer.tsx`). У `←/→` добавлен разгон: подряд идущие нажатия в одну сторону утраивают шаг до 60 с — без этого пульт бесполезен. Дополнительно обрабатываются кнопки пультов (`shared/lib/density.ts`): «Назад» WebOS `461` и Tizen `10009` снимает по слою — полный экран, затем панель, затем выход; play/pause `415`/`19`/`10252`; перемотка `417`/`412`; а также `MediaPlayPause`, `MediaTrackNext`, `MediaTrackPrevious`. В ТВ-режиме стрелки уступают навигации, когда фокус стоит на кнопке панели: там они переносят фокус, а перематывают только при скрытой панели.
**Каталог.** `useSearchParams` + zod; массивы через запятую; дефолты вырезаются; `page=1` при смене фильтра; debounce 300 мс на текст и слайдер; `placeholderData: keepPreviousData` (сетка не мигает); `isFetching && !isPending` → `opacity-60`.

### 6.6 Состояния и адаптив
Скелетоны повторяют геометрию (`AnimeCardSkeleton` — постер `aspect-[200/284]` + 2 полосы 9px; `ImportRowSkeleton` уже нарисован в дизайне). Пустые/ошибочные состояния — по таблице из плана 3 (`EmptyState(moon)` для дня без релизов, `NoResultsHint` с «Ослабить фильтры» по `hint.relax` с сервера).
Адаптив: `≥1440` 1:1; `1280–1439` поля 48px, сетка 4→3; `1024–1279` сайдбары вниз; `768–1023` неделя → скролл-снап, таблицы → карточки; `<768` навигация в Dialog, `NeonStreaks` off. `prefers-reduced-motion` гасит shimmer/pulse/blur.

---

## 7. Docker и запуск

### Dockerfile
```dockerfile
# 1) фронт
FROM node:22-alpine AS frontend
WORKDIR /fe
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ ./
ENV NODE_OPTIONS=--max-old-space-size=768
RUN npm run build                       # outDir = ./dist (НИКОГДА не ../backend)

# 2) зависимости (без build-essential: manylinux-колёса есть у всех)
FROM python:3.12-slim AS deps
ENV PIP_NO_CACHE_DIR=1 PYTHONDONTWRITEBYTECODE=1
RUN python -m venv /opt/venv
ENV PATH=/opt/venv/bin:$PATH
COPY backend/requirements.txt /src/     # = uv export --frozen --no-dev
RUN pip install -r /src/requirements.txt

# 3) runtime
FROM python:3.12-slim AS runtime
ENV PATH=/opt/venv/bin:$PATH PYTHONUNBUFFERED=1 TZ=UTC
RUN apt-get update && apt-get install -y --no-install-recommends curl tini \
 && rm -rf /var/lib/apt/lists/* && useradd -u 10001 -m app
COPY --from=deps /opt/venv /opt/venv
WORKDIR /app
COPY backend/ /app/
COPY --from=frontend /fe/dist /app/app/static
COPY docker/entrypoint.sh /entrypoint.sh
RUN chmod +x /entrypoint.sh && mkdir -p /data && chown -R app:app /data /app
USER app
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD curl -fsS http://127.0.0.1:8000/healthz || exit 1
ENTRYPOINT ["/usr/bin/tini","--","/entrypoint.sh"]
CMD ["uvicorn","app.main:app","--host","0.0.0.0","--port","8000","--workers","1","--proxy-headers"]
```
`TZ=UTC` в контейнере (не `Europe/Moscow`) — локальные времена считаются из `user.settings.tz`, `datetime.now(timezone.utc)` везде, линт `ruff DTZ`.

### docker/entrypoint.sh
```sh
set -e
: "${DATA_DIR:=/data}"
python - <<'PY'
import os,sqlite3,sys
d=os.environ.get("DATA_DIR","/data")
if not os.access(d, os.W_OK): sys.exit(f"FATAL: {d} не доступен на запись (проверьте volume/ownership)")
c=sqlite3.connect(":memory:")
if not c.execute("select sqlite_compileoption_used('ENABLE_FTS5')").fetchone()[0]:
    print("WARN: SQLite без FTS5 — поиск будет через LIKE"); open(d+"/.no_fts5","w").close()
PY
if [ -z "$SECRET_KEY" ]; then
  [ -f "$DATA_DIR/secret.key" ] || { python -c "import secrets;print(secrets.token_urlsafe(48))" > "$DATA_DIR/secret.key"; chmod 600 "$DATA_DIR/secret.key"; }
  SECRET_KEY="$(cat "$DATA_DIR/secret.key")"; export SECRET_KEY
fi
mkdir -p "$DATA_DIR/cache/http"
alembic upgrade head
python -m app.seed
exec "$@"
```

### docker-compose.yml
```yaml
services:
  app:
    build: { context: ., dockerfile: Dockerfile }
    image: animehub:latest
    container_name: animehub
    restart: unless-stopped
    ports: ["${APP_PORT:-8080}:8000"]          # ЕДИНСТВЕННЫЙ маппинг
    env_file: [.env]
    environment:
      DATABASE_URL: sqlite:////data/animehub.db
      DATA_DIR: /data
    volumes: ["ah-data:/data"]                  # named volume: ownership из образа
    read_only: true
    tmpfs: ["/tmp:size=256m"]
    security_opt: ["no-new-privileges:true"]
    cap_drop: ["ALL"]
    healthcheck: { test: ["CMD","curl","-fsS","http://127.0.0.1:8000/healthz"], interval: 30s, timeout: 5s, retries: 3, start_period: 20s }
    logging: { driver: json-file, options: { max-size: "10m", max-file: "3" } }
volumes: { ah-data: {} }
```
`docker-compose.override.yml` (dev): тот же **единственный** маппинг; внутри контейнера `vite --host 127.0.0.1 --port 5173`, FastAPI при `DEV=1` проксирует всё, что не `/api`, на 5173 включая `Upgrade: websocket` для HMR. Второго `ports:` нет нигде.

### .env.example (единый, генерируется из `config.py`; неизвестный ключ → fail-fast)
```
APP_PORT=8080
APP_ORIGIN=http://localhost:8080
SECRET_KEY=                      # пусто → /data/secret.key
DATABASE_URL=sqlite:////data/animehub.db
DATA_DIR=/data
COOKIE_SECURE=0
HTTPS_ENABLED=0
TRUSTED_PROXIES=                 # пусто = XFF НЕ доверяем
SESSION_TTL_DAYS=30
SESSION_ABSOLUTE_TTL_DAYS=90
REGISTRATION_ENABLED=1
REGISTRATION_INVITE_CODE=
ARGON2_MEMORY_KIB=65536
ARGON2_TIME_COST=3
WORKER_CONCURRENCY=4
IMPORT_ENABLED=1
RESPECT_ROBOTS_TXT=1             # НЕ применяется к URL, введённому пользователем
HOST_RPS_LIMIT=1.0
PARSER_USER_AGENT=AnimeHub/1.0 (+http://localhost:8080/about)
PROXY_ENABLED=1
PROXY_MODE=proxy                 # proxy|redirect|off
PROXY_MAX_CONCURRENT_GLOBAL=8
PROXY_MAX_CONCURRENT_PER_USER=6
PROXY_HOST_ALLOWLIST=
PROXY_HOST_DENYLIST=
DOMAIN_BLOCKLIST=
STREAM_MAX_SECONDS=14400
STREAM_CTX_TTL_SEC=21600
DOWNLOAD_ENABLED=0               # кнопка «Скачать» рендерится disabled с тултипом, НЕ прячется
LOG_LEVEL=INFO
DEBUG=0
```

---

## 8. Порядок реализации (каждый этап заканчивается тем, что можно запустить)

| № | Этап | Результат, который можно проверить |
|---|---|---|
| **0** | `docs/schema.md` + `docs/api.md` (скелет OpenAPI) + `docs/deviations.md`. Ни строки кода до этого | Один документ, на который ссылаются все остальные |
| **1** | Каркас: `config.py` (fail-fast на `SECRET_KEY` < 32 байт и на неизвестный ключ), `core/keys.py`, `db/*`, `models/*`, `alembic 0001`, `seed.py` (18 `source_sites`, жанры), `main.py` с `/healthz`, `/readyz`, Dockerfile, compose, entrypoint | `docker compose up` → `curl localhost:8080/healthz` → `{"status":"ok"}`; `sqlite3 /data/animehub.db .tables` показывает все таблицы |
| **2** | **`net/ssrf.py` + `transport.py` + `client.py` и `tests/test_ssrf.py` целиком.** Ничего сетевого до этого не пишется | `pytest tests/test_ssrf.py` — 24 параметризованных кейса зелёные, включая мок-DNS-пиннинг и редирект `public → 127.0.0.1` |
| **3** | `security/*` (passwords, sessions, csrf, ratelimit, headers) + `api/routes/auth.py` + `/meta/features` + `/meta/summary` | `curl -c j -b j` сценарий register→me→logout→login; неверный пароль 5 раз → `423` |
| **4** | Фронт-каркас: Vite+TS+Tailwind, токены, шрифты, `PageShell/Header/Footer/NeonStreaks`, роутер, `AuthProvider`, `RequireAuth/RequireGuest`, `/login`, `/register`, `/__ui` (dev-витрина примитивов) | Открыть `:8080`, зарегистрироваться, увидеть шапку с аватаром; F5 не выбивает |
| **5** | Адаптеры **anilist** + **anilibria**, `normalize.py`, `matching.py`, `dedup.py`, `task_queue`, `import_service`, эндпоинты импорта, `import.apply` | `POST /import/jobs {url: anilibria.top/anime/releases/…}` → polling → `confirm` → тайтл с 28 сериями и HLS-зеркалами в БД |
| **6** | `stream/tokens.py`, `context.py`, `proxy.py` (Range на локальной mp4-фикстуре), `hls.py` + `tests/test_hls_rewrite.py`, `GET /episodes/{id}/stream` | `curl -r 0-1023` даёт 206 + корректный `Content-Range`; `curl /stream/{ctx}/p.m3u8` — все URI переписаны на `/api/v1/stream/…` |
| **7** | Экран **05-player**: `useHlsPlayer`, `StreamSourceTable`, `useSaveProgress`, `NextUpPanel`, `lookup`-резолвер | Серия реально играет через прокси; перемотка работает; закрытие вкладки сохраняет позицию (`PUT /progress` в Network) |
| **8** | Экран **02-import** целиком: Stepper, `LinkInputCard`, `DetectedTitleCard`, `AlternativesCard`, `ProgressCard`, `LogConsole`, `ImportEpisodesTable`, `SummaryBar`; гостевой путь + `claim` | Гость вставляет ссылку на лендинге → шаги 1–3 → «Подтвердить» → логин → импорт применён |
| **9** | Экраны **04-anime** и **03-catalog**: `catalog_service`, `facets_service` + `facets_rebuild`, `StatStrip`, `SourceTable`, `EpisodeRow`, фильтры↔URL | Каталог с фасетами и пагинацией; страница аниме с метриками и таблицей источников |
| **10** | Экраны **06-lists** и **07-myhome**: `list_service`, `progress_service`, `/me/home`, `ContinueCard/Hero`, `WatchlistTable`, `/history` | «Продолжить · Серия 12» ведёт в плеер на нужную секунду; смена статуса мгновенно переносит строку между табами |
| **11** | Расписание: `schedule_service`, `schedule.refresh`, `CountdownTimer` (от `server_time`), `/schedule`, «Вышло, пока вас не было» | Таймер тикает без дрейфа; неделя ПН–ВС с подсветкой «сегодня» |
| **12** | Адаптеры **shikimori** (cookie-jar DDoS-Guard) + **jikan**, `generic/*`, `profile_runner` + **14 yaml-профилей**, `source.resync`, флаш health | Импорт с jut.su даёт список серий (cp1251 читается); animego за Cloudflare даёт понятную карточку 403 с «Повторить/Убрать источник» |
| **13** | Субтитры (`episode_source_tracks`, SRT→VTT, `SubtitleMenu`), `AudioTrackMenu`, `/img`-прокси постеров, страницы футера (`/sources`, `/status`, `/about`, `/legal/*`) | Кнопка `captions` переключает RU-сабы; ноль 404 в футере |
| **14** | Полировка: скелетоны всех экранов, пустые/ошибочные состояния, адаптив 1280/1024/768, a11y-проход, README с правовым разделом и таблицей трафика, скриншот-диф против `design/0N-*.html` в 1440px | Каждый экран сверен со своим html-экспортом по слоям `data-pencil-name` |

---

## 9. Проверка end-to-end

**Сборка и старт**
```bash
cd animehub
cp .env.example .env && docker compose up -d --build
docker compose ps                                   # healthy
docker compose port app 8000                        # ЕДИНСТВЕННАЯ строка вывода
docker compose exec app sh -c 'netstat -tlnp 2>/dev/null | wc -l'
curl -fsS localhost:8080/healthz && curl -fsS localhost:8080/readyz
curl -sI localhost:8080/ | grep -i content-security-policy   # worker-src blob: и style-src 'unsafe-inline' присутствуют
```

**Auth + CSRF + лимиты**
```bash
curl -c j -s localhost:8080/api/v1/auth/csrf -o /dev/null
CSRF=$(grep ah_csrf j | awk '{print $7}')
curl -c j -b j -s -X POST localhost:8080/api/v1/auth/register \
  -H "Content-Type: application/json" -H "X-CSRF-Token: $CSRF" -H "Origin: http://localhost:8080" \
  -d '{"username":"igor","password":"correct-horse-battery"}' | jq
curl -b j -s localhost:8080/api/v1/auth/me | jq .username        # igor
# CSRF обязателен:
curl -b j -s -o /dev/null -w '%{http_code}\n' -X POST localhost:8080/api/v1/auth/logout   # 403
# Origin с чужого сайта:
curl -b j -s -o /dev/null -w '%{http_code}\n' -X POST localhost:8080/api/v1/auth/logout \
  -H "X-CSRF-Token: $CSRF" -H "Origin: https://evil.com"                                   # 403
# Лок аккаунта:
for i in $(seq 1 11); do curl -s -o /dev/null -w '%{http_code} ' -X POST localhost:8080/api/v1/auth/login \
  -H "Content-Type: application/json" -H "Origin: http://localhost:8080" \
  -d '{"username":"igor","password":"wrong"}'; done; echo                                  # ... 429/423
```

**SSRF (обязателен, до релиза)**
```bash
docker compose exec app pytest tests/test_ssrf.py -q
for u in http://127.0.0.1/ http://169.254.169.254/latest/meta-data/ http://0177.0.0.1/ \
         http://2130706433/ http://[::1]/ http://127.0.0.1.nip.io/ http://metadata.google.internal/ \
         http://user:pass@127.0.0.1/ http://evil.com:6379/ file:///etc/passwd; do
  curl -b j -s -o /dev/null -w "$u → %{http_code}\n" -X POST localhost:8080/api/v1/import/detect \
    -H "Content-Type: application/json" -H "X-CSRF-Token: $CSRF" -H "Origin: http://localhost:8080" \
    -d "{\"url\":\"$u\"}"; done          # ВСЕ 400 blocked_*, ни одного 200/504
```

**Импорт (сквозной, реальный источник)**
```bash
PID=$(curl -b j -s -X POST localhost:8080/api/v1/import/jobs \
  -H "Content-Type: application/json" -H "X-CSRF-Token: $CSRF" -H "Origin: http://localhost:8080" \
  -d '{"url":"https://anilibria.top/anime/releases/release/sousou-no-frieren"}' | jq -r .public_id)
watch -n1 "curl -b j -s localhost:8080/api/v1/import/jobs/$PID?after_seq=0 | jq '{status,progress_pct,found_count,duplicate_count,error_count}'"
curl -b j -s "localhost:8080/api/v1/import/jobs/$PID/episodes?filter=new" | jq '.items|length'
curl -b j -s -X POST localhost:8080/api/v1/import/jobs/$PID/confirm \
  -H "Content-Type: application/json" -H "X-CSRF-Token: $CSRF" -H "Origin: http://localhost:8080" \
  -d '{"add_to_list":"watching"}' | jq
```
Повторный импорт той же ссылки обязан дать `duplicate_count == episodes_total`, `will_add == 0` и **не создать вторых строк** в `episode_sources`:
```bash
docker compose exec app sqlite3 /data/animehub.db \
  "select e.number, count(es.id) from episodes e join episode_sources es on es.episode_id=e.id group by 1 having count(es.id)>1;"   # пусто
```

**Плеер и прокси**
```bash
EP=$(curl -b j -s "localhost:8080/api/v1/anime/1/episodes/lookup?season=1&number=1" | jq -r .id)
S=$(curl -b j -s "localhost:8080/api/v1/episodes/$EP/stream")
URL=$(echo "$S" | jq -r .playback_url)
curl -b j -s "localhost:8080$URL" | head -20              # все URI начинаются с /api/v1/stream/
SEG=$(curl -b j -s "localhost:8080$URL" | grep -m1 '^/api')
curl -b j -s -o /dev/null -D- -r 0-1023 "localhost:8080$SEG" | grep -Ei 'HTTP/|content-range|accept-ranges'  # 206
# Токен без подписи / из-под другого пользователя:
curl -s -o /dev/null -w '%{http_code}\n' "localhost:8080${SEG%?}X"    # 403
```
Браузерный сценарий: открыть `/watch/1/s1/e1` → серия играет → перемотать → сменить озвучку в `AudioTrackMenu` → позиция сохранена → закрыть вкладку → вернуться на `/` → «Продолжить · Серия 1» показывает ту же секунду.

**Дизайн-сверка.** Для каждого экрана: открыть `design/0N-*.html` и соответствующий маршрут в окне 1440px, сравнить по слоям (`python3 .../tree.py design/04-anime.html` даёт дерево с именами и размерами).

---

## 10. Что сознательно НЕ делаем в первой версии

| Не делаем | Почему |
|---|---|
| **SSE для лога импорта** | polling `?after_seq=` даёт то же самое, без event_bus, heartbeat, лимитов соединений, двойного реконнекта и рисков буферизации. Возвращается в P2 поверх готовой `import_job_events` |
| **Kodik / VK / aniboom / sibnet резолверы** | `kodik.info`, `kodik.cc`, `aniqit.com` — NXDOMAIN на уровне TLD-серверов; ~300 строк реверса обфускации в пустоту. Kodik ротирует балансеры быстрее, чем выходит релиз |
| **Headless-сайдкар `resolver-js`** | +1.5 ГБ образа, дырка в SSRF-guard и противоречие собственному обоснованию «второй контейнер». Cloudflare-сайты честно отдают карточку 403 с «Повторить/Убрать источник» — этот путь нарисован в дизайне |
| **`WriteGate` / два движка / `BEGIN IMMEDIATE` под asyncio.Lock** | Недостижим из sync-роутов; WAL + `busy_timeout` + retry дают ту же сериализацию. Реальная нагрузка ~0.5 write/s |
| **Pepper поверх argon2** | `K_PEPPER` из `SECRET_KEY` лежит рядом с БД → защита нулевая, а потеря файла = невосстановимая потеря всех паролей (email для сброса нет по требованию) |
| **Таблица `login_attempts`** | Тройной анти-брутфорс. Остаются `users.failed_login_count/locked_until` + in-memory bucket по IP |
| **Активный `mirror.probe` каждые 6 ч** | Простукивание чужих CDN = бан IP ради колонки «98 % · 42 мс». Цифры берутся из фактического проксирования; до первых данных в UI «—» |
| **`user_activity`, `user_reminders`, `user_source_prefs`, `plan_badge`-подсистема, `users.role`, `/metrics`, UI «Активные сессии»** | Нет экранов в дизайне; «Напомнить о выходе» реализуется как `user_anime_list.notify_new_episodes` — тайтл поднимается в «Вышло, пока вас не было». Центра уведомлений в дизайне нет |
| **Ночные `VACUUM INTO`, `integrity_check`, `fts optimize`, `reconcile_counters`** | БД 12k строк / ~30 МБ. Одна строка в README: `docker compose exec app sqlite3 /data/animehub.db ".backup /data/backup.db"` |
| **FTS5 external-content + триггеры, `title_trigram`** | Batch-миграции Alembic пересоздают таблицу → shadow-таблицы FTS ссылаются на мёртвые rowid, поиск молча ломается. Обычная FTS5 + rapidfuzz по top-50 достаточно |
| **Контекстные фасеты каталога** | 6+ COUNT с join на каждый рендер — самый тяжёлый запрос приложения, и он не совпадает с макетом (в дизайне суммы глобальные) |
| **Светлая тема** | В экспорте её нет; сборка «из переменных» гарантирует переделку (оверлеи, скримы, градиенты панелей не инвертируются). Токены остаются двухтемными в CSS |
| **`/dl` (кнопка «Скачать»)** | `DOWNLOAD_ENABLED=0` по умолчанию; кнопка **рендерится disabled с тултипом**, а не прячется (макет не ломается). Включение — P2 с одноразовым токеном и лимитом 1 параллельно |
| **DASH (`.mpd`)** | Помечается `unsupported`, зеркало деградирует на mp4/HLS |
| **`ASS`-субтитры** | Браузер не рендерит; трек помечается `is_supported=0`, кнопка disabled. SRT/VTT работают |
| **Эмуляция Range отбрасыванием байт** | Скрывает поломку: при отсутствии `Accept-Ranges` зеркало честно помечается `no_seek`, UI отключает перемотку |
| **`/sources` как приватная «панель управления источниками»** | Такого экрана в дизайне нет. `/sources` — публичная страница из футера («Все источники»), управление источниками живёт в таблице на 04-anime и панели на 06-lists |
| **Редактор профиля, `PATCH /auth/me {display_name}`** | Экрана нет; `display_name = username`, `avatar_initials` = первые 2 символа |
| **Обещание «ссылка с ЛЮБОГО ресурса»** | Физически невыполнимо. README и `/sources` честно показывают `support_level`: ~1 сайт с видео (AniLibria), 3 API с метаданными, 14 профилей со списками серий, остальное — «сайт не поддерживается» либо «сайт закрыл доступ». Дизайн 02-import этот сценарий уже закладывает |