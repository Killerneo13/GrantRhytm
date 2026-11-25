# 9. Frontend на React

!!! info "Зачем это нужно"
    Frontend — то, что видит ученик. Он не хранит данные и не принимает решений: всё берёт из API и показывает. В этой главе — как устроены страницы, компоненты, загрузка данных, состояние плеера и дизайн-система.

## 9.1 Стек и запуск

| Библиотека | Зачем |
|---|---|
| React 18 + TypeScript | компоненты и строгие типы (ошибки находятся при сборке, а не у ученика) |
| Vite | dev-сервер с мгновенной перезагрузкой и сборка в `frontend/dist` |
| React Router 6 | адреса страниц (`/dashboard`, `/questions/:id` …) |
| TanStack Query | запросы к API, кэш, повторная загрузка, состояния загрузки/ошибки |
| Zustand | маленькие глобальные хранилища: сеанс, уведомления, состояние плеера теста |
| Tailwind CSS | стили утилитами; все цвета — CSS-переменные дизайн-системы |
| Recharts | графики (точность по доменам, отчёт теста) |
| DOMPurify + KaTeX | безопасный HTML вопросов и формулы |
| react-markdown (+ remark-gfm, remark-math, rehype-katex) | уроки в Markdown с таблицами и формулами |
| @fontsource | шрифты Inter, Inter Tight, Fraunces лежат локально — без CDN |

```bash
cd frontend
```

```bash
npm install
```

```bash
npm run dev
```

Vite запускается на `http://localhost:5173` и проксирует `/api` на FastAPI (`vite.config.ts`). Для браузера сайт и API живут на одном адресе, поэтому cookie и CORS работают без дополнительных настроек.

## 9.2 Структура `frontend/src`

```
src/
├── main.tsx              точка входа: QueryClient, Router, восстановление сеанса
├── app/                  brand.ts (название/слоган), router.tsx (все маршруты), queryClient.ts
├── api/                  client.ts (fetch + токены + refresh), types.ts (типы ответов API)
├── styles/               tokens.css (дизайн-токены), index.css (база, шрифты, компоненты)
├── components/
│   ├── ui/               дизайн-система: Button, Card, Pill, Badge, Input, Select, Checkbox, Tabs,
│   │                     Modal, Drawer, Tooltip, ProgressRing, ProgressBar, Skeleton, EmptyState,
│   │                     Toast, DataTable, Pagination
│   ├── layout/           PublicLayout (шапка+футер), AppLayout (сайдбар), Logo
│   ├── player/           плеер вопросов (фаза 4)
│   └── HtmlContent.tsx   DOMPurify + KaTeX
├── features/             логика по разделам: auth (сеанс, охрана маршрутов), dashboard (виджеты) …
├── pages/                страницы — по одной на маршрут
└── lib/                  мелкие помощники: cn, format, useMediaQuery
```

## 9.3 Маршруты

| Путь | Страница | Доступ |
|---|---|---|
| `/` | лендинг | все |
| `/login`, `/register` | вход, регистрация в 3 шага | только гости (`GuestOnly`) |
| `/dashboard` | дашборд | вошедшие (`RequireAuth`) |
| `/questions` | Question Bank: фильтры, поиск, таблица, «Start practice» | вошедшие |
| `/questions/:id` | один вопрос в плеере, Prev/Next внутри выборки | вошедшие, без сайдбара |
| `/practice/:id` | плеер сессии практики | вошедшие, без сайдбара |
| `/practice/:id/results` | итоги сессии, разбор, «Retry incorrect» | вошедшие |
| `/mistakes` | журнал ошибок, «Retry all» | вошедшие |
| `/vocab` | сетка 6 списков с прогрессом, нечёткий поиск слов | вошедшие |
| `/vocab/:slug` | список: вкладки Words (таблица RU/KZ), Flashcards, Quiz | вошедшие |
| `/vocab/review` | все слова «к повторению» флеш-картами | вошедшие |
| `/tests` | список тестов, инструкция перед стартом, история попыток | вошедшие |
| `/tests/:attemptId` | плеер пробного теста: модули, «Check your work», перерыв | вошедшие, без сайдбара |
| `/tests/:attemptId/report` | отчёт: баллы, модули, домены (Recharts), разбор | вошедшие |
| `/tools`, `/tools/score-calculator` | инструменты, калькулятор баллов | вошедшие |
| `/tools/study-plan` | учебный план: дневные нормы, фокус-навыки, недели | вошедшие |
| `/lessons`, `/lessons/:slug` | уроки: 01 See the idea → 02 Try it → 03 Understand why | вошедшие |
| `/leaderboard` | недельный рейтинг, текущий пользователь выделен | вошедшие |
| `/profile` | цель, дата SAT, часовой пояс, смена пароля | вошедшие |
| `/admin`, `/admin/questions`, `/admin/questions/:id`, `/admin/import`, `/admin/users` | админка | `RequireAdmin` | Тяжёлые страницы загружаются лениво (`lazy(() => import(...))`): первая загрузка лендинга не тянет код графиков дашборда.

