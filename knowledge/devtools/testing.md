# Инструменты тестирования: каталог GitHub

Реальные данные GitHub API на момент сборки: 49 репозиториев. Звёзды отсортированы по популярности.

| Репозиторий | ★ | Язык | О чём |
|---|---:|---|---|
| `microsoft/playwright` | 102 375 | TypeScript | Playwright is a framework for Web Testing and Automation. It allows testing Chromium  Firefox and WebKit wi… |
| `cypress-io/cypress` | 51 058 | TypeScript | Fast  easy and reliable testing for anything that runs in a browser. |
| `jestjs/jest` | 45 457 | TypeScript | Delightful JavaScript Testing. |
| `jestjs/jest` | 45 457 | TypeScript | Delightful JavaScript Testing. |
| `mochajs/mocha` | 22 903 | JavaScript | ☕️ Classic  reliable  trusted test framework for Node.js and the browser |
| `jsdom/jsdom` | 21 773 | JavaScript | A JavaScript implementation of various web standards  for use with Node.js |
| `avajs/ava` | 20 822 | JavaScript | Node.js test runner that lets you develop with confidence 🚀 |
| `testing-library/react-testing-library` | 19 705 | JavaScript | 🐐 Simple and complete React DOM testing utilities that encourage good testing practices. |
| `testing-library/react-testing-library` | 19 705 | JavaScript | 🐐 Simple and complete React DOM testing utilities that encourage good testing practices. |
| `mswjs/msw` | 18 387 | TypeScript | The industry standard for API mocking in JavaScript. |
| `vitest-dev/vitest` | 17 658 | TypeScript | Next generation testing framework powered by Vite. |
| `microsoft/playwright-python` | 15 175 | Python | Python version of the Playwright testing and automation library. |
| `pytest-dev/pytest` | 14 947 | Python | The pytest framework makes it easy to write small tests  yet scales to support complex functional testing |
| `seleniumbase/SeleniumBase` | 13 319 | Python | APIs for browser automation  E2E testing  and evading bot-detection. Includes CDP Mode: A stealthy configur… |
| `karma-runner/karma` | 11 958 | JavaScript | Spectacular Test Runner for JavaScript |
| `sinonjs/sinon` | 9 748 | JavaScript | Test spies  stubs and mocks for JavaScript. |
| `HypothesisWorks/hypothesis` | 9 444 | Python | The property-based testing library for Python |
| `node-fetch/node-fetch` | 8 845 | JavaScript | A light-weight module that brings the Fetch API to Node.js |
| `testing-library/jest-dom` | 4 616 | JavaScript | :owl: Custom jest matchers to test the state of the DOM |
| `spulec/freezegun` | 4 538 | Python | Let your Python tests travel through time |
| `getsentry/responses` | 4 344 | Python | A utility for mocking out the Python Requests library. |
| `tox-dev/tox` | 3 989 | Python | Command line driven CI frontend and development task automation tool. |
| `stryker-mutator/stryker-js` | 3 502 | TypeScript | Mutation testing for JavaScript and friends |
| `coveragepy/coveragepy` | 3 439 | Python | The code coverage tool for Python |
| `testing-library/dom-testing-library` | 3 348 | JavaScript | 🐙 Simple and complete DOM testing utilities that encourage good testing practices. |
| `kevin1024/vcrpy` | 3 027 | Python | Automatically mock your HTTP interactions to simplify and speed up testing |
| `pytest-dev/pytest-cov` | 2 086 | Python | Coverage plugin for pytest. |
| `pytest-dev/pytest-mock` | 2 048 | Python | Thin-wrapper around the mock package for easier use with pytest |
| `pytest-dev/pytest-xdist` | 1 942 | Python | pytest plugin for distributed testing and loop-on-failures testing modes.  |
| `pytest-dev/pluggy` | 1 727 | Python | A minimalist production ready plugin system |
| `codecov/codecov-action` | 1 726 | Python | GitHub Action that uploads coverage to Codecov :open_umbrella:  |
| `pytest-dev/pytest-asyncio` | 1 673 | Python | Asyncio support for pytest |
| `boxed/mutmut` | 1 641 | Python | Mutation testing system |
| `pytest-dev/pytest-django` | 1 550 | Python | A Django plugin for pytest. |
| `pytest-dev/pytest-bdd` | 1 483 | Python | BDD library for the pytest runner |
| `ionelmc/pytest-benchmark` | 1 459 | Python | pytest fixture for benchmarking code |
| `nose-devs/nose` | 1 360 | Python | nose is nicer testing for python |
| `taverntesting/tavern` | 1 168 | Python | A command-line tool and Python library and Pytest plugin for automated testing of RESTful APIs  with a simp… |
| `testing-library/vue-testing-library` | 1 117 | JavaScript | 🦎 Simple and complete Vue.js testing utilities that encourage good testing practices. |
| `sinonjs/fake-timers` | 864 | JavaScript | Fake setTimeout and friends (collectively known as "timers"). Useful in your JavaScript tests. Extracted fr… |
| `pytest-dev/pytest-randomly` | 725 | Python | :game_die: Pytest plugin to randomly order tests and control random.seed |
| `taskipy/taskipy` | 724 | Python | the complementary task runner for python |
| `check-spelling/check-spelling` | 332 | Perl | Spelling checker action to check spelling in repositories / pull requests / commits |
| `pytest-dev/pytest-timeout` | 265 | Python | — |
| `pytest-dev/pytest-repeat` | 197 | Python | pytest plugin for repeating test execution |
| `getsentry/pytest-responses` | 95 | Python | py.test integration for responses |
| `pytest-dev/iniconfig` | 66 | Python | — |
| `python-trio/pytest-trio` | 61 | Python | Pytest plugin for trio |
| `pytest-dev/pytest-freezer` | 58 | Python | Pytest plugin providing a fixture interface for spulec/freezegun |

## Когда что брать

- **`pytest-dev/pytest`** — стандарт де-факто для Python; фикстуры, параметризация, плагины.
- **`hypothesisWorks/hypothesis`** — property-based тесты — находит краевые случаи, о которых не подумал.
- **`microsoft/playwright`** — E2E в браузере: автоожидания, несколько браузеров, трассировки.
- **`cypress-io/cypress`** — E2E с интерактивным режимом; удобно для фронтенда.
- **`vitest-dev/vitest`** — юнит-тесты Vite-проектов, совместим с API Jest, быстрый.
- **`testing-library/react-testing-library`** — тестируй поведение, как пользователь, а не реализацию.
- **`mswjs/msw`** — мок сети на уровне Service Worker — без правок кода приложения.
- **`tox-dev/tox`** — матрица версий Python × зависимостей в изолированных окружениях.
- **`boxed/mutmut`** — мутационное тестирование: проверяет, что тесты реально ловят баги.
