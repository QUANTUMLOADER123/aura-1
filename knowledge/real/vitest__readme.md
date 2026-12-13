# Vitest: тесты Vite

Источник: https://github.com/vitest-dev/vitest (официальный README проекта)

<a href="https://vitest.dev" target="_blank" rel="noopener noreferrer">
    
      <source media="(prefers-color-scheme: dark)" srcset="https://vitest.dev/vitest-light.svg">
      <source media="(prefers-color-scheme: light)" srcset="https://vitest.dev/vitest-dark.svg">
      
    </picture>
  </a>
  
  
  

<h1 align="center">
Vitest
</h1>

Next generation testing framework powered by Vite.

  <a href="https://npmx.dev/package/vitest"></a>

<a href="https://chat.vitest.dev"><b>Get involved!</b></a>

 <a href="https://vitest.dev">Documentation</a> | <a href="https://vitest.dev/guide/">Getting Started</a> | <a href="https://vitest.dev/guide/#examples">Examples</a> | <a href="https://vitest.dev/guide/why">Why Vitest?</a>

<a href="https://cn.vitest.dev">中文文档</a>

<h4 align="center">

</h4>

## Features

- Vite's config, transformers, resolvers, and plugins. Use the same setup from your app!
- Jest Snapshot
- Chai built-in for assertions, with Jest expect compatible APIs
- Smart & instant watch mode, like HMR for tests!
- Native code coverage via `v8` or `istanbul`.
- Jest-compatible mocking, stubbing, and spies.
- Seeded tests with reproducible random inputs and shrinking of failed inputs
- JSDOM and happy-dom for DOM and browser API mocking
- Browser Mode for running component tests in the browser
- Components testing (Vue, React, Svelte, [Lit](./examples/lit), Marko)
- Benchmarking support with Tinybench
- Projects support
- expect-type for type-level testing
- ESM first, top level await
- Out-of-box TypeScript / JSX support
- Filtering, timeouts, concurrent for suite and tests
- Sharding support
- Reporting Uncaught Errors
- Run your tests in the browser natively

> Vitest requires Vite >=v6.4.0 and Node >=v22.12.0

```ts
import { assert, describe, expect, it } from 'vitest'

describe('suite name', () => {
  it('foo', () => {
    expect(1 + 1).toEqual(2)
    expect(true).to.be.true
  })

  it('bar', () => {
    assert.equal(Math.sqrt(4), 2)
  })

  it('snapshot', () => {
    expect({ foo: 'bar' }).toMatchSnapshot()
  })
})
```

```bash
$ npx vitest
```

## Sponsors

  <a href="https://cdn.jsdelivr.net/gh/sheremet-va/static/vitest/sponsors.svg">
    
  </a>

## Credits

Thanks to:

- The Jest team and community for creating a delightful testing API
- @lukeed for the work on uvu where we are inspired a lot from.
- @pi0 for the idea and implementation of using Vite to transform and bundle the server code.
- The Vite team for brainstorming the initial idea.
- @patak-dev for the awesome package name!

## Contribution

See Contributing Guide.

## License

[MIT](./LICENSE) License © 2021-Present VoidZero Inc. and Vitest contributors