Охрана маршрутов (`features/auth/guards.tsx`): `RequireAuth` показывает спиннер, пока сеанс восстанавливается, и перенаправляет гостя на `/login`, запоминая, куда он шёл (`state.from`). `RequireAdmin` пускает только `role === "admin"`. Это удобство для интерфейса, а настоящая защита — на сервере (зависимости FastAPI).

## 9.4 Сеанс и запросы к API

`api/client.ts` — единственное место, где вызывается `fetch`:

```ts
let accessToken: string | null = null;           // только в памяти

export async function api<T>(path: string, options: RequestOptions = {}, retried = false): Promise<T> {
  ...
  if (auth && accessToken) headers.Authorization = `Bearer ${accessToken}`;
  const response = await fetch(`${API_BASE}${path}${buildQuery(query)}`, { method, headers, body, credentials: "include" });

  if (response.status === 401 && auth && !retried && !path.startsWith("/auth/")) {
    const refreshed = await refreshAccessToken();   // POST /auth/refresh по httpOnly-cookie
    if (refreshed) return api<T>(path, options, true);
    onAuthLost();                                     // сеанс потерян → на страницу входа
  }
  if (!response.ok) throw await parseError(response); // ApiError с code/message/details
  ...
}
```

- Access-токен не хранится в `localStorage`: вредный скрипт на странице не сможет его забрать надолго.
- Когда токен истекает (30 минут), клиент сам получает новый через refresh-cookie и повторяет запрос — ученик ничего не замечает.
- `refreshAccessToken` — «один на всех»: если 401 пришло сразу трём запросам, refresh отправляется один раз.
- После перезагрузки страницы токена в памяти нет. `useAuth.bootstrap()` (`features/auth/authStore.ts`) вызывает `/auth/refresh` и восстанавливает сеанс. Чтобы не делать этот запрос у каждого гостя, в `localStorage` хранится несекретный флаг `qadam.session = "1"` — «в этом браузере был вход».

**TanStack Query** управляет данными страниц:

```tsx
const { data: d, isLoading, isError, error, refetch } = useQuery({
  queryKey: ["dashboard"],
  queryFn: () => api<DashboardData>("/stats/dashboard"),
});
if (isLoading) return <DashboardSkeleton />;
if (isError || !d) return <ErrorState message={errorMessage(error)} onRetry={() => refetch()} />;
```

- `queryKey` — ключ кэша: при возврате на дашборд данные показываются мгновенно из кэша и тихо обновляются.
- Каждая страница обрабатывает три состояния: загрузка (скелетоны), ошибка (`ErrorState` с кнопкой «Try again»), пусто (`EmptyState`).
- Изменения (вход, ответ на вопрос) — через `useMutation`; после успеха нужные ключи кэша инвалидируются.

## 9.5 Дизайн-система

Все цвета — CSS-переменные в `src/styles/tokens.css`, Tailwind ссылается на них (`tailwind.config.js`):

