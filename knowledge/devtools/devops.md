# DevOps и инфраструктура: каталог GitHub

Реальные данные GitHub API на момент сборки: 38 репозиториев. Звёзды отсортированы по популярности.

| Репозиторий | ★ | Язык | О чём |
|---|---:|---|---|
| `microsoft/vscode` | 195 519 | TypeScript | Visual Studio Code |
| `kubernetes/kubernetes` | 128 869 | Go | Production-Grade Container Scheduling and Management |
| `neovim/neovim` | 104 303 | Vim Script | Vim-fork focused on extensibility and usability |
| `junegunn/fzf` | 84 939 | Go | :cherry_blossom: A command-line fuzzy finder |
| `caddyserver/caddy` | 80 128 | Go | Fast and extensible multi-platform HTTP/1-2-3 web server with automatic HTTPS |
| `moby/moby` | 72 371 | Go | The Moby Project - a collaborative project for the container ecosystem to assemble container-based systems |
| `BurntSushi/ripgrep` | 71 007 | Rust | ripgrep recursively searches directories for a regex pattern while respecting your gitignore |
| `traefik/traefik` | 66 017 | Go | The Cloud Native Application Proxy |
| `sharkdp/bat` | 61 824 | Rust | A cat(1) clone with wings. |
| `tmux/tmux` | 50 951 | C | tmux source code |
| `serverless/serverless` | 46 937 | JavaScript | ⚡ Serverless Framework – Effortlessly build apps that auto-scale  incur zero costs when idle  and require m… |
| `sharkdp/fd` | 45 423 | Rust | A simple  fast and user-friendly alternative to 'find' |
| `docker/compose` | 39 194 | Go | Define and run multi-container applications with Docker |
| `istio/istio` | 38 587 | Go | Connect  secure  control  and observe services. |
| `hashicorp/vault` | 36 635 | Go | A tool for secrets management  encryption as a service  and privileged access management |
| `jqlang/jq` | 36 632 | C | Command-line JSON processor |
| `junegunn/vim-plug` | 35 791 | Vim Script | :hibiscus: Minimalist Vim Plugin Manager |
| `derailed/k9s` | 35 279 | Go | 🐶 Kubernetes CLI To Manage Your Clusters In Style! |
| `k3s-io/k3s` | 34 740 | Go | Lightweight Kubernetes |
| `nginx/nginx` | 34 476 | C | The official NGINX Open Source repository. |
| `dandavison/delta` | 33 094 | Rust | A syntax-highlighting interface for git  diff  blame  and grep/ripgrep |
| `hashicorp/consul` | 30 150 | Go | Consul is a distributed  highly available  and data center aware solution to connect and configure applicat… |
| `envoyproxy/envoy` | 29 372 | C++ | Cloud-native high-performance edge/middle/service proxy |
| `LazyVim/LazyVim` | 27 979 | Lua | Neovim config for the lazy |
| `folke/lazy.nvim` | 21 944 | Lua | 💤 A modern plugin manager for Neovim |
| `nvim-telescope/telescope.nvim` | 20 031 | Lua | Find  Filter  Preview  Pick. All lua  all the time. |
| `LunarVim/LunarVim` | 19 236 | Lua | 🌙 LunarVim is an IDE layer for Neovim. Completely free and community driven. |
| `aws/aws-cli` | 17 419 | Python | Universal Command Line Interface for Amazon Web Services |
| `mikefarah/yq` | 16 503 | Go | yq is a portable command-line YAML  JSON  XML  CSV  TOML  HCL  and properties processor |
| `hashicorp/packer` | 15 849 | Go | Packer is a tool for creating identical machine images for multiple platforms from a single source configur… |
| `kubernetes-sigs/kind` | 15 684 | Go | Kubernetes IN Docker - local clusters for testing Kubernetes |
| `AstroNvim/AstroNvim` | 14 491 | Lua | AstroNvim is an aesthetic and feature-rich neovim config that is extensible and easy to use with a great se… |
| `linkerd/linkerd2` | 11 562 | Go | Ultralight  security-first service mesh for Kubernetes. Main repo for Linkerd 2.x. |
| `tstack/lnav` | 10 845 | C++ | Log file navigator |
| `aws/aws-sam-cli` | 6 741 | Python | CLI tool to build  test  debug  and deploy Serverless applications using AWS SAM |
| `lukas-reineke/indent-blankline.nvim` | 5 021 | Lua | Indent guides  for Neovim |
| `Azure/azure-cli` | 4 675 | Python | Azure Command-Line Interface |
| `kubernetes/kubectl` | 3 382 | Go | Issue tracker and mirror of kubectl code |

## Когда что брать

- **`kubernetes/kubernetes`** — оркестрация контейнеров; для одного VPS — часто оверинжиниринг.
- **`docker/compose`** — локальная и продовая раскладка сервисов на одном хосте.
- **`derailed/k9s`** — TUI для Kubernetes — быстрее kubectl.
- **`traefik/traefik`** — реверс-прокси с автовыдачей TLS-сертификатов.
- **`caddyserver/caddy`** — HTTP-сервер: HTTPS по умолчанию, простой конфиг.
- **`hashicorp/vault`** — секреты и динамические креды.
