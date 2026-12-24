# Changelog entries

Each pull request describes its changes in a new file in this directory. Do not edit `CHANGELOG.md` directly.
When a release is prepared, [towncrier](https://towncrier.readthedocs.io) collects these files into a new section of
`CHANGELOG.md` and deletes them.

## File name

Name the file `<PR number>.<type>.md`, for example `1234.fixed.md`. You need to open the pull request first to get its
number. The type is one of the following:

| Type            | Use for                                                    |
|-----------------|------------------------------------------------------------|
| `removed`       | Features that were removed                                 |
| `deprecated`    | Features that will be removed in a later release           |
| `added`         | New features                                               |
| `changed`       | Changes to existing behavior, including dependency changes |
| `fixed`         | Bug fixes                                                  |
| `documentation` | Changes to the documentation and tutorials                 |
| `internal`      | Changes to tests, CI, and other development tools          |

If a pull request needs several entries, add one file for each type. For several entries of the same type, add a
number: `1234.fixed.1.md` and `1234.fixed.2.md`.

## File content

Write the entry in Markdown, without a leading `-`, and end it with your GitHub username. The link to the pull request
is added automatically. For example:

```markdown
Fixed `DynamicTable.add_row` ignoring the `id` argument. @username
```

If several pull requests contribute to one entry, add a file with the same text for each pull request. They are
combined into one entry that links to all of them.

## Preview

To see how the entries will look in the changelog, run the following command from the root of the repository:

```bash
uvx towncrier build --draft --version X.Y.Z
```