```js
colors: {
  bg: "var(--bg)", ink: "var(--ink)", primary: { DEFAULT: "var(--primary)", dark: "var(--primary-dark)", soft: "var(--primary-soft)" },
  ...
}
```

Поэтому цвет меняется в одном месте, а в разметке пишется смысл: `bg-primary-soft text-primary`.

| Элемент | Как сделан |
|---|---|
| Заголовки | Inter Tight 800, `letter-spacing: -0.04em`, `line-height: 1.02`, H1 до 72px (`clamp`) |
| Eyebrow | класс `.eyebrow`: 12px, UPPERCASE, `letter-spacing: 0.14em`, вес 600 |
| Карточка-акцент | `.card-accent`: обводка 1.5px ink и тень `8px 8px 0 #C9D8F7` |
| Главная кнопка | `Button variant="primary" arrow`: синяя пилюля, `border-bottom: 4px` primary-dark, при нажатии `translate-y-[2px]`, стрелка «→» |
| Вторичная / акцентная | контурная пилюля ink / зелёная пилюля со стрелкой «↗» |
| Бейджи сложности | `DifficultyBadge`: Easy зелёный, Medium жёлтый, Hard красный |
| Пилюли статуса | `Pill dot` → «● Due today» |
| Callout | `.callout` и `blockquote` в уроках: olive-soft фон, olive-line обводка, глиф ✦ |
| Глиф `Aa` | шрифт Fraunces (`font-serif`) |

Доступность: видимый focus-ring (`:focus-visible` из токена `--focus-ring`), роли `tablist`/`radiogroup`/`dialog`/`progressbar`, подписи `aria-label` у графиков, Escape закрывает модальные окна, вкладки переключаются стрелками, контраст текста — тёмный `--ink`/`--text` на светлом фоне. Анимации отключаются при `prefers-reduced-motion`.

Адаптивность от 360px: сайдбар на телефоне превращается в `Drawer` по кнопке «Menu», сетки складываются в одну колонку, на графике доменов вместо длинных названий показываются коды (`INI`, `ALG`). Проверка: Playwright-скрипт снимает страницы на ширине 375px и ищет горизонтальную прокрутку.

## 9.6 Лендинг и регистрация

- Hero: заголовок «Your SAT score, one **step** at a time.» (слово *step* выделено синим), карточка-акцент «Start your plan» с пилюлями дат SAT (`GET /public/sat-dates`) — выбранная дата передаётся в `/register?sat_date=…`.
- Полоса живых цифр и 8 карточек тем — из `GET /public/overview` (число вопросов навыка, средняя точность всех учеников, число учеников).
- Регистрация — анкета из трёх шагов: дата SAT (пилюли + Other + Not sure), текущий и целевой балл (ползунки 400–1600, шаг 10), цель одним предложением + имя/email/пароль. Часовой пояс берётся из браузера (`Intl.DateTimeFormat().resolvedOptions().timeZone`).

## 9.7 Дашборд

Один запрос `GET /stats/dashboard` → 12 виджетов (`features/dashboard/widgets.tsx`): кольцо прогноза с отметкой цели (`ProgressRing`), обратный отсчёт, стрик, дневная цель, слова к повторению, XP и место за неделю, точность по доменам (Recharts `BarChart`), три слабых навыка с кнопкой «Practice now», тепловая карта 29 навыков (цвет по точности: < 50 % красный, 50–69 % жёлтый, ≥ 70 % зелёный), календарь активности за 12 недель, последние сессии.

## 9.8 Question Bank

