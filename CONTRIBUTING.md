<!-- region TEMPLATE MANAGED -->

# Contributing

Follow the style guides in [`docs/style/`](docs/style/).
<!-- endregion -->

<!-- The channels for contributions and communication. By default, write: "Open an issue before adding a feature; pull requests are welcome for other changes." -->

Please submit questions or feedback through the issue tracker of the repository, where available. Pull requests that improve the existing languages and frameworks are accepted.

<!-- Optional. Some exceptions. -->

Only improvements within the existing languages and frameworks are accepted, not a new one, because the author maintains only those that they know. An improvement strikes a balance among automation, performance, and ease of maintenance, since a check that is slow or hard to keep current can cost more than its convention is worth.

## Table of Contents

<!-- Update based on the headings, and add anchors for easy reference. -->

- [Contributing](#contributing)
  - [Table of Contents](#table-of-contents)
  - [Architecture](#architecture)
  - [Development Setup](#development-setup)
  - [Workflow](#workflow)
  - [Decisions](#decisions)

## Architecture

<!-- The project hierarchy with text or diagrams and key concepts. -->

The repository has four parts: the *template tree* that projects receive, the *starters* that generate initial manifests and licenses with local toolchains, a *self-hosting layer* that keeps this repository synced with its own template, and a *verification suite* that tests rendered projects across option combinations. The diagram shows how these parts connect:

```mermaid
flowchart LR
  tree["Template tree"] -->|"syncs root configs"| repo["This repository"]
  tree -->|"modules, scripts, guides"| project["Generated project"]
  starters["Starters"] -->|"manifests and license"| project
  jobs["Test jobs"] -->|"verify combinations"| project
```

To keep option combinations from multiplying, tasks are split into independent *modules* (such as `base`, `rust`, `web`, and `packaging`) that join shared task groups by prefix (`fmt:*`, `lint:*`, `check:*`, `build:*`, `test:*`, and `coverage:*`). Git hooks and `mise run ci` call only groups, so adding a module requires no changes to them. All formatting and linting tasks read their target list from `scripts/ls-files`, which excludes `archives/`, `vendor/`, and `linguist-vendored` paths, and scopes pre-commit checks to staged files.

To separate template updates from project edits, every file in the tree declares its ownership through [managed, mixed, and owned](README.md#background) `TEMPLATE MANAGED` marks. In this repository, [`scripts/lint/marks`](scripts/lint/marks) enforces those marks; in each generated project, [`check/template`](template/scripts/check/template) checks for drift against the recorded template version, and [`update/template`](template/scripts/update/template) preserves owned files that the template drops.

Because no single project exercises every option, the verification suite renders multiple combinations in parallel *jobs*. Each job runs formatting, commits through the hooks, runs `check/template`, and exercises the relevant scripts and toolchains. A project receives everything in the tree, so the longer tests of its files lie in [`tests/`](tests/), and a job copies them beside those files in the project that it renders.

<!-- Optional. The code map. Where to start reading, and the main entry points by the names of Architecture, without the layout that `general.md` gives. -->

Start with [`copier.yml`](copier.yml), which defines the options, derived flags, owned-file list, and starter invocations. The template tree lives in [`template/`](template/), with task modules in [`template/.config/mise/conf.d/`](template/.config/mise/conf.d/), shared scripts in [`template/scripts/`](template/scripts/), style guides in [`template/docs/style/`](template/docs/style/), and Vale rules in [`template/.config/vale/styles/House/`](template/.config/vale/styles/House/). One-shot generators live in [`starters/`](starters/). Repository-level tooling lives in [`scripts/`](scripts/): [`scripts/test`](scripts/test) and [`scripts/jobs/`](scripts/jobs/) run the verification suite, [`scripts/lint/marks`](scripts/lint/marks) validates marks, and [`scripts/update/template`](scripts/update/template) syncs this repository with the tree.

## Development Setup

<!-- Optional. What developers install by hand first. -->

The jobs run the starters, so they need Rust with `rustup`, CMake with a compiler, and the network, on Linux. A job skips a check whose tool is missing, and says so. The jobs `web` and `fullstack` run `test:a11y` with `dx`, the `wasm32-unknown-unknown` target, and Chromium, which `CHROME` may name. The job `opentofu` checks nginx server blocks with the nginx of the system where installed. The job `webhook` tests the relay with Node.js 24 or later, and plans its deployment without an account. They build into `~/.cache/template-test/`, which takes some minutes and about 3.5 GB at first; delete it to start over.

<!-- The commands that lead to one visible result, with what confirms that they worked. Outline any security considerations, if applicable. -->

```sh
mise trust && mise install
mise run init
```

`mise trust`, the jobs, and `copier copy --trust` run code of the repository on your machine, so review a change as code that runs there. Keep `GITHUB_TOKEN`, which the starter of the license uses, in the shell, never in a file.

## Workflow

<!-- One ordinary change from local testing through checks and pull request to release, naming only the steps of this project. -->

The pre-commit hook renders no project. While you change a module, run the jobs whose answers select it, then all of them:

```sh
mise run test <job>...   # those that scripts/jobs/ names, such as web fullstack
mise run test
```

On Linux hosts that deny access to the thread list under `/proc` or to system RPM files, run the affected jobs with

```sh
mise run test -- --restricted cpp packaging
```

Omit the job names to run the full suite. The flag affects only these two jobs and leaves the checks in generated projects alone.

- `cpp` keeps AddressSanitizer and UndefinedBehaviorSanitizer. It disables LeakSanitizer during test discovery and execution. It runs `clang-tidy` on the starter and checks that the analyzer catches leaks from both `new` and `malloc`. Static analysis can miss leaks that occur at runtime.
- `packaging` uses a temporary RPM database and extracts its own source RPM with `rpm2cpio` and `cpio`. It builds the extracted spec with `rpmbuild -bb`, unpacks the binary RPM, and runs the program. This leaves the extraction step of `rpmbuild --rebuild` and the `linkdupes` pass untested.

The jobs do not run every task, so run the one that you changed in a rendered project, with the answers that the script of the job passes as `--data`:

```sh
copier copy --trust --defaults --vcs-ref HEAD <--data of the job> "$PWD" <directory>
```

A new module needs a job, listed in `scripts/test`, and a new script needs `git add --chmod=+x`. After changing `template/`, run `mise run update:template`, which `mise run ci` verifies through `check:template`. Link a new shared configuration into the root.

The tools of a project are `latest`, or `lts` for Node.js, its images `latest`, and its Flatpak runtime and SDK extensions move with `update:runtime`; the actions of the workflows alone name a major version, which `mise run update:actions` moves to the newest, here in the workflows of `template/` and in a project in those that it owns, and `mise run test` warns of. Read the release notes of each before you commit it.

The [CI workflow](.github/workflows/ci.yml) runs on pull requests and pushes to `main`. It installs the tools in `mise.runner.toml` and runs `mise run ci` with the native C++ and RPM checks. When a successful run already checked the same files, `mise run verify:history` still checks the history, secrets, and versions. Start the workflow by hand to run the full suite again.

Commit by the [rules of a project](README.md#change-the-project). To release, run this on a clean `main`. The `release` task waits for CI on the pushed commit before creating the tag. Copier copies and updates from the latest tag, and from the branch only while there is none:

```sh
mise run bump && git push && mise run release && git push --follow-tags
```

<!-- Optional. The rules that a change could break without a test failing, and what breaks. -->

The jobs test only what exists today, so whoever adds something keeps these rules:

- A file of the tree that projects edit freely is in `_skip_if_exists`. Otherwise `check/template` fails wherever it is edited, and updates write into the edits.
- Every file of the tree carries a mark in its first lines or around its regions, as the header of [`lint:marks`](scripts/lint/marks) describes. Without it, `check/template` cannot tell what to compare, and a project keeps a file that the template dropped. A file that exists only so that a tool stops looking above the project holds an empty region.
- A starter runs only on copy and keeps a file that exists. Otherwise it overwrites the work of a project.
- A task that formats or lints takes its files from `ls-files`, and a script limits a tool that takes none, as `fmt/rust` does. Otherwise it changes third-party files in `vendor/`, or files outside the commit.
- No configuration of a parent directory overrides that of the project, or the result depends on where the project lies. `mise` still merges what the project does not name, such as a further `lint:*` task, which the template accepts.
- A task that the hooks call stays off the network. Otherwise nobody can commit without it.

## Decisions

<!-- The few choices that a newcomer would question, each with its problem, the rejected alternative, and the trade-off. By default, write: "There are none so far." -->

`TEMPLATE MANAGED` is not required for Copier, but it is usually still written as a reminder.

The tree holds no manifest, which would name versions that age. The toolchains of the system write them, so copying needs those toolchains, and the same answers give another manifest on another day.

The C++ starter uses headers. With GCC it turns off module scanning by default because `clang-tidy` rejects the flags that GCC uses for the scan. A project that adopts modules can turn it on with `cmake --preset dev -DCMAKE_CXX_SCAN_FOR_MODULES=ON`.

Tasks run in Bash, which most systems have, so a task stays a few lines and leaves logic to a script. On Windows that Bash is the one of WSL or Git Bash.
