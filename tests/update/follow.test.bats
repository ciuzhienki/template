#!/usr/bin/env bats
# Runs scripts/update/follow with the real scripts/update/propose in clones of a repository of its own, with stand-ins for `gh` and for scripts/update/upstream, which would download the crates. The job follow of scripts/test copies this file beside them in a rendered project.
bats_require_minimum_version 1.5.0

setup() {
  # propose names the bot with -c, which a user or an identity of the environment must not replace.
  export GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1 GITHUB_ACTIONS=true
  unset NOTIFYING_RUN GIT_AUTHOR_NAME GIT_AUTHOR_EMAIL GIT_COMMITTER_NAME GIT_COMMITTER_EMAIL LOG_LEVEL
  export T=$BATS_TEST_TMPDIR PATH=$BATS_TEST_TMPDIR/bin:$PATH
  export GIT_DIR=$T/origin.git
  git init -q --bare -b main "$GIT_DIR"
  mkdir -p "$T/bin" "$T/main/scripts/update" "$T/main/.github/workflows"
  # propose names Follow in a pull request where the project has its workflow.
  touch "$T/main/.github/workflows/follow.yml"
  cp "$BATS_TEST_DIRNAME/../log" "$T/main/scripts/"
  cp "$BATS_TEST_DIRNAME/follow" "$BATS_TEST_DIRNAME/propose" "$T/main/scripts/update/"
  printf "UPSTREAM_NAME='Demo'\nUPSTREAM_URL=https://example.com/demo.git\nUPSTREAM_REF=v0.1.0\nPACKAGE_RELEASE=1\n" >"$T/main/upstream.env"
  # An empty file stands for an upstream project without a release.
  cat >"$T/main/scripts/update/upstream" <<'EOF'
#!/usr/bin/env bash
latest=$(cat "$T/latest")
if [[ ${1:-} == -l ]]; then
  echo "$latest"
elif [[ -n $latest ]] && ! grep -qx "UPSTREAM_REF=$latest" upstream.env; then
  sed -i -e "s/^UPSTREAM_REF=.*/UPSTREAM_REF=$latest/" -e 's/^PACKAGE_RELEASE=.*/PACKAGE_RELEASE=1/' upstream.env
fi
EOF
  chmod +x "$T/main/scripts/update/upstream"
  echo v0.1.0 >"$T/latest"
  echo '[]' >"$T/prs.json"
  echo '[]' >"$T/runs.json"
  echo '[]' >"$T/releases.json"
  : >"$T/gh.log"
  commit main 'chore: initial commit'
  # A person has published the first release.
  git tag v0.0.1-1 main

  # Each invocation handles one event. A test completes the dispatched CI run between invocations.
  cat >"$T/bin/gh" <<'EOF'
#!/usr/bin/env bash
set -euo pipefail
# GitHub, not the clone that calls it.
export GIT_DIR=$T/origin.git
command="$1 $2"
[[ $1 == *list || $2 == list ]] || echo "$*" >>"$T/gh.log"
shift 2
declare -A o=()
[[ ${1:-} == -* ]] || { o[name]=${1:-}; shift; }
while (($#)); do
  case $1 in
  --delete-branch) o[delete]=1 && shift ;;
  *) o[${1#--}]=$2 && shift 2 ;;
  esac
done
edit() { jq "${@:2}" "$T/$1" >"$T/new" && mv "$T/new" "$T/$1"; }
run() { edit runs.json --arg ref "$1" --arg sha "$(git rev-parse "$1^{}")" --arg status "$2" --arg end "$3" '. + [{$ref, $sha, $status, conclusion: $end}]'; }
case $command in
"pr list")
  while read -r number branch; do
    edit prs.json --argjson n "$number" --arg sha "$(git rev-parse -q --verify "refs/heads/$branch" || true)" 'map(if .number == $n then .headRefOid = $sha else . end)'
  done < <(jq -r '.[] | select(.state == "open") | "\(.number) \(.headRefName)"' "$T/prs.json")
  jq --arg base "${o[base]:-}" 'map(select($base == "" or (.baseRefName // "main") == $base))' "$T/prs.json" |
    jq --arg head "${o[head]:-}" --arg state "${o[state]}" 'map(select(($head == "" or .headRefName == $head) and ($state == "all" or .state == $state)))' | jq -r "${o[jq]}"
  ;;
"pr create")
  edit prs.json --arg head "${o[head]}" --arg body "${o[body]}" '. + [{number: (length + 1), headRefName: $head, $body, state: "open", author: {login: "app/github-actions"}, isCrossRepository: false, isDraft: false}]'
  run "${o[head]}" completed action_required
  ;;
"pr comment")
  edit prs.json --argjson n "${o[name]}" --arg body "${o[body]}" 'map(if .number == $n then .comments += [{author:{login:"app/github-actions"}, $body}] else . end)'
  ;;
