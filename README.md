<!-- region TEMPLATE MANAGED -->
<!-- endregion -->

# Template

A Copier template of shared tooling and conventions for C++, Python, Rust, and web projects.

The template, for [Copier](https://github.com/copier-org/copier), rests on four ideas:

- A convention that is worth its cost to automate is automated, with Git hooks, Bash scripts, and tools that [mise](https://mise.jdx.dev) brings together, such as linters, formatters, and coverage tools.
- A convention that is hard to automate goes into a specific file or a style guide that projects share. No convention depends on a skill of an LLM.
- Comments mark fairly precisely what the template manages, so that its updates cause less trouble.
- Files refer to one another where a convention spans them, so that an LLM finds every convention that applies.

## Table of Contents

- [Template](#template)
  - [Table of Contents](#table-of-contents)
  - [Background](#background)
    - [How It Works](#how-it-works)
  - [Install](#install)
    - [Dependencies](#dependencies)
    - [Create a Repository](#create-a-repository)
  - [Usage](#usage)
    - [Change the Project](#change-the-project)
    - [Release](#release)
    - [Update the Project](#update-the-project)
    - [Apply the Template to an Existing Project](#apply-the-template-to-an-existing-project)
  - [Contributing](#contributing)
  - [License](#license)

## Background

A new repository needs formatters, linters, commit checks, and a way to release before it has any code worth checking. Copied from the last repository, these drift apart, and a fix made in one never reaches the others. A convention that lives only in prose is also soon forgotten, so a tool should check each one that it can check at a reasonable cost.

This template suits a person or a small team that wants one set of conventions across languages. For a project that should go its own way once created, a one-shot generator such as [Cookiecutter](https://github.com/cookiecutter/cookiecutter) is simpler. To share only commit hooks, use [pre-commit](https://pre-commit.com).

### How It Works

An update should improve what the template looks after without touching your work. So every file of the template says in a `TEMPLATE MANAGED` comment which part is whose:

| Kind    | What You May Change                                 | Examples                               |
| ------- | --------------------------------------------------- | -------------------------------------- |
| Managed | Nothing                                             | Scripts, tasks, style guides           |
| Mixed   | Lines outside its `region TEMPLATE MANAGED` blocks  | `mise.toml`, `.gitignore`, `.vale.ini` |
| Owned   | Anything, as long as its small marked region stays  | `README.md`, `biome.jsonc`             |

`mise run ci` fails if you delete one of these files or change a managed part. The source, manifests, and license that the copy creates are yours and carry no mark.

In a mixed file, where you add lines depends on its syntax:

- In `mise.toml`, `.gitignore`, `.vale.ini`, and `stylelint.config.mjs`, add them below the region. A rule of `stylelint` set to `null` is off.
- In `.rumdl.toml` and `cliff.toml`, keys below the region of a table join that table.
- In `pandoc.yaml`, add keys outside the regions, and further defaults files to the list `defaults:`.
- Words for Vale go below the region of `.config/vale/accept.txt`, and `lint:vale` installs them on every run under the name that `Vocab` of `.vale.ini` gives, the slug of the project, so that projects sharing the styles folder of the machine keep their own words.

A managed task changes only by a task of the same name in your `mise.toml`, which mise prefers. To test a Rust project with every Cargo feature:

```toml
[tasks."test:rust"]
run = "cargo nextest run --workspace --all-features --no-tests=warn"
```

## Install

### Dependencies

Install Git, with your name and email set, `curl`, `jq`, and mise, and activate mise in your shell. Install Copier with `mise use -g copier`. The tasks need WSL or Git Bash on Windows.

The copy writes the manifest of each language with its toolchain, so install that first: CMake with a compiler for C++, `uv` for Python, or `rustup` for Rust. A `dioxus` app also needs the `wasm32-unknown-unknown` target, and Chromium for its accessibility test.

### Create a Repository

Copier runs the scripts of the template on your machine, so use `--trust` only with a template that you trust:

```sh
copier copy --trust https://github.com/ciuzhienki/template.git <directory>
```

Answer its questions. If you chose no license, add a `LICENSE.txt`, which the commit needs. Then install the tools, enable the hooks, format, and commit with exactly this message:

```sh
cd <directory>
mise trust && mise install
mise run init && mise run fmt
git add -A && git commit -m 'chore: initial commit'
```

The commit goes through only if the hooks accept every file, so you now have a repository that passes its own checks.

## Usage

### Change the Project

`mise tasks` lists the tasks. While you work, run `mise run fmt`, `mise run lint`, and `mise run test`. Before you push, check the committed state:

```sh
mise run ci   # fmt, fail if that changed a file, then lint, check, build, test, and coverage
```

The commit hooks need no CI service. To stay quick and offline, they scan the staged changes for secrets and run `fmt` and `lint` on the staged files, or on every file when a configuration changes. Tests and coverage wait for `ci`. Only Rust code is measured so far: coverage fails below the floor of the project, `vars.coverage_floor` in `mise.toml`, and warns below 80%.

Until the first release, `main` holds only the initial commit: add to it with `git commit --amend`, and push with `--force-with-lease`. Other commits follow [Conventional Commits](https://www.conventionalcommits.org), such as `fix: handle empty input`, and a branch other than `main` is named after its kind of change, such as `fix/empty-input`. The hooks refuse anything else and say what to do. Git does not clone hooks, so run `mise trust && mise install` and `mise run init` in each new clone.

### Release

On a clean `main`, run:

```sh
mise run release
git push --follow-tags
```

The first command runs `ci`, computes the next version from the commit messages since the last release, sets it in the manifests, commits that change, and tags it. The first release only tags the initial commit.

### Update the Project

Start from a clean working tree:

```sh
mise run update:template
mise install && mise run fmt
```

The update deletes each managed file that the template no longer has, and keeps your own files. Options after `--` go to [`copier update`](https://copier.readthedocs.io/en/stable/updating/), such as `--vcs-ref <tag>`. If you had changed a managed part, resolve the conflicts in favor of the template and move your change outside it. Then commit, and run `mise run ci`.

Until its first release, the template squashes its history, so an update may not find the version that `.copier-answers.yml` records. Render the latest version over the project instead:

```sh
copier recopy --trust --skip-answered --overwrite
mise run check:template
```

`--skip-answered`, which `mise run update:template` also passes, asks the questions that the project has not answered yet, which needs a terminal; without one, as in a script or for an agent, pass `--defaults` instead (`mise run update:template -- --defaults`), which takes their defaults. Then compare `.copier-answers.yml` with the last commit, since an answer that is no longer a choice falls back to its default.

Remove with `git rm` each file that the check reports as no longer in the template. `recopy` merges nothing, so review the diff, and bring back with `git checkout -p` the lines that you had outside the managed regions.

### Apply the Template to an Existing Project

Commit your work, then run the `copier copy` of [Install](#install) in the project, with `.` for `<directory>`. Let Copier overwrite the files that differ, and move what you need from the old ones to `mise.toml` or outside the managed regions.

Your own owned files, such as `README.md`, stay as they are, but `check:template` wants a marked region in each. Add one as two comment lines of the file, which in Markdown are:

```md
<!-- region TEMPLATE MANAGED -->
<!-- endregion -->
```

Then go on as in [Install](#install). A `main` that has more than one commit may grow as before.

## Contributing

This is a personal project maintained during spare time. Please submit questions or feedback through the issue tracker of the repository, where available. Pull requests that improve the existing languages and frameworks are accepted; see [CONTRIBUTING.md](CONTRIBUTING.md) for the architecture, setup, and workflow.

## License

[MIT](LICENSE.txt) © 2026 Zoo
