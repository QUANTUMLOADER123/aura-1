# TypeScript

Категория: разработка · TypeScript, типы, качество кода

## Зачем типы
TypeScript ловит ошибки на этапе компиляции, служит документацией и даёт автодополнение. Строгий режим (`strict: true`) — обязателен, иначе теряется половина пользы.

## Основы
- `interface` — для объектов/контрактов, `type` — для union/кортежей/маппинга.
- Union: `type Status = "idle" | "loading" | "error"`.
- Generics: `function first<T>(arr: T[]): T | undefined`.
- `readonly` для неизменяемых данных, `as const` для литералов.
- `unknown` вместо `any` на границах данных (безопасно, требует сужения).
- `never` — невозможно; `void` — нет возвращаемого значения.

## Сужение типов (narrowing)
`typeof`, `instanceof`, проверка на `null/undefined`, discriminated unions (общий литеральный дискриминатор `kind`/`type`), пользовательские type guards `x is Foo`. Это основа типобезопасного кода.

## Типы функций
`(a: number, b?: string) => void`; перегрузки (`overloads`) для разных наборов аргументов; `Parameters<T>`, `ReturnType<T>`, `Awaited<T>` для извлечения типов.

## Utility types
`Partial<T>` (все поля опциональны), `Required<T>`, `Pick<T, K>`, `Omit<T, K>`, `Record<K, V>`, `Exclude`, `Extract`, `NonNullable`, `Readonly<T>`.

## Утилиты в React
Типизация props (`type Props = {...}`), `React.FC` не обязателен; типы событий (`React.ChangeEvent<HTMLInputElement>`); дженерик-хуки; `children: React.ReactNode`.

## Границы данных
Данные из API — `unknown`, затем валидация схемой (zod, valibot) и вывод типа через `z.infer`. Никогда не доверяй `any` на границе.

## Конфигурация
`strict`, `noUncheckedIndexedAccess` (доступ к индексу может быть undefined), `noImplicitOverride`, `verbatimModuleSyntax`, `moduleResolution: bundler`. `tsc --noEmit` в CI.

## Ошибки TS
- `any` для «чтобы собралось».
- `as Foo` как утверждение без проверки.
- Нестрогий tsconfig.
- Тип-обёртка над всем файлом.
- Игнорирование ошибок комментарием `@ts-ignore` (используй `@ts-expect-error` с причиной).
