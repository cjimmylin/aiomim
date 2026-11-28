# Deviations from the registered protocol (Study C)

## The registration tag could not be pushed (28 November 2026, before the draw)

The protocol (section 10) says the commit holding it is tagged `confirmatory-protocol-v1` and pushed. The commit,
`9c3ce2e`, was pushed to the branch `claude/omim-pipeline-poc` on GitHub before any entry was drawn. The tag exists in
the working repository, and the code guard compares against it. Pushing the tag itself was refused by this session's
git access (HTTP 403 on the tag push; branch pushes succeed).

The registration evidence is therefore the commit hash on the pushed branch, with GitHub's push time, rather than a
pushed tag. The tag can be pushed later from a machine with tag permission; it must point at `9c3ce2e`. Nothing in the
protocol, code or exclusion list differs from that commit.
