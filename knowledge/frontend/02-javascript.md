# JavaScript: современный стандарт

Категория: разработка · JavaScript, DOM, async

## Основы
let/const вместо var. Старайся к immutability: `const` для привязок, копирование через spread. Строгое равенство `===`. Falsy: `false, 0, -0, "", null, undefined, NaN`. `==` не используй.

## Массивы и объекты
- `map`, `filter`, `reduce`, `find`, `some`, `every`, `flatMap` — вместо циклов.
- Деструктуризация: `const { name, age = 18 } = user;`
- Spread: `{...obj1, ...obj2}`, `[...arr]`.
- `Object.entries/values/fromEntries`, `structuredClone` для глубокой копии.
- Optional chaining: `user?.address?.city`, nullish: `x ?? defaultValue`.

## Функции
Стрелочные функции — для колбэков и коротких операций; для методов объектов с `this` — обычные. Параметры по умолчанию. Rest/spread: `function f(...args)`. Cury — осторожно, только для пользы.

## Асинхронность
- Promise: `then/catch/finally`, `Promise.all` (параллельно, падает при первой ошибке), `allSettled` (ждёт все), `race` (первый завершившийся), `any` (первый успешный).
- `async/await` — читаемость; `try/catch` для ошибок.
- Не забывай `await` в цикле — последовательные запросы медленны; используй `Promise.all` для параллельности.
- AbortController для отмены fetch.
- Event loop: микротаски (promises) выполняются раньше макротасок (setTimeout).

## Fetch и сеть
`fetch` не бросает ошибку на 4xx/5xx — проверяй `res.ok`. Таймауты через AbortSignal.timeout. CORS, cookies (credentials), auth headers. JSON: `res.json()`, отправка — `JSON.stringify`.

## DOM
`querySelector(All)`, `createElement`, `append`, `textContent` (не innerHTML для пользовательских данных — XSS). Делегирование событий, `addEventListener` с опциями (passive для scroll/touch). classList, dataset, атрибуты. Виртуальный DOM/фреймворки — когда нужен.

## События
Всплытие/погружение, stopPropagation, preventDefault. Делегирование — обработчик на контейнере. Кастомные события `new CustomEvent`.

## Модули
ESM: `import/export`, `import.meta`, динамический `import()`. Один экспорт по умолчанию — для библиотек, именованные — для приложений.

## Ошибки
Не глотай ошибки пустыми catch. Добавляй контекст. Кастомные классы ошибок. Глобальные handler'ы как последняя линия. fallback UI.

## Стор и состояние
Локальное состояние → lifting state → контекст → store (Zustand/Pinia/Redux). Не клади всё в глобальный стор. Источник истины один.

## Производительность
- Дебаунс/троттлинг для scroll/resize/input.
- Осторожно с layout thrashing.
- Виртуализация длинных списков.
- `requestAnimationFrame` для анимаций.
- Мемоизация вычислений.

## Тесты
Vitest/Jest — юниты, Testing Library — компоненты, Playwright — e2e. Тестируй поведение, не реализацию.

## Ошибки JS
- `==`, `var`, глобальные переменные.
- Мутация массивов при map/forEach.
- Забытый await (Promise в переменной).
- `innerHTML` с пользовательским вводом.
- Отсутствие обработки ошибок сети.
- Тяжёлые вычисления в main thread.
