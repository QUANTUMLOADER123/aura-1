# NestJS

Источник: https://github.com/nestjs/nest (официальный README проекта)

<a href="https://nestjs.com/" target="_blank"></a>

[circleci-image]: https://img.shields.io/circleci/build/github/nestjs/nest/master?token=abc123def456
[circleci-url]: https://circleci.com/gh/nestjs/nest

  A progressive <a href="https://nodejs.org" target="_blank">Node.js</a> framework for building efficient and scalable server-side applications, from a small API in one file to enterprise-grade systems.
    
<a href="https://www.npmjs.com/~nestjscore" target="_blank"></a>
<a href="https://github.com/nestjs/nest/blob/master/LICENSE" target="_blank"></a>
<a href="https://www.npmjs.com/~nestjscore" target="_blank"></a>
<a href="https://circleci.com/gh/nestjs/nest" target="_blank"></a>
<a href="https://discord.gg/G7Qnnhy" target="_blank"></a>
<a href="https://opencollective.com/nest#backer" target="_blank"></a>
<a href="https://opencollective.com/nest#sponsor" target="_blank"></a>
  <a href="https://paypal.me/kamilmysliwiec" target="_blank"></a>
    <a href="https://opencollective.com/nest#sponsor"  target="_blank"></a>
  <a href="https://twitter.com/nestframework" target="_blank"></a>

  <!--
  -->

## Description

Nest is a TypeScript framework for building backends on Node.js, from a small API in one file to an enterprise-grade system with many teams. It gives an application modules, dependency injection, and one place each for validation, authentication and error handling, so a project keeps its shape as it grows.

It runs on Express, Fastify or Node's own `node:http`, and its first-party packages cover most of what a backend needs, so you can start small and add them as you go.

On `node:http`, through the `NodeAdapter`, Nest handles about 3% fewer requests per second than plain Fastify and about 50% more than Express (benchmark).

## Quick start

```bash
npx @nestjs/cli new my-api
cd my-api
npm run start:dev
```

A coding agent or a script can create the project in the current folder with `npx @nestjs/cli new . --skip-git --package-manager npm`, which asks nothing when stdin isn't a terminal and adds an `AGENTS.md` for the agent to read.

Add `--minimal` to start from a single file. An application can be this small:

```typescript
import { Controller, Get } from '@nestjs/common';
import { NestFactory } from '@nestjs/core';

@Controller()
class AppController {
  @Get()
  hello() {
    return 'Hello, Nest!';
  }
}

const app = await NestFactory.create({ controllers: [AppController] });
await app.listen(3000);
```

The object passed to `NestFactory.create()` is the root module's metadata, so `imports` and `providers` work there too. Move it into a `@Module()` class when the root module needs middleware, or for `nest generate` to register what it creates.

Run it with `npm run start:dev`, like any other Nest project. The Nest CLI compiles it with the decorator metadata that constructor injection by type and `ValidationPipe` rely on. Tools that don't emit that metadata, such as `tsx`, leave injected dependencies `undefined`.

## First-party packages

| What you need | Package |
| --- | --- |
| Language models, tools as provider methods, agents, streaming to the browser | `@nestjs/ai` |
| MCP servers | `@nestjs/mcp` |
| Sign-in, sessions, tokens, two-factor, API keys | `@nestjs/authentication` |
| Permissions | `@nestjs/authorization` |
| Email | `@nestjs/mail` |
| Files, S3 included | `@nestjs/storage` |
| Translations | `@nestjs/i18n` |
| Databases | `@nestjs/typeorm`, `@nestjs/drizzle`, `@nestjs/mongoose`, `@nestjs/sequelize` |
| Retries, timeouts, circuit breakers | `@nestjs/resilience` |
| Idempotency keys | `@nestjs/idempotency` |
| Transactional outbox | `@nestjs/outbox` |
| Webhooks, sending and receiving | `@nestjs/webhooks` |
| Running a job on one instance, locks | `@nestjs/locks` |
| Processes that take days | `@nestjs/workflows` |
| Queues and scheduled jobs | `@nestjs/bullmq`, `@nestjs/schedule` |
| GraphQL, WebSockets, microservices | GraphQL, gateways, microservices |
| OpenAPI | `@nestjs/swagger` |
| Configuration, caching, rate limiting, health checks | `@nestjs/config`, `@nestjs/cache-manager`, `@nestjs/throttler`, `@nestjs/terminus` |

## Moving to Nest

- From Express, one route at a time or all at once.
- From Fastify, keeping your plugins.
- As the backend of a Next.js app, moving route handlers across one by one.

## Using a coding agent

The whole documentation is available as markdown, with an index at docs.nestjs.com/llms.txt. Projects from `nest new` come with an `AGENTS.md` that lists the packages above, since most models were trained before they existed.

The official NestJS agent skills teach an agent the current APIs and the mistakes that still pass tests. They cover starting a project, features, authentication and authorization, data, testing and production. Add them to a project with:

```bash
npx @nestjs/skills add
```

This copies them into `.agents/skills`, which Codex and Cursor read. Add `--agent claude` for Claude Code, or `--agent all` for both. Claude Code can also install them as a plugin: `claude plugin marketplace add nestjs/agent-skills`, then `claude plugin install nestjs@nestjs`.

