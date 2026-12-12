# Производительность фронтенда

Категория: разработка · Web performance, Core Web Vitals

## Core Web Vitals
- LCP (Largest Contentful Paint) < 2.5 с — крупнейший элемент (hero-изображение/заголовок).
- INP (Interaction to Next Paint) < 200 мс — отклик на взаимодействие.
- CLS (Cumulative Layout Shift) < 0.1 — визуальная стабильность.

## LCP: ускоряем главное
- Preload главного изображения/шрифта (`<link rel="preload">`).
- Отдавай изображения в AVIF/WebP, правильный размер (`srcset`).
- Сервер: TTFB < 0.8 с — кэш, CDN, быстрый бэкенд.
- Не блокируй рендер JS/CSS (defer, async, инлайн критического CSS).
- Убери render-blocking шрифты: `font-display: swap`.

## CLS: убираем прыжки
- Указывай width/height (или aspect-ratio) для изображений/видео/iframe.
- Резервируй место под рекламу/динамику.
- Не вставляй контент над существующим.
- `font-display: optional` для стабильности.

## INP: отклик
- Минимум работы в обработчиках (тяжёлое — в Web Worker).
- Разбивай длинные задачи (`scheduler.yield`, `setTimeout`).
- Не блокируй main thread на 50+ мс.
- Оптимистичные обновления UI.

## Загрузка ресурсов
- Бандл: code splitting по роутам, tree shaking, избегай moment/lodash целиком.
- Изображения: lazy loading офскрин, `decoding="async"`, `fetchpriority="high"` для LCP.
- Шрифты: subset, WOFF2, preconnect к CDN.
- Кэш: hash-имена файлов + `Cache-Control: max-age=31536000, immutable` для статики.
- CDN + Brotli/gzip.
- HTTP/2+, `preconnect`/`dns-prefetch` к сторонним доменам.

## Рендеринг
- SSR/SSG для SEO и быстрого первого экрана.
- Streaming SSR и Suspense.
- Islands architecture для контентных сайтов.
- Избегай гидратации всего дерева, где можно.

## Измерение
- Lighthouse/PageSpeed Insights — аудит.
- WebPageTest — реальные условия сети/устройства.
- RUM (Sentry, Vercel Analytics) — реальные пользователи, p75/p95.
- Chrome DevTools Performance — профиль long tasks.

## Мобильные
Бюджет: < 200 КБ JS на первый экран (сжатый), < 1 МБ изображений. Тестируй на среднем Android с throttling 4G. Web Vitals на мобильных — худший case.

## Чек-лист
- [ ] LCP-элемент определён и предзагружен
- [ ] Изображения в AVIF/WebP с размерами
- [ ] JS разбит по роутам и ленив
- [ ] Нет render-blocking ресурсов
- [ ] Шрифты WOFF2 + swap
- [ ] Никаких layout shift
- [ ] Кэширование статики
- [ ] RUM или Lighthouse в CI
