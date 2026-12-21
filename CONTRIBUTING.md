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
  - [ ] create tutorial videos
- [x] let user choose the package manager (order of recommendation for comprehensive template (multiple languages pixi > conda; python-only: uv > pip)
- [ ] allow passing other `cookiecutter` templates
- [x] optional: implement `scilaunch example --remove` or so to remove example files (`scilaunch clean`)
- [ ] add files in `/.github/ISSUE_TEMPLATE/`
- [ ] *parked*: optionally add an `AGENTS.md` to new projects with `scilaunch` hints
  (`CLAUDE.md` could import it with `@AGENTS.md` instead of a symlink).
  For now, the READMEs of the project cover this.
- [ ] *parked*: consider providing agent skills for research projects
- [ ] *midterm ideas*: `scilaunch` methods after a project is initialized, e.g.:
  - [ ]  project specific `.scilaunch` file to save project settings (started: it tags the example files)
  - [ ] `scilaunch add` e.g. LICENSE (runs only LICENSE template)
  - [ ] `scilaunch docs` create docs website
  - [ ] ...