- Все фильтры лежат в адресной строке (`?section=RW&skills=BOU&skills=TRA&difficulty=hard&status=incorrect&q=…&sort=…&page=2`). Функции `readFilters` / `filtersToQuery` (`features/questions/filters.ts`) переводят URL в запрос к API и обратно. Ссылкой можно поделиться, кнопка «назад» работает.
- Дерево «домены → навыки» строится из `GET /taxonomy` со счётчиками вопросов; галочка домена выбирает все его навыки.
- Поиск отправляется через 400 мс после последнего нажатия (debounce), чтобы не делать запрос на каждую букву.
- `placeholderData: keepPreviousData` — при смене страницы таблица не мигает скелетоном, а показывает старые данные до прихода новых.
- Клик по строке открывает `/questions/:id` **с теми же параметрами**: страница вопроса запрашивает `GET /questions/:id/neighbors` с этими фильтрами и получает соседей через `lag()/lead()` на сервере.
- «Start practice» — модальное окно: число вопросов, режим (Practice / Timed), лимит времени → `POST /practice-sessions` → переход в плеер. Ссылка `?practice=1` (кнопка «Practice now» на дашборде) открывает окно сразу.

## 9.9 Плеер

Плеер собран из компонентов `components/player/`:

| Компонент | Что делает |
|---|---|
| `PlayerShell` | экзаменационный каркас: белый фон, верхняя панель (раздел, таймер, Calculator, Reference sheet, выход) и нижняя («Question X of Y», Back/Next) |
| `QuestionView` | R&W: пассаж слева, вопрос справа, разделитель тянется мышью или стрелками (30–70 %); Math и телефон: одна колонка, пассаж сверху |
| `ChoiceList` | варианты A–D; режим «ABC» — зачёркивание вариантов (answer eliminator); после ответа — зелёный правильный и красный выбранный |
| `SprInput` | поле для SPR-ответа с подсказкой формата и превью через KaTeX (`3/4` → ¾) |
| `Highlighter.ts` | выделенный текст пассажа оборачивается в `<mark>`; клик по подсветке убирает её |
| `Timer` | обратный отсчёт по `remaining_sec`, **присланному сервером**; можно скрыть; последние 5 минут — красный |
| `Navigator` | сетка вопросов (отвечено / не отвечено / отмечено); она же — экран «Check your work» перед завершением |
| `Calculator` | Desmos через официальный API в плавающем перетаскиваемом окне; без `VITE_DESMOS_API_KEY` — desmos.com в новой вкладке |
| `ReferenceSheet` | формулы площадей, объёмов, теорема Пифагора, особые треугольники |

Горячие клавиши (`features/player/useHotkeys.ts`): A–D — выбор, Enter — проверить/далее, ←/→ — навигация. Хук не реагирует, когда фокус в поле ввода или открыто модальное окно.

Состояние интерфейса плеера — зачёркнутые варианты, отметки «Mark for review», скрытый таймер — в Zustand-хранилище `usePlayerUi` (`features/player/playerUiStore.ts`) с ключом `контекст:id вопроса`. Оно сохраняется в `sessionStorage` (middleware `persist`), поэтому переживает перезагрузку страницы. Ответы при этом хранит только сервер: после перезагрузки плеер получает их из `GET /practice-sessions/{id}`.

## 9.10 Словарь

- **Флеш-карты** (`features/vocab/Flashcards.tsx`): лицевая сторона — слово и часть речи, оборот (клик или пробел, CSS-анимация `rotateY(180deg)`) — определение, переводы RU и KZ, пример, синонимы. Кнопки Again/Hard/Good/Easy (клавиши 1–4) отправляют оценку в `POST /vocab/review`; сервер считает SM-2 и отвечает, через сколько дней слово вернётся. Колода начинается со слов «к повторению» и новых.
- **Квиз** (`features/vocab/Quiz.tsx`): «Which definition matches …» с четырьмя определениями из того же списка; ответ тоже уходит в SM-2 (верно = 4, неверно = 1).
- **Поиск** (`features/vocab/WordSearch.tsx`): запрос через 300 мс после ввода, бэкенд ищет триграммами, поэтому «ambigous» находит «ambiguous».

## 9.11 Плеер пробного теста и Zustand

Состояние теста хранится в Zustand-хранилище `useTestStore` (`features/tests/testStore.ts`):

