# Contributing

Contributions are very welcome, and credit will always be given!

## Templating

`scilaunch` is a wrapper around the template engine [`cookiecutter`](https://github.com/cookiecutter/cookiecutter).
That means, that the development of `scilaunch` is closely related to the development of the template [`research-project`](https://github.com/SHEscher/research-project).

To build your own templates, check out the `cookiecutter` [docs](https://cookiecutter.readthedocs.io/en/stable/index.html).
Feel free to fork & adapt the [research-project](https://github.com/SHEscher/research-project) template.
It is planned to optionally use other research-related templates in the future as well.

## Setup for development

Fork &/or clone the repo:

```shell
git clone https://github.com/SHEscher/scilaunch.git
```

Set up the development environment with [`uv`](https://docs.astral.sh/uv/).
`uv sync` creates `.venv/` with `scilaunch` in editable mode and the `dev` dependency group:

```shell
cd scilaunch
uv sync
uv run pytest                     # run the tests
uv run ruff check .               # lint
uv run --group docs mkdocs serve  # preview the docs
```

At this stage, the project is small. Contributions via pull requests are welcome.
A more comprehensive contribution guide will be added in the future, in case the project grows.

## Future directions & ToDo's

- [ ] extend `docs/`
  - [ ] add brief information & recommendations to docs for all options to choose from
  - [ ] a quick start with a real example run, and the prerequisites (git, and network on the first run)
  - [ ] what `scilaunch` leaves on the machine (`~/.cookiecutterrc`, `~/.cookiecutters/research-project`,
    `~/.cookiecutter_replay`) and how to undo it
  - [ ] troubleshooting
  - [ ] Material for MkDocs reaches its end of life in May 2027: move the docs to its successor Zensical
    (https://zensical.org/docs/compatibility/mkdocs/migration/)
  - [ ] create tutorial videos
- [ ] allow passing other `cookiecutter` templates
- [ ] add files in `/.github/ISSUE_TEMPLATE/`
- [ ] add an `AGENTS.md` to new projects with `scilaunch` hints
  (`CLAUDE.md` could import it with `@AGENTS.md` instead of a symlink).
  For now, the READMEs of the project cover this.
- [ ] consider providing agent skills for research projects
- [ ] respect `COOKIECUTTER_CONFIG`, which `cookiecutter` reads instead of `~/.cookiecutterrc` if it is set:
  `scilaunch config` always uses `~/.cookiecutterrc`, and creating a project then ignores the defaults in it
- [ ] CI for the template: render the three variants (e.g., with the package managers none and uv) on Linux, macOS
  and Windows, and run `scilaunch clean`, `todo` and `add author` on the results; move `main` only at releases
- [ ] smaller bugs:
  - [ ] the update of the local template clone could fast-forward an enclosing repository, if the template folder
    is not a git repository of its own (`project.py`)
  - [ ] the version check of the template (`hooks/pre_prompt.py`) fails on versions like `3.0.0rc1`
  - [ ] git output is decoded with the system encoding in some places (a risk on Windows; use UTF-8)
- [ ] `scilaunch add author`: handle names with commas (e.g., "Doe, Jane") in the `Author(s):` line of the project
  README (the check for an author who is already listed splits the line at commas)
- [ ] *midterm ideas*: `scilaunch` methods after a project is initialized, e.g.:
  - [ ]  project specific `.scilaunch` file to save project settings (started: it tags the example files;
    the template records its version and commit there; next: record the answers of a project in a place that
    git tracks, e.g., `[tool.scilaunch]` in `pyproject.toml` or a comment in `README.md`, since clones never see
    `.scilaunch`)
  - [ ] `scilaunch add license` (runs only the LICENSE template; `scilaunch add author` exists)
  - [ ] `scilaunch docs` create docs website
  - [ ] ...
