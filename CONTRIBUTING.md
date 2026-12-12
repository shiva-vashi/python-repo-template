# Contributing

1. Install the tools: `uv sync`, then `uv run python -m pre_commit install`.
2. Make the change with tests. Tests follow `test_<unit>_<scenario>_<expected>` and Arrange / Act / Assert.
3. Run the checks in [Development commands](docs/reference/development-commands.md); CI runs the same ones.
4. Add an entry under `[Unreleased]` in [CHANGELOG.md](CHANGELOG.md), and update the doc page the change affects
   (with its `last_updated` date).
5. Open a pull request using the template.

Report security problems privately: see [SECURITY.md](SECURITY.md).
