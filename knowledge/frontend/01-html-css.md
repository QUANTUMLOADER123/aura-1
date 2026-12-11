# HTML и CSS: база

Категория: разработка · HTML5, CSS3, современные возможности

## Семантический HTML
Используй элементы по смыслу: `header`, `nav`, `main`, `section`, `article`, `aside`, `footer`, `figure`, `button`, `a`. Это бесплатная доступность, SEO и читаемость кода.

Правила:
- `main` — один на страницу.
- `h1` — один (логическая иерархия, не размер).
- `button` — действие, `a` — переход. Ссылка не делает действие, кнопка не «ведёт».
- Формы: `label` с `for`, `fieldset`/`legend` для групп.
- Изображения: `alt` по смыслу, `loading="lazy"` для офскрин, `width/height` для CLS.

## Box model
`box-sizing: border-box` — обязательное правило: `*, *::before, *::after { box-sizing: border-box; }`. Тогда padding и border входят в ширину.

## Flexbox
Основной инструмент для одномерных раскладок:
- `display: flex; gap: 16px; align-items: center; justify-content: space-between;`
- `flex: 1` — растянуть, `flex-shrink: 0` — запретить сжатие.
- `min-width: 0` для обрезки длинного текста во flex-детях.
- `flex-wrap` для переноса.
- `margin-left: auto` — прижать элемент вправо.

## Grid
Двумерные раскладки:
- `display: grid; grid-template-columns: repeat(auto-fill, minmax(240px, 1fr)); gap: 16px;` — адаптивная карточная сетка без медиазапросов.
- `grid-template-areas` для страничных макетов.
- `subgrid` для выравнивания вложенных элементов.
- `minmax`, `1fr`, `auto-fill` vs `auto-fit`.

## Современный CSS
- Custom properties (переменные) с fallback: `var(--color, #000)`.
- `clamp(16px, 4vw, 24px)` — «жидкая» типографика.
- Container queries: `@container (min-width: 400px)` — адаптивность компонента от родителя, не вьюпорта.
- `:has()` — родительские селекторы.
- `:is()`, `:where()` — уменьшают специфичность.
- Logical properties: `margin-inline`, `padding-block`.
- `aspect-ratio`, `inset`, `gap`, `object-fit`.
- `color-mix(in oklch, red, blue)`.
- `@layer` — организация каскада.

## Селекторы и специфичность
- Специфичность: inline > id > class/attr/pseudo-class > element.
- Не воюй с каскадом `!important` — проектируй слои.
- BEM или utility-first (Tailwind) — главное, единый подход.

## Позиционирование
`static → relative → absolute → fixed → sticky`. Absolute позиционируется относительно ближайшего positioned-предка. `sticky` — для шапок/сайдбаров, требует `top` и прокручиваемого родителя с ограниченной высотой.

## Типографика в CSS
`font-family`, `font-size` (rem), `line-height` (безразмерное), `letter-spacing` (em), `text-wrap: balance` для заголовков, `text-wrap: pretty` для абзацев. Системный шрифт vs веб-шрифты: загружай с `font-display: swap`, `preload` критичных.

## Изображения
`<img>` с `srcset`/`sizes` и `<picture>` для art direction. Форматы: AVIF/WebP с fallback. SVG — для иконок/лого. Не используй изображения для текста.

## Респонсив
Mobile-first, `min-width` медиазапросы. Используй `clamp()`, `min()`, `max()`, `grid auto-fit`. Проверяй 320 px, 375, 768, 1024, 1440, 1920+.

## Доступность в CSS
`:focus-visible` вместо `:focus` где уместно, никогда не `outline: none` без альтернативы. Контраст, размер шрифта, `prefers-reduced-motion`, `prefers-color-scheme`.

## Производительность CSS
Критический CSS инлайн, остальное асинхронно. Удаляй мёртвый CSS. Будь осторожен с `*` селекторами и глубокими вложенностями. `content-visibility: auto` для длинных списков.

## Частые ошибки
- `div`-суп вместо семантики.
- `width: 100%` + `padding` без border-box.
- `position: absolute` для раскладки вместо flex/grid.
- `!important` как решение.
- Фиксированные высоты у текстовых блоков.
- `px` для шрифта вместо rem (ломает масштабирование).
- Забытый `alt`.
