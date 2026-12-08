# Writing

<!-- TEMPLATE MANAGED -->

These rules hold for formal documents, reports, and papers that `pandoc` converts.

- Use we/our/ours for the authors' own work; avoid `I`/`my` and passive-only phrasing.
- Write table titles in title case. Vale cannot check them, so review them by hand.

## `pandoc`-based Document Production

- Pass `pandoc.yaml` to every conversion, so that all share the data directory `vendor/pandoc/`, the filters, and `--fail-if-warnings`, and neither a file of the user nor a citation without an entry changes the result.
- Give each conversion its input, output, and format in one place, such as a `build:` task in `mise.toml`.

## Information Presentation

- Prefer diagrams over lengthy textual explanations.
- Prefer lists, tables, and hierarchical headings for parallel concepts unless they can be clearly expressed in a single sentence.
- Headings must be distinctive and self-explanatory without relying on parent headings; otherwise, use alternative structural representations.
- Prefer external titles over titles embedded within figures and tables.

## Paragraph Structure

- Follow the `PEEL` structure for argumentative paragraphs.
  - Point: State the main argument in a concise, direct sentence.
  - Evidence & Explanation: Explore distinct yet logically connected perspectives.
  - Link: Connect the argument to adjacent paragraphs or the section theme.
- Use introductory, transitional, and/or concluding paragraphs when the Link and section headings alone cannot clearly convey relationships between paragraphs. These paragraphs need not follow the Evidence & Explanation requirements.

## Glossary

- Show original terms in parentheses after their translations.
- For long reports, consider a `glossary.md` using `pandoc` definition lists, with separate level-2 sections for abbreviations (alphabetically ordered) and terms (ordered by first appearance or topic).

## Citations & References

- Maintain BibTeX files with `pandoc`-style citations.
- Prefer narrative citations (`@author (year) argues...`) for notable authors; otherwise use parenthetical citations.
- Group bibliography entries by topic using comments. Search for existing entries by `@author` before adding references.
- In a paged document, keep References as a level-2 heading and start it on a new page with a raw block of the output format, such as `<w:p><w:r><w:br w:type="page"/></w:r></w:p>` in an `{=openxml}` block for `docx`, which other formats drop.
- In markdown, use identifiers such as `{#fig:xxx}`, `{#tbl:xxx}`, and `{#eq:xxx}` for cross-reference.
