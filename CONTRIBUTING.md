<!-- region TEMPLATE MANAGED -->
<!-- endregion -->

# Contributing

Follow the guides in [`docs/style/`](docs/style/).

## Ways to Contribute

Only improvements within the existing languages and frameworks are accepted, not a new one, because the author maintains only those that they know. An improvement strikes a balance among automation, performance, and ease of maintenance, since a check that is slow or hard to keep current can cost more than its convention is worth.

Prose and spelling rules change in [vale-conventions](https://github.com/ciuzhienki/vale-conventions), not by working around them here. A project takes its latest release at the next `mise run init`.

## Architecture

The template must later change some parts of a project without ever touching others, the [managed, mixed, and owned files](README.md#how-it-works) of the README. `copier copy` shows what writes them.

Copier asks the *questions* and derives further answers, such as whether the project has a web frontend. It then renders the *tree*, where a condition in a file name decides whether a project gets the file. `_skip_if_exists` in `copier.yml` names the owned files, which Copier creates only where they are missing. Last, the *starters* write what depends on the machine or the date: the manifest of a language with its first sources, and the license.

The answers also decide the tasks. To keep their combinations from multiplying, the tasks are divided into *modules*, such as one for Rust, and each adds to common groups by name: `test:rust` joins the group `test`. The hooks and `mise run ci` call only groups, so a new module needs no change to them.

After the copy, the starters do not run again. The diagram shows what an update can still change:

```mermaid
flowchart LR
  questions["Questions"] -->|"on copy and update"| tree["Tree"]
  questions -->|"on copy only"| starters["Starters"]
  tree -->|"writes on copy<br>and on update"| managed["Managed files"]
  tree -->|"creates where missing,<br>on copy and on update"| owned["Owned files"]
  starters -->|"create where missing"| owned
```

Between updates, the [`check/template`](template/scripts/check/template) of a project renders the recorded version into an empty folder and compares. Every file must exist, every managed part must match, and no managed file may remain that the template dropped.

No check inside one project can tell whether every set of answers works. The tests therefore render several, each in a *job* that formats its project, commits it through the hooks, and runs `check/template`. Some jobs also run the toolchains.

### Decisions

Copier can merge a later version into a project, which a one-shot generator cannot, but then every part must belong to one side. Letting projects edit anything and merging the edits would leave no way to tell an intended edit from an accident. Marked regions let one file hold both sides, with a region for each table of a TOML file, since TOML cannot declare a table twice. `biome` is the exception: its JSON can only extend another file, so the template manages a base under `.config/`.

An improvement to an owned file reaches only new projects. What should keep improving therefore goes in a managed file: tasks in the modules, and the guidance for README and CONTRIBUTING in the layouts of `docs/style/`, from which new documents are rendered without it. A starter, too, reaches only new projects. Removing an owned file from `template/` does reach the others: `copier update` deletes it even where a project changed it, until the `update:template` of the project brings it back.

The tree holds no manifest, which would name versions that age. The toolchains of the system write them, so copying needs those toolchains, and the same answers give another manifest on another day.

The hooks check a commit where it is made, so that no project depends on a CI service. They can afford only what is quick and offline, which leaves the slower checks and the tests to `ci`. Coverage fails there only below the floor that each project sets, `vars.coverage_floor`, which starts at 0 since a new project has no tests, and warns below 80%: a fixed bar would fail a project whose code tests cannot reach, such as a user interface, while a floor that rises with its tests keeps coverage from falling back.

Tasks run in Bash, which most systems have, so a task stays a few lines and leaves logic to a script. On Windows that Bash is the one of WSL or Git Bash.

### Invariants

The jobs test only what exists today, so whoever adds something keeps these rules:

- A file of the tree that projects edit freely is in `_skip_if_exists`. Otherwise `check/template` fails wherever it is edited, and updates write into the edits.
- Every file of the tree carries a mark in its first lines or around its regions, as the header of [`lint:marks`](scripts/lint/marks) describes. Without it, `check/template` cannot tell what to compare, and a project keeps a file that the template dropped. A file that exists only so that a tool stops looking above the project holds an empty region.
- A starter runs only on copy and keeps a file that exists. Otherwise it overwrites the work of a project.
- A task that formats or lints takes its files from `ls-files`, and a script limits a tool that takes none, as `fmt/rust` does. Otherwise it changes third-party files in `vendor/`, or files outside the commit.
- No configuration of a parent directory overrides that of the project, or the result depends on where the project lies. `mise` still merges what the project does not name, such as a further `lint:*` task, which the template accepts.
- A task that the hooks call stays off the network. Otherwise nobody can commit without it.

### Code Map

Start with [`copier.yml`](copier.yml), which has the questions and calls the [`starters/`](starters/). The tree is [`template/`](template/), with the modules in [`template/.config/mise/conf.d/`](template/.config/mise/conf.d/) and the sources of the document layouts in [`template/docs/style/`](template/docs/style/). The tests are [`scripts/test`](scripts/test) and its [`scripts/jobs/`](scripts/jobs/). [`scripts/update/template`](scripts/update/template) syncs this repository with the tree, so that the template follows its own rules.

## Development

### Setup

The jobs run the starters, so they need Rust with `rustup`, CMake with a compiler, and the network. They have run only on Linux so far. A job skips a check whose tool is missing, and says so. The jobs `web` and `fullstack` run `test:a11y` with `dx`, the `wasm32-unknown-unknown` target, and Chromium, which `CHROME` may name. They build into `~/.cache/template-test/`, which takes some minutes and about 3.5 GB at first; delete it to start over.

```sh
mise trust && mise install
mise run init
```

`mise trust`, the jobs, and `copier copy --trust` run code of the repository on your machine, so review a change as code that runs there. Keep `GITHUB_TOKEN`, which the starter of the license uses, in the shell, never in a file.

### Workflow

The pre-commit hook renders no project. While you change a module, run the jobs whose answers select it, then all of them:

```sh
mise run test <job>...   # those that scripts/jobs/ names, such as web fullstack
mise run test
```

The jobs do not run every task, so run the one that you changed in a rendered project, with the answers that the script of the job passes as `--data`:

```sh
copier copy --trust --defaults --vcs-ref HEAD <--data of the job> "$PWD" <directory>
```

A new module needs a job, listed in `scripts/test`, and a new script needs `git add --chmod=+x`. After changing `template/`, run `mise run update:template`, which `mise run ci` verifies through `check:template`. Link a new shared configuration into the root.

Commit by the [rules of a project](README.md#change-the-project), and run `mise run ci` before opening a pull request. To release, run this on `main`. Copier copies and updates from the latest tag, and from the branch only while there is none:

```sh
mise run release && git push --follow-tags
```