| Поле | Что хранит |
|---|---|
| `current` | ответ `GET /test-attempts/{id}/current`: этап, модуль, вопросы, оставшееся время |
| `answers` | локальные ответы `{selected, spr, flagged}` по id вопроса |
| `index` | номер вопроса; `index = число вопросов` — экран «Check your work» |
| `saving`, `saveError` | индикатор автосохранения в нижней панели |

Действия: `load(current)` — принять состояние с сервера; `update(id, patch)` — изменить ответ и **сразу** сохранить (`PUT /answers`; для SPR — через 700 мс после последней клавиши); `goTo(i)` — перейти к вопросу, досылая потраченное время.

Почему Zustand, а не `useState`: состоянием пользуются верхняя панель (таймер), вопрос, нижняя панель, навигатор и экран проверки; хранилище даёт им общие данные без передачи props через пять уровней.

Восстановление после перезагрузки: ответы и флажки лежат на сервере (upsert в `question_attempts`), таймер считает сервер, а номер текущего вопроса хранится в `sessionStorage` по id модуля. Поэтому после F5 ученик оказывается на том же вопросе с тем же временем.

Сценарий: инструкция (`/tests`) → R&W M1 → «Check your work» (сетка: отвечено / не отвечено / отмечено) → подтверждение → R&W M2 (сервер выбрал вариант) → экран перерыва с обратным отсчётом и кнопкой «Skip break» → Math M1 → Math M2 → отчёт. Когда таймер доходит до нуля, модуль сдаётся автоматически.

## 9.12 Уроки и админка

- **Урок** (`pages/LessonPage.tsx`): шаг 01 — Markdown правила (`components/Markdown.tsx`: react-markdown + remark-gfm для таблиц + remark-math/rehype-katex для `$…$`; цитаты `>` оформлены как callout с ✦), шаг 02 — вопросы прямо на странице (`InlineQuestion` вызывает тот же `POST /questions/{id}/check`), шаг 03 — ловушки (`why_md`).
- **Редактор вопроса** (`pages/admin/AdminQuestionEdit.tsx`): каждое HTML-поле рядом с живым превью (`HtmlContent` — DOMPurify + KaTeX), варианты с выбором верного, история аудита из `question_audit`.
- **Импорт** (`pages/admin/AdminImport.tsx`): файл (+ необязательный YAML маппинга) отправляется как `FormData`; кнопка «Import» активна только после успешного dry-run; отчёт показывает привязку колонок, ошибки по строкам и превью 10 строк; ниже — журнал `import_jobs`.
- После входа `GuestOnly` отправляет пользователя туда, куда он шёл (`state.from`), иначе админа — в `/admin`, ученика — на дашборд.

## Проверь себя

??? question "0. Почему таймер на странице не может «обмануть» сервер?"
    Компонент `Timer` только показывает `remaining_sec`, который посчитал сервер от `started_at`. Если ученик изменит время на компьютере или в коде страницы, сервер всё равно отклонит ответ после лимита (`time_up`) и сам завершит сессию.

??? question "1. Почему access-токен хранится в памяти, а не в localStorage?"
    `localStorage` доступен любому JavaScript на странице: при XSS-уязвимости токен украдут и смогут использовать. Переменная в памяти исчезает при закрытии вкладки, а долгоживущий refresh-токен лежит в httpOnly-cookie, которую JavaScript не видит вообще.

??? question "2. Что происходит, когда access-токен истёк во время работы?"
    Сервер отвечает 401. `api()` вызывает `/auth/refresh` (браузер сам отправит cookie), получает новый токен и повторяет исходный запрос. Если refresh не удался — сеанс очищается и пользователь попадает на страницу входа.

??? question "3. Зачем TanStack Query, если можно вызвать fetch в useEffect?"
    TanStack Query даёт кэш по ключу, состояния `isLoading/isError`, повтор при сбое сети, отмену устаревших запросов и инвалидацию после изменений. Вручную это пришлось бы писать на каждой странице.

??? question "4. Где меняется основной цвет сайта?"
    В одном месте — переменная `--primary` в `src/styles/tokens.css`. Tailwind и все компоненты ссылаются на неё.