"pr view")
  jq --argjson n "${o[name]}" '.[] | select(.number == $n) | .comments //= []' "$T/prs.json" | jq -r "${o[jq]}"
  ;;
"release list") jq -r "${o[jq]}" "$T/releases.json" ;;
"pr close")
  edit prs.json --argjson n "${o[name]}" 'map(if .number == $n then .state = "closed" else . end)'
  [[ -z ${o[delete]:-} ]] || git update-ref -d "refs/heads/$(jq -r --argjson n "${o[name]}" '.[] | select(.number == $n) | .headRefName' "$T/prs.json")"
  ;;
"workflow run")
  [[ ! -f $T/stop-at-tag || ${o[ref]} != v* ]] || exit 1
  run "${o[ref]}" queued ''
  ;;
"run view")
  [[ ${o[name]} == 42 ]]
  if [[ -f $T/finishing ]]; then
    mv "$T/finishing" "$T/finished"
    echo in_progress
  else
    echo completed
  fi
  ;;
"run list")
  if [[ ${o[branch]} == main ]]; then
    [[ ${o[event]} == push ]]
  else
    [[ ${o[event]} == workflow_dispatch ]]
  fi
  jq --arg ref "${o[branch]}" --arg sha "${o[commit]}" 'map(select(.ref == $ref and .sha == $sha and .conclusion != "action_required")) | reverse' "$T/runs.json" | jq -r "${o[jq]}"
  if [[ ${o[branch]} == feat/* && -f $T/meanwhile ]]; then . "$T/meanwhile"; fi
  ;;
*) echo "unexpected gh command: $command" >&2; exit 2 ;;
esac
EOF
  chmod +x "$T/bin/gh"
}

# Commits a change of its own on a branch of the repository, as a person.
commit() {
  export GIT_INDEX_FILE=$T/index
  git --work-tree="$T/main" read-tree --empty
  if git rev-parse -q --verify "$1" >/dev/null; then git read-tree "$1"; else git --work-tree="$T/main" add -A "$T/main"; fi
  local tree parent=()
  git update-index --add --cacheinfo "100644,$(echo "$2" | git hash-object -w --stdin),note"
  tree=$(git write-tree)
  ! git rev-parse -q --verify "$1" >/dev/null || parent=(-p "$1")
  git update-ref "refs/heads/$1" "$(git -c user.name=person -c user.email=person@example.com commit-tree "$tree" "${parent[@]}" -m "$2")"
  unset GIT_INDEX_FILE
}
export -f commit

# Runs the script as the workflow does, in a new clone.
follow() {
  rm -rf "$T/clone"
  env -u GIT_DIR git clone -q "$T/origin.git" "$T/clone"
  run env -u GIT_DIR PATH="$T/bin:$PATH" "$T/clone/scripts/update/follow" -i 0
  echo "$output"
}
started() { grep -c '^workflow run' "$T/gh.log"; }
# The tags that Follow made.
published() { git tag | grep -vx v0.0.1-1 || true; }
# Changes the pull requests or the runs, as a person does on GitHub.
edit() { jq "$2" "$T/$1" >"$T/new" && mv "$T/new" "$T/$1"; }

# Simulate the completion event without keeping a Follow runner alive.
complete() {
  edit runs.json ".[-1].status = \"completed\" | .[-1].conclusion = \"$1\""
}
propose() {
  follow
  [ "$status" -eq 0 ]
  [ -z "$(published)" ]
  [ "$(jq -r '.[-1].status' "$T/runs.json")" = queued ]
  complete "$1"
}

@test "publishes a release once CI passes on its pull request, then nothing until the next" {
  echo v0.2.0 >"$T/latest"
  before=$(git rev-parse main)
  follow
  [ "$status" -eq 0 ]
  [ "$(started)" -eq 1 ]
  [ "$(git rev-parse main)" = "$before" ]
  [ -z "$(published)" ]
  # A duplicate event during a build neither blocks nor starts a second build.
  NOTIFYING_RUN=42 follow
  [ "$status" -eq 0 ]
  [[ $output == *"CI is running"* ]]
  [ "$(started)" -eq 1 ]
  [ -z "$(published)" ]
  complete success
  touch "$T/finishing"
  NOTIFYING_RUN=42 follow
  [ "$status" -eq 0 ]
  [ "$(grep -c '^run view 42 ' "$T/gh.log")" -eq 3 ]
  [ "$(git log --format='%an %s' "$before..main")" = 'github-actions[bot] feat: package Demo v0.2.0' ]
  [ "$(git cat-file -t v0.2.0-1)" = tag ]
  # shellcheck disable=SC2016 # Backticks of Markdown.
  [[ $(jq -r '.[0].body' "$T/prs.json") == *'Once CI passes, the Follow workflow merges this and publishes `v0.2.0-1`.'* ]]
  [ "$(git rev-parse 'v0.2.0-1^{}')" = "$(git rev-parse main)" ]
  [ "$(grep '^workflow run' "$T/gh.log")" = $'workflow run ci.yml --ref feat/package-v0-2-0\nworkflow run ci.yml --ref v0.2.0-1' ]
  [ "$(git for-each-ref --format='%(refname:short)' refs/heads)" = main ]
  : >"$T/gh.log"
  follow
  [ "$status" -eq 0 ]
  [ ! -s "$T/gh.log" ]
}

@test "the daily Update proposal reaches publication through CI alone" {
  echo v0.2.0 >"$T/latest"
  env -u GIT_DIR git clone -q "$T/origin.git" "$T/update"
  # The two steps of the template that propose an upstream release.
  (
    cd "$T/update" || exit 1
    unset GIT_DIR
    scripts/update/upstream && scripts/update/propose upstream
  )
  [ "$(started)" -eq 1 ]
  sha=$(git rev-parse feat/package-v0-2-0)
  complete success
  NOTIFYING_RUN=42 follow
  [ "$status" -eq 0 ]
  [ "$(git rev-parse main)" = "$sha" ]
  [ "$(git rev-parse 'v0.2.0-1^{}')" = "$sha" ]
  [ "$(jq length "$T/prs.json")" -eq 1 ]
  [ "$(started)" -eq 2 ]
  [ "$(tail -1 "$T/gh.log")" = "workflow run ci.yml --ref v0.2.0-1" ]
}

@test "fails once where CI fails, and goes on after its jobs passed on another try" {
  echo v0.2.0 >"$T/latest"
  before=$(git rev-parse main)
  propose failure
  follow
  [ "$status" -eq 1 ]
  follow
  [ "$status" -eq 0 ]
  [[ $output == *'waits, as CI failed on #1'* ]]
  [ "$(started)" -eq 1 ]
  [ "$(git rev-parse main)" = "$before" ]
  [ -z "$(published)" ]
  edit runs.json 'map(if .conclusion == "failure" then .conclusion = "success" else . end)'
  follow
  [ "$status" -eq 0 ]
  [ "$(git rev-parse 'v0.2.0-1^{}')" = "$(git rev-parse main)" ]
  [ "$(jq length "$T/prs.json")" -eq 1 ]
}

@test "proposes the release again on top of a fix of main" {
  echo v0.2.0 >"$T/latest"
  propose failure
  follow
  [ "$status" -eq 1 ]
  commit main 'fix: build'
  fix=$(git rev-parse main)
  propose success
  follow
  [ "$status" -eq 0 ]
  [ "$(git rev-parse main^)" = "$fix" ]
  [ "$(git rev-parse 'v0.2.0-1^{}')" = "$(git rev-parse main)" ]
  [ "$(jq -c 'map(.number)' "$T/prs.json")" = '[1,2]' ]
}

@test "leaves to a person what they hold back or commit to" {
  echo v0.2.0 >"$T/latest"
  propose success
  before=$(git rev-parse main)
  cp "$T/prs.json" "$T/saved.json"
  for hold in '.[0].isCrossRepository = true' '.[0].baseRefName = "other"' '.[0].isDraft = true' '.[0].state = "closed"' '.[0].author.login = "person"'; do
    cp "$T/saved.json" "$T/prs.json"
    edit prs.json "$hold"
    follow
    [ "$status" -eq 0 ]
    [[ $output == *'v0.2.0 waits, as the pull request of feat/package-v0-2-0 is'* ]]
    [ "$(git rev-parse main)" = "$before" ]
  done
  cp "$T/saved.json" "$T/prs.json"
  commit feat/package-v0-2-0 'fix: build'
  commit main 'docs: note'
  theirs=$(git rev-parse feat/package-v0-2-0)
  follow
  [ "$status" -eq 0 ]
  [[ $output == *'a person has committed to feat/package-v0-2-0'* ]]
  [ "$(git rev-parse feat/package-v0-2-0)" = "$theirs" ]
  [ -z "$(published)" ]
}

@test "waits for the next run where main or the pull request changes before publication" {
  echo v0.2.0 >"$T/latest"
  # Each line is what a person does, then what the log says of it.
  while IFS='|' read -r change said; do
    git for-each-ref --format='delete %(refname)' refs/heads/feat refs/tags/v0.2.0-1 | git update-ref --stdin
    echo '[]' >"$T/prs.json"
    echo '[]' >"$T/runs.json"
    propose success
    echo "$change" >"$T/meanwhile"
    follow
    [ "$status" -eq 0 ]
    [[ $output == *"$said"* ]]
    [ -z "$(published)" ]
  done <<'EOF'
commit main "docs: note"|main has moved on before publication on #1
commit feat/package-v0-2-0 "fix: build"|#1 changed before publication
edit prs.json '.[0].isDraft = true'|#1 changed before publication
EOF
}

@test "recovers an undispatched proposal and leaves a failed tag run for a manual retry" {
  echo v0.2.0 >"$T/latest"
  follow
  edit runs.json '[]'
  : >"$T/gh.log"
  follow
  [ "$status" -eq 0 ]
  [ "$(started)" -eq 1 ]
  [ -z "$(published)" ]
  complete success
  follow
  [ "$status" -eq 0 ]
  [ "$(started)" -eq 2 ]
  [ "$(published)" = v0.2.0-1 ]
  complete failure
  follow
  [ "$status" -eq 0 ]
  [ "$(started)" -eq 2 ]
}

@test "closes the proposal of an older release that never passed" {
  echo v0.2.0 >"$T/latest"
  propose failure
  echo v0.3.0 >"$T/latest"
  propose success
  follow
  [ "$status" -eq 0 ]
  [ "$(published)" = v0.3.0-1 ]
  [ "$(jq -r '.[0].state' "$T/prs.json")" = closed ]
  # Closing an older proposal must not discard a fix on its branch.
  git show-ref --verify refs/heads/feat/package-v0-2-0
}

@test "changes nothing outside of the workflow, or behind main" {
  echo v0.2.0 >"$T/latest"
  NOTIFYING_RUN=invalid follow
  [ "$status" -eq 1 ]
  [[ $output == *"invalid CI run ID"* ]]
  GITHUB_ACTIONS='' follow
  [ "$status" -eq 1 ]
  [ -z "$(env -u GIT_DIR git -C "$T/clone" status --porcelain)" ]
  # The clone of a run that waited while the one before it moved main on.
  commit main 'docs: note'
  run env -u GIT_DIR "$T/clone/scripts/update/follow" -i 0
  [ "$status" -eq 1 ]
  [ ! -s "$T/gh.log" ]
}

@test "resumes after a tag push if dispatch failed, without another proposal or tag" {
  echo v0.2.0 >"$T/latest"
  propose success
  touch "$T/stop-at-tag"
  follow
  [ "$status" -eq 1 ]
  [[ $output == *"cannot start CI on v0.2.0-1"* ]]
  tag=$(git rev-parse v0.2.0-1)
  [ "$(git rev-parse 'v0.2.0-1^{}')" = "$(git rev-parse main)" ]
  mv "$T/stop-at-tag" "$T/resume"
  : >"$T/gh.log"
  echo '[{"tagName":"v0.2.0-1"}]' >"$T/releases.json"
  follow
  [ "$status" -eq 0 ]
  [ ! -s "$T/gh.log" ]
  echo '[]' >"$T/releases.json"
  follow
  [ "$status" -eq 0 ]
  [[ $output == *"started publication on v0.2.0-1"* ]]
  [ "$(git rev-parse v0.2.0-1)" = "$tag" ]
  [ "$(started)" -eq 1 ]
  [ "$(jq length "$T/prs.json")" -eq 1 ]
  follow
  [ "$status" -eq 0 ]
  [ "$(started)" -eq 1 ]
}

@test "never downgrades after a withdrawal or republishes a manual tag" {
  echo v0.0.9 >"$T/latest"
  follow
  [ "$status" -eq 0 ]
  [[ $output == *"skipping v0.0.9-1"* ]]
  echo v0.1.0 >"$T/latest"
  git -c user.name=person -c user.email=person@example.com tag -a v0.1.0-1 -m manual main
  follow
  [ "$status" -eq 0 ]
  echo v0.1.1 >"$T/latest"
  git tag v0.1.2-1 main
  follow
  [ "$status" -eq 0 ]
  [ ! -s "$T/gh.log" ]
}

@test "a newer failed run blocks promotion even after a successful run" {
  echo v0.2.0 >"$T/latest"
  propose failure
  follow
  [ "$status" -eq 1 ]
  edit runs.json '[.[-1] | .conclusion = "success"] + .'
  edit prs.json '.[0].comments[0].author.login = "person"'
  follow
  [ "$status" -eq 1 ]
  [ -z "$(published)" ]
  [ "$(grep -c '^pr comment' "$T/gh.log")" -eq 2 ]
}

@test "a proposal with a changed version cannot publish under the original tag" {
  echo v0.2.0 >"$T/latest"
  propose failure
  follow
  [ "$status" -eq 1 ]
  git update-ref refs/heads/feat/package-v0-2-0 "$(git rev-parse main)"
  follow
  [ "$status" -eq 0 ]
  [[ $output == *"no longer proposes v0.2.0-1"* ]]
  [ -z "$(published)" ]
  [ "$(started)" -eq 1 ]
}

@test "leaves an unrelated branch without a proposal alone" {
  echo v0.2.0 >"$T/latest"
  git branch feat/package-v0-2-0 main
  commit feat/package-v0-2-0 'fix: local build'
  before=$(git rev-parse feat/package-v0-2-0)
  follow
  [ "$status" -eq 0 ]
  [ "$(git rev-parse feat/package-v0-2-0)" = "$before" ]
  [ ! -s "$T/gh.log" ]
}

@test "tags a release that main already packages once CI passes there, but no rebuild of it" {
  : >"$T/latest"
  follow
  [ "$status" -eq 0 ]
  [ -z "$output" ]
  echo v0.1.0 >"$T/latest"
  follow
  [ "$status" -eq 0 ]
  [[ $output == *"waits for CI to pass on main"* ]]
  passed() {
    jq -n --arg sha "$(git rev-parse main)" '[{ref: "main", $sha, status:"completed", conclusion:"success"}]' >"$T/runs.json"
  }
  passed
  before=$(git rev-parse main)
  follow
  [ "$status" -eq 0 ]
  [ "$(git rev-parse 'v0.1.0-1^{}')" = "$before" ]
  [ "$(git rev-parse main)" = "$before" ]
  [ "$(jq length "$T/prs.json")" -eq 0 ]
  [ "$(started)" -eq 1 ]
  env -u GIT_DIR git clone -q "$T/origin.git" "$T/person"
  (
    cd "$T/person" || exit 1
    unset GIT_DIR
    sed -i 's/^PACKAGE_RELEASE=1$/PACKAGE_RELEASE=2/' upstream.env
    git -c user.name=person -c user.email=person@example.com commit -qam 'fix: rebuild'
    git push -q origin main
  )
  passed
  follow
  [ "$status" -eq 0 ]
  [ "$(published)" = v0.1.0-1 ]
  [ "$(started)" -eq 1 ]
}

@test "proposes the first release and leaves its publication to a person" {
  git tag -d v0.0.1-1
  echo v0.2.0 >"$T/latest"
  before=$(git rev-parse main)
  propose success
  # shellcheck disable=SC2016 # Backticks of Markdown.
  [[ $(jq -r '.[0].body' "$T/prs.json") == *'then run `mise run release` on main'* ]]
  commit main 'fix: build'
  follow
  [ "$status" -eq 0 ]
  [[ $output == *"a person publishes the first release"* ]]
  [ "$(git rev-parse main^)" = "$before" ]
  [ "$(jq -r '.[0].state' "$T/prs.json")" = open ]
  [ -z "$(published)" ]
  [ "$(started)" -eq 1 ]
}