## Philosophy

In recent years, thanks to Node.js, JavaScript has become the “lingua franca” of the web for both front-end and back-end applications, giving rise to awesome projects like <a href="https://angular.dev/" target="_blank">Angular</a>, <a href="https://react.dev/" target="_blank">React</a>, and <a href="https://vuejs.org/" target="_blank">Vue</a>, which improve developer productivity and enable the construction of fast, testable, and extensible frontend applications. However, on the server-side, while there are a lot of superb libraries, helpers, and tools for Node, none of them effectively solve the main problem - the architecture.
Nest aims to provide an application architecture out of the box which allows for effortless creation of highly testable, scalable, and loosely coupled and easily maintainable applications. The architecture is heavily inspired by Angular.

## Getting started

- To check out the guide, visit docs.nestjs.com. :books:
- 要查看中文 指南, 请访问 docs.nestjs.cn. :books:
- 가이드 문서는 docs.nestjs.com에서 확인하실 수 있습니다. :books:
- ガイドは docs.nestjs.comでご確認ください。 :books:

## Questions

For questions and support please use the official Discord channel. The issue list of this repo is **exclusively** for bug reports and feature requests.

## Issues

Please make sure to read the Issue Reporting Checklist before opening an issue. Issues not conforming to the guidelines may be closed immediately.

## Observability

NestJS Observe is the official observability platform for Nest applications. Install the `@nestjs/observe` SDK, pass an API key, and requests, background jobs, errors, logs, and distributed traces start streaming to a dashboard - no manual span wiring and no collector to run. Because the SDK hooks into Nest's own request lifecycle, a trace reads like a call graph of your controllers and providers instead of a bare HTTP route. Free for up to 300,000 events a month, and there is a live demo with no signup.

## Consulting

With official support, you can get expert help straight from the Nest core team. We provide dedicated technical support, migration strategies, advice on best practices (and design decisions), PR reviews, and team augmentation. Read more about support here.

## Support

Nest is an MIT-licensed open source project. It can grow thanks to the sponsors and support from the amazing backers. If you'd like to join them, please read more here.

#### Principal Sponsors

<table style="text-align:center;">
<tr>
<td><a href="https://trilon.io" target="_blank"></a></td>
<td><a href="https://microsoft.com/" target="_blank"></a></td>
<td><a href="https://mojam.co" target="_blank"></a></td>
<td><a href="https://valor-software.com/" target="_blank"></a></td>
<td><a href="https://serpapi.com/" target="_blank"></a></td>
</tr>
</table>

#### Gold Sponsors

<table style="text-align:center;">
<tr>
<td><a href="https://www.redhat.com" target="_blank"></a></td>
<td><a href="https://github.com/Sanofi-IADC" target="_blank"></a></td>
<td><a href="https://nx.dev" target="_blank"></a></td>
<td><a href="https://intrinsic.ventures/" target="_blank"></a></td>
<td><a href="https://jetbrains.com/" target="_blank"></a></td>
</tr>
<tr>
<td><a href="https://snyk.co/nestjs" target="_blank"></a></td>
<td align="center"><a href="https://www.movavi.com/imovie-for-windows.html" target="_blank"></a></td>
</tr>
</table>

#### Silver Sponsors

<table style="text-align:center;">
<tr>
<td><a href="https://www.mercedes-benz.com/" target="_blank"></a></td>
<td><a href="https://handsontable.com/docs/react-data-grid/?utm_source=NestJS_GH&utm_medium=sponsorship&utm_campaign=library_sponsorship_2024" target="_blank"></a></td>
<td align="center" valign="middle"><a href="https://www.itflashcards.com/" target="_blank"></a></td>
<td align="center" valign="middle"><a href="https://arcjet.com/?ref=nestjs" target="_blank"></a></td>
<td align="center" valign="middle"><a href="https://pandektes.com" target="_blank"></a></td>
</tr><tr>
<td align="center" valign="middle"><a href="https://www.fintechcrafts.com/" target="_blank"></a></td>
<td align="center" valign="middle"><a href="https://talordata.com/?campaignid=Ya5Xpw2gmhyee6Tg&utm_source=nestjs&utm_term=nestjs" target="_blank"></a></td>
<td align="center" valign="middle"><a href="https://memory2.co/" target="_blank"></a></td>
</tr>
</table>

#### Sponsors

<table>
<tr>
<td align="center" valign="middle"><a href="https://mantro.net/" target="_blank"></a></td>
<td align="center" valign="middle"><a href="https://triplebyte.com/" target="_blank"></a></td>
<td align="center" valign="middle"><a href="https://nearpod.com/" target="_blank"></a></td>
<td align="center" valign="middle"><a href="https://www.naologic.com/" target="_blank"></a></td>
<td align="center" valign="middle"><a href="https://triplecore.io" target="_blank"></a>
<td align="center" valign="middle"><a href="https://www.hingehealth.com/" target="_blank"></a></td>
</tr>
</table>

## Backers

<a href="https://opencollective.com/nest" target="_blank"></a>

## Stay in touch

- Author - Kamil Myśliwiec
- Website - https://nestjs.com
- X - @nestframework

## License

Nest is MIT licensed.