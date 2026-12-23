<!-- region TEMPLATE MANAGED -->
<!-- endregion -->

# Template

<!-- Optional. A banner and badges. -->

<!-- The project description. -->

A Copier template of shared tooling and conventions for C++, OpenTofu, Python, Rust, and web projects.

<!-- Optional when this is a supporting repository. The 2 to 5 ideas that the project rests on, each a plain sentence on what it does and by which means. -->

The template, for [Copier](https://github.com/copier-org/copier), rests on four ideas:

- A convention that is worth its cost to automate is automated, with Git hooks, Bash scripts, and tools that [mise](https://mise.jdx.dev) brings together, such as linters, formatters, and coverage tools.
- A convention that is hard to automate goes into a specific file or a style guide that projects share. No convention depends on a skill of an LLM.
- Comments mark fairly precisely what the template manages, so that its updates cause less trouble.
- Files refer to one another where a convention spans them, so that an LLM finds every convention that applies.

<!-- Optional. Major platform constraints. -->

## Table of Contents

<!-- Update based on the headings, and add anchors for easy reference. -->

- [Template](#template)
  - [Table of Contents](#table-of-contents)
  - [Background](#background)
  - [Install](#install)
    - [Dependencies](#dependencies)
    - [Create a Repository](#create-a-repository)
  - [Usage](#usage)
    - [Change the Project](#change-the-project)
    - [Release](#release)
    - [Package Another Project](#package-another-project)
    - [Update the Project](#update-the-project)
    - [Apply the Template to an Existing Project](#apply-the-template-to-an-existing-project)
  - [Maintenance](#maintenance)
  - [Contributing](#contributing)

## Background

<!-- Optional when this is a supporting repository. Why the project exists, and when to choose the closest alternatives instead. -->

A new repository needs formatters, linters, commit checks, and a way to release before it has any code worth checking. Copied from the last repository, these drift apart, and a fix made in one never reaches the others. A convention that lives only in prose is also soon forgotten, so a tool should check each one that it can check at a reasonable cost.

This template suits a person or a small team that wants one set of conventions across languages. For a project that should go its own way once created, a one-shot generator such as [Cookiecutter](https://github.com/cookiecutter/cookiecutter) is simpler. To share only commit hooks, use [pre-commit](https://pre-commit.com).

<!-- How this project works. The mental model that users need, with a small example or diagram, and the terms that Install and Usage rely on. Internal architecture belongs in `CONTRIBUTING.md`. -->

An update should improve what the template looks after without touching your work. So every file of the template says in a `TEMPLATE MANAGED` comment which part is whose:

| Kind    | What You May Change                                | Examples                               |
| ------- | -------------------------------------------------- | -------------------------------------- |
| Managed | Nothing                                            | Scripts, tasks, style guides           |
| Mixed   | Lines outside its `region TEMPLATE MANAGED` blocks | `mise.toml`, `.gitignore`, `.vale.ini` |
| Owned   | Anything, as long as its small marked region stays | `README.md`, `biome.jsonc`             |

`mise run ci` fails if you delete one of these files or change a managed part. The source, manifests, and license that the copy creates are yours and carry no mark.

In a mixed file, where you add lines depends on its syntax:

- In `mise.toml`, `.gitignore`, `.vale.ini`, `.tflint.hcl`, and `stylelint.config.mjs`, add them below the region. A rule of `stylelint` set to `null` is off.
- In `.rumdl.toml`, keys below the region of a table join that table.
- In `pandoc.yaml`, add keys outside the regions, and further defaults files to the list `defaults:`.
- Words for Vale go below the region of `.config/vale/accept.txt`, and `lint:vale` installs them on every run under the name that `Vocab` of `.vale.ini` gives, the slug of the project, so that projects sharing the styles folder of the machine keep their own words.
- The rules of Vale, the style `House` in `.config/vale/styles/`, are managed; turn one off in a section below the regions of `.vale.ini`, such as with `House.headings = NO`, or add a package of other rules with a line beside `Vocab`, such as `Packages = Microsoft`, which `mise run init` downloads into the styles folder of the machine, with the grammars.

Some managed tasks read settings from `[vars]`, such as `trivy_severity` of `base.toml`, `coverage_floor` and `rust_test_args` of `rust.toml`, `a11y_pages` of `dioxus.toml`, or `tofu_dirs` and `nginx_skips` of `opentofu.toml`, which `[vars]` of `mise.toml` overrides. Otherwise, a task of the same name in `mise.toml` replaces the managed one, such as `check:rust` to check every feature too:

```toml
[tasks."check:rust"]
run = [
  "cargo clippy --workspace --all-targets --all-features -- --deny warnings",
  "cargo clippy --workspace --all-targets -- --deny warnings",
]
```

For several independent Cargo workspaces, list their directories in the formatting task in `mise.toml`. Include `.` for a workspace at the project root. Each listed workspace includes its member packages. The commit hook formats only staged Rust files. Keep test and `clippy` options in their own tasks when workspaces have different features.

```toml
[tasks."fmt:rust"]
run = "scripts/fmt/rust . device device/python 'tools/demo app'"
```

The template selects the latest tools in `.config/mise/conf.d/`. For documents, `mise install` installs the version of `pandoc` that `pandoc-crossref` was built with, so the two agree on the JSON format. Run `pandoc` with mise active or use `mise exec -- pandoc` to select that version.

By default the project keeps no tool lock files. The lock for `pandoc-crossref` selects the matching `pandoc` indirectly, without a separate lock entry for it. A project that wants one runs `mise lock` in its root, which writes two: `mise.lock` for the tools of `mise.toml`, and `.config/mise/mise.lock` for those of the template. Commit both, since `mise install --locked`, which `jdx/mise-action` runs once it finds a lock file, fails on a tool that neither lists.

<!-- Optional. Cite test results or other evidence under `docs/` to demonstrate the project's advantages. -->

## Install

<!-- Optional. What readers install by hand first. -->

### Dependencies

Install Git, with your name and email set, `curl`, `jq`, and mise, and activate mise in your shell. Install Copier with `mise use -g copier`. The tasks need WSL or Git Bash on Windows.

The copy writes the manifest of each language with its toolchain, so install that first: CMake with a compiler for C++, `uv` for Python, or `rustup` for Rust, with its `llvm-tools-preview` component, since `test:rust` runs the tests with coverage. A `dioxus` app also needs the `wasm32-unknown-unknown` target, and Chromium for its accessibility test. For OpenTofu projects, mise installs `tofu`, `tflint`, `gixy`, and `nginxfmt`; a packaging project with a webhook gets the first two. Projects with rendered nginx server blocks also need OpenSSL for `lint:nginx`. Install nginx with the system package manager to enable its syntax check. The Rust code builds a program, from `src/main.rs`, or a library, from `src/lib.rs`, whose `check:doc` builds its documentation and fails on any warning; either is the root of a workspace, so that a package added beside it, such as one of benchmarks, takes its lints with `[lints] workspace = true`.

<!-- The commands that lead to one visible result, with what confirms that they worked. Outline any security considerations, if applicable. -->

### Create a Repository

The copy names you in `LICENSE.txt`, and in the Debian package as its maintainer, as `user.name <user.email>` of Git, or `license.author` if set. Both are public, as is every commit, so on GitHub set `user.email` to the private address that GitHub gives you, `<ID>+<login>@users.noreply.github.com`, with the ID that `gh api user --jq .id` prints; the copy warns of any other address.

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

<!-- The few common use cases in the order that readers meet them, each in a subsection if there are several. Link to `docs/` or the help output for the rest, without repeating examples or listing every option. Outline any security considerations, if applicable. -->

### Change the Project

`mise tasks` lists the tasks. While you work, run `mise run fmt`, `mise run lint`, and `mise run test`. Every check on every file runs once for each tree of files, in CI:

```sh
mise run ci
```

The commit hooks need no CI service. To stay quick and offline, they scan the staged changes for secrets and run `fmt` and `lint` on the staged files, or on every file when a configuration changes. Tests and coverage wait for `ci`, which `.github/workflows/ci.yml`, a workflow that the project owns, runs on GitHub Actions, once for each tree: a run on the same files as one that passed before, such as `main` after the merge of a pull request, or a run of the schedule, runs only `mise run verify:history` to check the full history, secrets, and versions. Run it yourself only in a project without CI; another CI service runs it by the rules in [`docs/style/general.md`](docs/style/general.md#ci). Coverage measures Rust tests, which `test` runs once with coverage and `coverage` reports on: coverage fails below the floor of the project, `vars.coverage_floor` in `mise.toml`, and warns below 80%.

`check` runs Trivy on the files of the project. It looks for fixable vulnerabilities in lock file dependencies and for misconfigurations in files such as Dockerfiles and OpenTofu modules. `vars.trivy_severity` sets which findings fail the check. The default severities are high and critical. To accept a finding, record its ID and reason in `.trivyignore` at the root.

In an OpenTofu project, `fmt:tofu` formats OpenTofu files and `fmt:nginx` uses `nginxfmt` on plain files named `nginx.conf` or `*.nginx.conf`. `lint:tofu` checks the format and runs `tflint` with `.tflint.hcl`. `lint:nginx` renders each `*.nginx.conf.tftpl` server block with the values listed under its file name in the neighboring `nginx.samples.json`. It checks the rendered blocks with `gixy` and, when installed, `nginx -t`. `check:tofu` initializes and validates the root modules listed in `vars.tofu_dirs`, which defaults to `infra`. Initialization leaves the backend and provider lock file alone, so write that file first with `tofu -chdir=infra init -backend=false`, and commit it.

In a `dioxus` project, set the page title in `index.html` and keep `web.app.title` empty in `Dioxus.toml`. The copy sets both for a new app and preserves existing copies of those files.

The description of the project is the paragraph under `<!-- The project description. -->` in `README.md`; to change it, change that paragraph and run `mise run fmt`, which writes it as plain text wherever the project repeats it: the manifests, such as `Cargo.toml`, the `<meta>` tag of `index.html`, the web app manifest, and `.copier-answers.yml`. It writes the name and summary of an AppStream file into the desktop file in the same way. `lint` fails while a file says another text, and `mise run release` gives the text to the repository on GitHub too.

Until the first release, `main` holds only the initial commit: add to it with `git commit --amend`, and push with `--force-with-lease`. Other commits follow [Conventional Commits](https://www.conventionalcommits.org), such as `fix: handle empty input`, and a branch other than `main` is named after its kind of change, of a type of those commits, such as `fix/empty-input` (not `bugfix/empty-input`), or is `release/<version>` or `maintenance/<version>`. The hooks refuse anything else and say what to do. Git does not clone hooks, so run `mise trust && mise install` and `mise run init` in each new clone.

Branches such as `archive/full-site` can serve as read-only snapshots. Start a branch with a conventional prefix from the snapshot if it needs further work.

### Release

On a clean `main`, run:

```sh
mise run bump               # commits the version
git push && mise run release  # waits for CI on GitHub, tags it
git push origin v<version>
```

`bump` computes the next version from the commit messages since the last release, sets it in the manifests, adds it as the latest release of each AppStream file (`*.metainfo.xml`) that Git tracks, and puts that change into the last commit, with its message, such as `fix: wrap long key pairs`, which the push then replaces with `--force-with-lease` where a remote has it; it runs no `ci`, which CI on GitHub runs on that commit with the version. `check:version` allows that version, the next one that the commits since the last release call for, until its tag. `release`, which publishes, sets nothing and refuses a manifest without the version, asks `gh` whether CI passed on the commit on GitHub, waits while it runs, up to `RELEASE_WAIT` seconds, an hour by default, and tags the commit once it has, so that no tag publishes what CI has not checked, and none waits on your machine for a push that takes the tags along, such as the Sync of VS Code. It runs no `ci`, which GitHub ran on the commit, and fails where `gh` cannot say how that went; only in a project without `.github/workflows/ci.yml` does it run `ci` itself, the one run for the commit, and not even there when the last `ci` that passed on a clean working tree had the same files. In that case it still runs `mise run verify:history`. A change of branch, commit, or files during the wait stops the release. In a packaging project, the run of CI for the tag then publishes the packages that the run for the commit built, provided the release mark and every required artifact are still available. Otherwise the tag checks and builds the packages again. A project whose own `ci.yml` publishes on a tag does the same with `.github/workflows/passed.yml`, which finds that run. The first release only tags the initial commit. If CI fails on the commit, push a fix and run `mise run release` again: it tags the fix with the same version, and nothing reached users.

### Package Another Project

A project whose slug ends in `-packaging`, such as `demo-packaging`, builds the packages of another Rust project, its upstream, and has no code of its own: Copier asks for the repository URL of the upstream project, which package formats to build (`RPM`, `Flatpak`, `Windows`), the Flatpak application ID when Flatpak is selected, and the WinGet package identifier, `<publisher>.<name>`, when Windows is selected, instead of the languages. With GitHub, it also asks whether to publish new releases without review (`follow`) and whether a webhook starts that at once (`webhook`), both off by default. The project gets:

- `upstream.env`, which names the upstream project, what to build of it (`main` until its first release), and the package release number.
- The skeletons for the selected formats, each owned by the project, such as the RPM spec in `packaging/rpm/`, the Flatpak manifest in `packaging/flatpak/`, and the WiX source in `packaging/windows/` with `scripts/package/windows`.
- The tasks for the selected formats (`package:srpm`, `package:deb`, `package:flatpak`, `package:windows`, and `update:crates` and `update:runtime` for Flatpak), plus `update:upstream` to point every package at the latest release of the upstream project and the tasks that publish what CI built, each with its script in `scripts/publish/`: `publish:release`, the release of a tag with `goreleaser`, which triggers Copr through its webhook, with Debian `publish:apt`, the APT repository, and with Windows `publish:winget`, the pull request to WinGet.
- With GitHub, the workflows that build and publish the packages, which the template manages: `ci.yml` calls `packages.yml`, which builds each format in a job of its own, on every change and every week, and for a tag `release.yml`, which publishes them; a push to `main` takes instead the packages of a run that built a release of the upstream project from the same files, such as a pull request before its merge, with `APT_SIGNING_KEY` where it builds Debian packages, and the tag publishes those; `update.yml` proposes every day a new release of the upstream project and a new Flatpak runtime in pull requests, which needs "Allow GitHub Actions to create and approve pull requests" in the settings of Actions. A run that signs with a temporary key never gets the release mark. Each artifact of a run is named `<format>-<platform>-<architecture>`, in the names of the format, such as `rpm-fc45-x86_64`, `deb-trixie-amd64`, `flatpak-x86_64`, or `windows-x64`, and its files carry the version and the package release, as in the release, such as `demo-app-0.1.0-1-x64.msi`, or a branch for the version, such as `demo-app-main-1-x64.msi`. A release holds every package of every format. The secret `COPR_WEBHOOK`, the webhook of the package in Copr, has Copr build the RPM of a release too, for every Fedora release and architecture of its project, as a repository that updates with the system. `check:flatpak`, which `ci` runs, checks the manifest with `flatpak-builder-lint`, as Flathub checks a submission, without a build, and `package:flatpak` checks the manifest and the build in the same way; the linter is the one on `PATH`, that of `org.flatpak.Builder`, or the image `ghcr.io/flathub/flatpak-builder-lint` that Docker or Podman runs, and without any it fails. The Debian packages build in containers of the stable Debian, the latest Ubuntu LTS, and the LTS before it, which CI names at run time, with the latest Rust from `rustup`, and `scripts/publish/apt` makes of them an APT repository, signed with `sq` and the secret `APT_SIGNING_KEY`, which CI installs from on each release and a tag publishes on GitHub Pages. GitHub Pages then needs "GitHub Actions" as its source, and its environment `github-pages` a rule that lets tags of `v*` deploy. The MSI files of a release go to WinGet: `scripts/publish/winget` has `komac` open a pull request to `winget-pkgs` with the version of the MSI, which carries the package release as its fourth part, such as `0.1.0.2`, from the fork of the owner of the secret `WINGET_TOKEN`, a classic token with `public_repo`. The first version goes there by hand, with `komac new` and the dependencies of the package, such as the Visual C++ runtime, in its installer manifest; until it merges, a release only warns. Renovate, if the project uses it, must leave the managed workflows and `infra/webhook/` alone, through a rule of `packageRules` with `matchFileNames` and `"enabled": false`, since a change to a managed file fails `check:template`; the template brings new versions of what they use.
- With `follow`, the workflow `follow.yml`, which publishes each new release without a person. Once CI passes on its pull request, `scripts/update/follow` moves `main` to the commit of the proposal, tags it `v<version>-1`, and starts CI on the tag, which publishes the packages that the proposal built. A person publishes the first release and every rebuild with `mise run release`. To hold a release back, convert its pull request to a draft. To pause them all, disable the workflow. A rule that protects `main` or the tags must let GitHub Actions push. The project owns `ci.yml`, so one that tests its packages in further jobs there adds them to the jobs `release` and `notify`, and one that turns `follow` on later, with `mise run update:template -- --data follow=true`, takes those two jobs from the template by hand.
- With `webhook`, `infra/`, which deploys a small relay as a Cloudflare Worker with OpenTofu. A webhook of the upstream project then starts Follow at once, or Update in a project without Follow, and the daily Update still catches a release that the webhook missed. `docs/webhook.md` describes the tokens, the deployment, and the hosts that it supports. The project owns `infra/main.tf`, which names the repositories.

The skeletons hold no version or description of their own where one can come from elsewhere: `scripts/describe` reads the summary and the paragraphs of the AppStream file that the upstream project tracks, which software centers show too, and the RPM, the Debian package, and the MSI take them from there, so that a change of the description in the upstream project reaches every package; the MSI takes the name from there as well, as the RPM, the Debian package, and the Flatpak show the name of the AppStream and desktop files of the upstream project, which they install. The names of the packages, files, and commands, and the Flatpak ID, stay as Copier wrote them, since a package that changes them no longer updates the one installed. `scripts/package/srpm` defines, above the lines of the spec, `upstream_version` and `upstream_license` from the `Cargo.toml` of the upstream project, the version of the tag for a release, and `pkgrel` from `upstream.env`, which the spec names; the Windows package takes its version from `Cargo.toml` too. The Flatpak manifest needs the version of its runtime written in it, which neither `flatpak-builder` nor the template can leave to later: when Copier makes the project, `scripts/update/runtime` writes the latest that the container images of Flathub for CI hold, and `mise run update:runtime` and the Update workflow move it on; CI builds the Flatpak in the image of that version. The license that Copier asks for is that of this repository, not of the upstream project, which is why the spec takes the latter from `Cargo.toml`.

Before the first build of a Flatpak, `mise run update:crates` writes `packaging/flatpak/cargo-sources.json`, the crates of the upstream project, which the manifest names.

`mise run release` tags `v<version>-<release>` from `upstream.env`, where `bump` does nothing, such as `v0.1.0-2` for the second package of version 0.1.0 of the upstream project, once `update:upstream` has set that version, and sets no manifest. As in any project, `main` keeps only its initial commit until that first tag, so the first update goes into it with `git merge --squash <branch>` and `git commit --amend` rather than a merge.

### Update the Project

Start from a clean working tree:

```sh
mise run update:template
mise install && mise run fmt
```

The update deletes each managed file that the template no longer has, and keeps your own files. Options after `--` go to [`copier update`](https://copier.readthedocs.io/en/stable/updating/), such as `--vcs-ref <tag>`. If you had changed a managed part, resolve the conflicts in favor of the template and move your change outside it. Then commit, and run `mise run ci`. The update moves the actions of the workflows that the template manages; `mise run update:actions` moves those of the workflows that the project owns, such as `ci.yml`, to their newest major versions. A version whose changes, breaking or not, reach none of the files of the project changes only the version that `.copier-answers.yml` records; the update then says so, with the command that records it, a commit, or before the first release an amend of the initial commit.

If the template rewrote its history, an update may not find the version that `.copier-answers.yml` records, or, for a tag that moved, renders it again from the new commit and finds nothing to change. Render the latest version over the project instead:

```sh
mise run update:template -- --recopy
mise run check:template
```

`--skip-answered`, which `mise run update:template` also passes, asks the questions that the project has not answered yet, which needs a terminal; without one, as in a script or for an agent, pass `--defaults` instead (`mise run update:template -- --defaults`), which takes their defaults. Then compare `.copier-answers.yml` with the last commit, since an answer that is no longer a choice falls back to its default, and a new question takes its default, such as `rust_kind`, a program, for a library that must say `--data rust_kind=lib`.

Remove with `git rm` each file that the check reports as no longer in the template. `copier recopy`, which `--recopy` runs, merges nothing and overwrites every managed file; the update then brings back your lines outside the managed regions, file by file, except in a file whose regions changed in number, which it names, and where you bring them back from the diff with `git checkout -p`. Review the diff either way.

### Apply the Template to an Existing Project

Commit your work, then run the `copier copy` of [Install](#install) in the project, with `.` for `<directory>`. Let Copier overwrite the files that differ, and move what you need from the old ones to `mise.toml` or outside the managed regions.

Your own owned files, such as `README.md`, stay as they are, but `check:template` wants a marked region in each. Add one as two comment lines of the file, which in Markdown are:

```md
<!-- region TEMPLATE MANAGED -->
<!-- endregion -->
```

Then go on as in [Install](#install). A `main` that has more than one commit may grow as before.

## Maintenance

<!-- Maintenance status. By default, write: "This is a personal project maintained during spare time." -->

This is a personal project maintained during spare time.

<!-- region TEMPLATE MANAGED -->
## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) for contribution guidelines and engineering details.
<!-- endregion -->
