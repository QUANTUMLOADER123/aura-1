# CI/CD и автоматизация: каталог GitHub

Реальные данные GitHub API на момент сборки: 45 репозиториев. Звёзды отсортированы по популярности.

| Репозиторий | ★ | Язык | О чём |
|---|---:|---|---|
| `nodejs/node` | 123 649 | JavaScript | Node.js JavaScript runtime ✨🐢🚀✨ |
| `nektos/act` | 72 921 | Go | Run your GitHub Actions locally 🚀 |
| `ansible/ansible` | 71 703 | Python | Ansible is a radically simple IT automation platform that makes your applications and systems easier to dep… |
| `wagoodman/dive` | 54 812 | Go | A tool for exploring each layer in a docker image |
| `hashicorp/terraform` | 50 473 | Go | Terraform enables you to safely and predictably create  change  and improve infrastructure. It is a source-… |
| `cli/cli` | 47 582 | Go | GitHub’s official command line tool |
| `aquasecurity/trivy` | 40 167 | Go | Find vulnerabilities  misconfigurations  secrets  SBOM in containers  Kubernetes  code repositories  clouds… |
| `harness/harness` | 39 084 | Go | Harness Open Source is an end-to-end developer platform with Source Control Management  CI/CD Pipelines  Ho… |
| `helm/helm` | 30 825 | Go | The Kubernetes Package Manager |
| `jenkinsci/jenkins` | 26 845 | Java | Jenkins automation server |
| `pulumi/pulumi` | 25 995 | Go | Pulumi - Infrastructure as Code in any programming language 🚀 |
| `argoproj/argo-cd` | 24 798 | Go | Declarative Continuous Deployment for Kubernetes |
| `semantic-release/semantic-release` | 24 230 | JavaScript | 📦🚀 Fully automated version management and package publishing |
| `renovatebot/renovate` | 23 482 | TypeScript | Home of the Mend Renovate CLI: Cross-platform Dependency Automation by Mend.io |
| `argoproj/argo-workflows` | 17 153 | Go | Workflow Engine for Kubernetes |
| `goreleaser/goreleaser` | 16 210 | Go | Release engineering  simplified |
| `anchore/grype` | 13 450 | Go | A vulnerability scanner for container images and filesystems |
| `kubernetes-sigs/kustomize` | 12 232 | Go | Customization of kubernetes YAML configurations |
| `hashicorp/terraform-provider-aws` | 11 177 | Go | The AWS Provider enables Terraform to manage AWS resources. |
| `anchore/syft` | 10 054 | Go | CLI tool and library for generating a Software Bill of Materials from container images and filesystems |
| `actions/checkout` | 9 069 | TypeScript | Action for checking out a repo |
| `woodpecker-ci/woodpecker` | 8 369 | Go | Woodpecker is a simple  yet powerful CI/CD engine with great extensibility. |
| `chef/chef` | 8 284 | Ruby | Chef Infra  a powerful automation platform that transforms infrastructure into code automating how infrastr… |
| `puppetlabs/puppet` | 7 993 | Ruby | Server automation framework and application |
| `googleapis/release-please` | 7 866 | TypeScript | generate release PRs based on the conventionalcommits.org spec |
| `jenkinsci/docker` | 7 717 | PowerShell | Docker official jenkins repo |
| `sigstore/cosign` | 6 523 | Go | Code signing and transparency for containers and binaries |
| `dependabot/dependabot-core` | 5 905 | Ruby | 🤖 Dependabot's core logic for creating update PRs. |
| `actions/cache` | 5 615 | TypeScript | Cache dependencies and build outputs in GitHub Actions |
| `docker/build-push-action` | 5 451 | TypeScript | GitHub Action to build and push Docker images with Buildx |
| `actions/github-script` | 5 073 | TypeScript | Write workflows scripting the GitHub API in JavaScript |
| `actions/setup-node` | 5 041 | TypeScript | Set up your GitHub Actions workflow with a specific version of node.js |
| `actions/upload-artifact` | 4 278 | TypeScript | — |
| `ansible/ansible-lint` | 3 942 | Python | ansible-lint checks playbooks for practices and behavior that could potentially be improved and can fix som… |
| `dorny/paths-filter` | 3 416 | TypeScript | Conditionally run actions based on files modified by PR  feature branch or pushed commits |
| `git-town/git-town` | 3 412 | Gherkin | Git branches made easy |
| `tj-actions/changed-files` | 2 742 | TypeScript | :octocat: Github action to retrieve all (added  copied  modified  deleted  renamed  type changed  unmerged … |
| `actions/setup-python` | 2 266 | TypeScript | Set up your GitHub Actions workflow with a specific version of Python |
| `github/codeql-action` | 1 689 | TypeScript | Actions for running CodeQL analysis |
| `docker/login-action` | 1 518 | TypeScript | GitHub Action to login against a Docker registry |
| `docker/setup-buildx-action` | 1 406 | TypeScript | GitHub Action to set up Docker Buildx |
| `docker/metadata-action` | 1 163 | TypeScript | GitHub Action to extract metadata (tags  labels) from Git reference and GitHub events for Docker |
| `pyupio/pyup` | 467 | Python | A tool to update your project's dependencies on GitHub. Runs on pyup.io  comes with a command line interface. |
| `cirruslabs/cirrus-ci-docs` | 384 | HTML | Documentation for Cirrus CI 📚 |
| `github/super-linter` | 160 | Shell | Combination of multiple linters to install as a GitHub Action |

## Когда что брать

- **`actions/checkout`** — первый шаг любого workflow — клонирование.
- **`actions/cache`** — кэш зависимостей/сборок — ускоряет CI в разы.
- **`docker/build-push-action`** — сборка и пуш Docker-образов в CI.
- **`nektos/act`** — запуск GitHub Actions локально — не гоняй коммитами.
- **`renovatebot/renovate`** — автообновление зависимостей с PR и зелёным CI.
- **`goreleaser/goreleaser`** — релизы Go-бинарников одной командой.
- **`semantic-release/semantic-release`** — версии и changelog из conventional commits.
