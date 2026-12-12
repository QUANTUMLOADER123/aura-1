# Навыки разработчика: фронтенд

Категория: разработка · HTML, CSS, React, доступность

## HTML: семантика и доступность

```html
<header>
  <nav aria-label="Основное меню">
    <ul><li><a href="/" aria-current="page">Главная</a></li></ul>
  </nav>
</header>
<main>
  <h1>Заголовок страницы</h1>
  <form>
    <label for="email">Email</label>
    <input id="email" type="email" required autocomplete="email">
    <button type="submit">Отправить</button>
  </form>
</main>
```

Доступность (a11y) — обязательный минимум:
- один `<h1>`, иерархия заголовков без пропусков;
- все интерактивные элементы фокусируемы с клавиатуры;
- `alt` у изображений (пустой `alt=""` для декоративных);
- контраст текста ≥ 4.5:1 (обычный), 3:1 (крупный);
- `label` связан с полем (`for`/`id` или вложение);
- `aria-*` только когда нативного решения нет;
- не убирай `outline` без замены.

## CSS: современный подход

```css
:root {
  --color-primary: #6c8cff;
  --space-2: 0.5rem;
  --radius: 8px;
  --text-base: clamp(0.95rem, 0.9rem + 0.25vw, 1.05rem);
}

.card {
  display: grid;
  gap: var(--space-2);
  padding: var(--space-2);
  border-radius: var(--radius);
  background: color-mix(in srgb, var(--color-primary) 8%, white);
}

/* контейнерные запросы вместо media */
.sidebar { container-type: inline-size; }
@container (min-width: 400px) {
  .sidebar__item { display: flex; }
}
```

Правила:
- mobile-first: базовые стили для мобильного, `min-width` для расширений;
- `rem` для шрифтов/отступов, `px` для границ;
- flex — для одного измерения, grid — для двух;
- не фиксируй высоту текстовых блоков (ломается при переводе/зуме);
- `prefers-reduced-motion` — отключай анимации.

## React: идиомы

```tsx
import { useMemo, useState, useEffect } from "react";

interface Props { items: string[]; onSelect: (s: string) => void }

export function List({ items, onSelect }: Props) {
  const [query, setQuery] = useState("");
  const filtered = useMemo(
    () => items.filter(i => i.toLowerCase().includes(query.toLowerCase())),
    [items, query]
  );

  return (
    <div>
      <input value={query} onChange={e => setQuery(e.target.value)}
             aria-label="Поиск" />
      <ul>
        {filtered.map(item => (
          <li key={item}>
            <button onClick={() => onSelect(item)}>{item}</button>
          </li>
        ))}
      </ul>
    </div>
  );
}
```

Правила:
- **состояние** — минимальное; производные данные вычисляй (`useMemo`), не храни;
- `useEffect` — для синхронизации с внешним миром, не для цепочки вычислений;
- ключи в списках — стабильные id, не индекс;
- не мутируй состояние — создавай новые объекты;
- поднимай состояние только до общего родителя, не глобально;
- мемоизация — только по профилю, не «на всякий случай».

## Формы и валидация

```tsx
import { useForm } from "react-hook-form";

const { register, handleSubmit, formState: { errors } } = useForm<FormData>();

<form onSubmit={handleSubmit(onSubmit)}>
  <input {...register("email", {
    required: "обязательно",
    pattern: { value: /\S+@\S+\.\S+/, message: "неверный email" },
  })} />
  {errors.email && <span role="alert">{errors.email.message}</span>}
</form>
```

Валидация: клиент — для UX, сервер — для безопасности. Всегда оба.

## Запросы данных

```tsx
// TanStack Query: кэш, ретраи, инвалидация
const { data, isLoading, error } = useQuery({
  queryKey: ["users"],
  queryFn: () => fetch("/api/users").then(r => r.json()),
  staleTime: 60_000,
  retry: 2,
});

const mutation = useMutation({
  mutationFn: postUser,
  onSuccess: () => queryClient.invalidateQueries({ queryKey: ["users"] }),
});
```

Не пиши свой кэш-слой вручную: гонки, инвалидация и ретраи — решённая проблема.

## Производительность

1. **Измеряй** Lighthouse/WebPageTest, а не гадай.
2. Код-сплиттинг: `React.lazy`, динамические `import()`.
3. Изображения: `loading="lazy"`, `srcset`, WebP/AVIF.
4. Шрифты: `font-display: swap`, подмножество нужных глифов.
5. Не ререндери лишнее (React DevTools Profiler).
6. Метрики: LCP < 2.5s, CLS < 0.1, INP < 200ms.

## Тестирование фронтенда

| Уровень | Инструмент | Что |
|---|---|---|
| юнит | vitest / jest | утилиты, хуки |
| компонент | Testing Library | по роли/тексту, как пользователь |
| E2E | Playwright / Cypress | критические сценарии |
| визуальный | Storybook + Chromatic | регрессии вёрстки |

```tsx
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

test("выбирает элемент", async () => {
  const onSelect = vi.fn();
  render(<List items={["a", "b"]} onSelect={onSelect} />);
  await userEvent.click(screen.getByRole("button", { name: "b" }));
  expect(onSelect).toHaveBeenCalledWith("b");
});
```

Тестируй **поведение** (что видит и делает пользователь), а не внутренности.

## Тёмная тема и токены

```css
:root {
  --bg: #ffffff; --text: #111827;
}
[data-theme="dark"] {
  --bg: #0b1020; --text: #e5e7eb;
}
body { background: var(--bg); color: var(--text); }
```

Переключай `data-theme` на `<html>`, сохраняй выбор в localStorage,
учитывай `prefers-color-scheme`.
