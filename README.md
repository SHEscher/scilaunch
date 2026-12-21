# scilaunch

A tiny program for you that lays the foundation for great discoveries.

![scilaunch](https://github.com/SHEscher/scilaunch/raw/main/scilaunch_logo.png)

![Environment](https://github.com/SHEscher/scilaunch/actions/workflows/tests.yaml/badge.svg)
![Python](https://img.shields.io/badge/python->=3.11-blue.svg)
[![license: BSD](https://img.shields.io/badge/license-BSD-purple.svg)](https://github.com/shescher/scilaunch/blob/main/LICENSE)
[![documentation](https://img.shields.io/badge/docs-scilaunch-yellow.svg?style=flat)](https://shescher.github.io/scilaunch)
[![GitHub package version](https://img.shields.io/github/v/tag/shescher/scilaunch)](https://github.com/shescher/scilaunch/tags)
![Last update](https://img.shields.io/badge/last_update-Dec_20,_2025-green)

## Description

`scilaunch` helps you to set up your research project:

1. it creates a canonical directory structure tailored for research projects
    ```
    🚀 yourgreatstudy/
    ├── 📄 README.md
    ├── 📂 code
    │   ├── 📁 Rscripts
    │   ├── 📁 configs
    │   ├── 📂 notebooks
    │   │   └── 🐍 explore_yourgreatstudy.py
    │   ├── 📁 tests
    │   └── 📂 yourgreatstudy
    │       ├── 🐍 __init__.py
    │       └── 📁 preprocessing
    ├── 📂 data
    │   ├── 📋 participants.tsv
    │   ├── 📁 sub-01
    │   ├── 📁 sub-02
    │   └── 📁 sub-03
    ├── 📂 literature
    │   ├── 📁 pdfs
    │   └── 📙 yourgreatstudy.bib
    ├── 📂 organization
    │   ├── 📁 ethics
    │   ├── 📁 participation_forms
    │   └── 📁 preregistration
    ├── 📂 publications
    │   ├── 📁 articles
    │   ├── 📁 poster
    │   └── 📁 presentations
    ├── 📄 pyproject.toml
    └── 📂 results
        └── 📁 datavisualization
    ```
2. `scilaunch` prepares your research code as `Python` package ready for `import`

3. `scilaunch` sets up a project environment with the package manager of your choice (`pixi`, `uv`, `conda`, or `pip`), including the notebook tool of your choice ([`marimo`](https://marimo.io) or `jupyter`, which gets the environment as kernel)

4. and `scilaunch` can init your `git` repository

---

The project structure can be populated with other programming languages (`R`, `matlab`, etc.) as well.

Check out the `scilaunch` [documentation](https://shescher.github.io/scilaunch) 🚀 for more information.

## Getting started

### Install `scilaunch`

`scilaunch` needs Python 3.11 or newer.
We recommend installing it as a command line tool with [`uv`](https://docs.astral.sh/uv/),
which keeps it in its own environment (and fetches a suitable Python if needed):

```shell
uv tool install scilaunch
uv tool upgrade scilaunch  # later, to update
```

Alternatively, install it with `pip`:
```shell
pip install -U scilaunch
```

To install the latest version from the GitHub repo:
```shell
uv tool install git+https://github.com/SHEscher/scilaunch.git
```

It is also recommended to have a package manager installed, e.g., [`pixi`](https://pixi.sh) (default; recommended for multi-language projects) or [`uv`](https://docs.astral.sh/uv/) (Python-only projects).

### 🚀 Run `scilaunch`

Simply run `scilaunch` via the command line:

```shell
# Assuming you are in the parent directory that should host your research project
scilaunch
```

or provide the parent directory of your project by running:

```shell
scilaunch PATH/TO/PARENT/DIR  # or: scilaunch -o PATH/TO/PARENT/DIR
```

Then, you will be asked to provide some information relevant to your project.


When running `scilaunch` the first time, you will set some default values, which will ease your life for upcoming launches of research projects.

You can still change these default values in `~/.cookiecutterrc` at a later stage.

If you have a local clone of the template in `~/.cookiecutters/research-project`,
`scilaunch` first checks whether it is up to date and offers to update it.
To skip this check (e.g., when you are offline), run:

```shell
scilaunch --no-template-check
```

Run `scilaunch --help` for all options.

### 🧹 Remove example files

The research project template comes with example data, literature, and code to show how to use the structure.
They are tagged in the project file `.scilaunch` and are not part of the first `git` commit.
Once you do not need them anymore, review and delete them step by step (from within your project):

```shell
scilaunch clean         # asks per stage: example data, literature, code
scilaunch clean --list  # only list the remaining example files
```

Example files that you have modified, use in your own code (e.g., import), or track with `git`
are never deleted without asking.
`scilaunch clean` only acts inside the project: it skips entries that go through a symlink
(e.g., a `data/` folder linked to a real dataset) or lead out of the project,
and it only removes example folders that it emptied itself.
Once no example files are left, it offers to remove the note about them from the project's `README.md`.

### 📝 List open TODOs

The template marks the places in the project files that need your input with `TODO(scilaunch)` comments,
e.g., the keywords in `pyproject.toml`. To list them (from within your project), run:

```shell
scilaunch todo
```

Once a TODO is done, delete its `TODO(scilaunch)` marker. Your own TODO comments are not listed.

### 📖 Check the READMEs

The READMEs of the project describe what belongs in each section in an HTML comment,
which does not show in the rendered README:

```markdown
## Publications

<!-- scilaunch:placeholder: List publications resulted from this project (including papers, posters, talks, ...) -->
```

Write the text below the comment (the comment can stay).
Comments with `scilaunch:hint` hold advice, which you can delete once you no longer need it.
To list the README sections that still need text, and the hints that are left, run (from within your project):

```shell
scilaunch readme
```

---

## Cookiecutter templates

`scilaunch` is a wrapper around the great [`cookiecutter`](https://github.com/cookiecutter/cookiecutter) package
and is mainly built around this template: [`research-project`](https://github.com/SHEscher/research-project).

For how to build your own template(s) and to contribute to this project, please check out: `CONTRIBUTING.md`.

Note, after running `scilaunch` the first time, you can adapt your default values in `~/.cookiecutterrc` at any time.
Check out the `cookiecutter` [documentation](https://cookiecutter.readthedocs.io/en/stable/index.html) for more information on the `~/.cookiecutterrc`.
