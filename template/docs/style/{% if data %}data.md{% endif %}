# Experimental Data

<!-- TEMPLATE MANAGED -->

These rules hold for the records of experiments, such as measurements, traces, and trained weights. Git tracks the protocols, the conclusions, and `data/catalog.json`, which names every record with its size and SHA-256. A GitHub prerelease holds the records, so a build or a test that needs none downloads none.

## Catalog

Records form groups, one for each study. The `topic` of a group is `<package>/<topic>`: a package is one `tar.gz` of the release, and the groups of a topic lie next to each other in it. Each group is a `gzip` member of its own, so `fetch` downloads one without the rest.

```json
{
  "schema": 1,
  "repository": "owner/name",
  "groups": [
    {
      "id": "queue-width",
      "version": "2026-10-21.1",
      "topic": "execution/queue",
      "source": "commit 0123abc",
      "environment": "HW1, 8 threads, CPU 0 to 7",
      "protocols": ["docs/queue-width.md"],
      "reproduce": ["cargo bench --bench queue -- --cpu $CPU"],
      "variables": { "CPU": "An idle core" },
      "review": "scripts/review-width",
      "outcome": "adopted",
      "files": ["queue-width/times.csv"]
    }
  ]
}
```

`reproduce` holds the lines of one script, which collects the records anew, and `review` a command that recomputes the results from the records alone. Further fields are optional:

- `requires` lists the groups that a review of this one reads too, which `--requires` adds to a selection.
- `source` may be an object of texts, such as a commit with the path and the digest of a list of sources.
- `frozen` is written by `add`. It holds the digest of each protocol named `protocol.md`, so that `lint` fails once someone changes the rules of a study after its records came in.
- `project` holds the fields of the project itself, which the scripts keep without reading them. Keep the scripts that read them, and the checks of rules that only the project has, outside `scripts/data/`.

1. Keep raw records in `archives/lab/`, which Git ignores, and list their paths below it in `files`.
2. Run `mise run data add`, which packs each new group into the cache and writes the sizes and digests into the catalog.
3. Commit and push the catalog, then run `mise run data publish` to build the packages in `dist/data/`, and add `--upload` to publish them.

The tag of the release, which `mise run data list` prints, comes from the packages that the catalog describes. So a commit always finds its own data, a published release never changes, and a new `outcome` or `environment` needs no release. To change a group, raise its `version`, list its paths alone, and remove its `sha256` and `bytes`. Run `mise run data fetch --all` before the change, since the next release holds every package again.

Read data with `mise run data fetch --topic execution/queue`, then `mise run data extract --topic execution/queue <directory>`. In a script, run `python3 -EsB scripts/data` instead, or import `catalog` and `archive` with that directory on the path. For a private repository, run `gh release download <tag> --dir <directory>`, and pass the directory to `fetch --from`.

## Design

- Before a new experiment, look for a group that covers the question, and add a case or a parameter to it. Merge a follow-up into the study that it follows.
- Change one factor at a time, and name the baseline, the number of runs, and the rule for a decision in the protocol before the first run.
- Pass the CPU, the paths, and external inputs as parameters, and declare each variable of a `reproduce` command, in upper case, in `variables`.
- Separate collecting records from reviewing them, so that a review needs neither the machine nor another run.
- Separate the check that a run used the recorded source from the check of its results, so that the same script can test the current version.

## Machines

- Check deterministic results, such as counts and digests, in CI. Measure time only on a named machine without other load, and never compare times across machines.
- Describe each machine once, in a table with an ID, and give that ID in `environment`.

## Retention

- Set `outcome` to `adopted`, `rejected`, or `superseded`. Keep a rejected result that stops someone from trying it again.
- Remove a group that no document cites and no current code can reproduce. Older releases still hold its records.
- Cite a group by its ID, and leave the download command to this guide.
- Keep secrets, personal data, and host names out of records, since a release of a public repository is public.
