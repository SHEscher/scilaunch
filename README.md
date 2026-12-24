# scilaunch

A tiny program for you that lays the foundation for great discoveries.

![scilaunch](https://github.com/SHEscher/scilaunch/raw/main/scilaunch_logo.png)

![Environment](https://github.com/SHEscher/scilaunch/actions/workflows/tests.yaml/badge.svg)
![Python](https://img.shields.io/badge/python->=3.11-blue.svg)
[![license: BSD](https://img.shields.io/badge/license-BSD-purple.svg)](https://github.com/shescher/scilaunch/blob/main/LICENSE)
[![documentation](https://img.shields.io/badge/docs-scilaunch-yellow.svg?style=flat)](https://shescher.github.io/scilaunch)
[![GitHub package version](https://img.shields.io/github/v/tag/shescher/scilaunch)](https://github.com/shescher/scilaunch/tags)
![Last update](https://img.shields.io/badge/last_update-Dec_21,_2026-green)

## Description

`scilaunch` helps you to set up your research project:

1. it creates a canonical directory structure tailored for research projects

    ```text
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

2. `scilaunch` prepares your research code, e.g., as a `Python` package ready for `import`

3. `scilaunch` sets up a project environment with the package manager of your choice (`pixi`, `uv`, `conda`, or `pip`), including the notebook tool of your choice ([`marimo`](https://marimo.io) or `jupyter`, which gets the environment as kernel)

4. and `scilaunch` can init your `git` repository, with a useful configuration for data protection and privacy.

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

It is also recommended to have a package manager installed, e.g., [`pixi`](https://pixi.sh) (default; recommended for multi-language projects) or [`uv`](https://docs.astral.sh/uv/) (Python-only projects).

### 🚀 Run `scilaunch`

Simply run `scilaunch` via the command line:

```shell
# Assuming you are in the parent directory that should host your research project
scilaunch
```

or provide the parent directory of your project by running:

```shell
scilaunch new PATH/TO/PARENT/DIR
```

Then, you will be asked to provide some information relevant to your project.

When running `scilaunch` the first time, you will set some default values, which will ease your life for upcoming launches of research projects.

You can still change these default values (saved in `~/.cookiecutterrc`) at a later stage with:

```shell
scilaunch config --list               # show the defaults
scilaunch config                      # change the values
scilaunch config --path               # print the path of the file
```

If you have a local clone of the template in `~/.cookiecutters/research-project`,
`scilaunch` first checks whether it is up to date and offers to update it.
To skip this check (e.g., when you are offline), run:

```shell
scilaunch --no-template-check
```

To create a project without questions (e.g., in a script, or by an AI assistant),
give the answers as `KEY=VALUE` and add `--no-input`:

```shell
scilaunch new PATH/TO/PARENT/DIR --no-input --variant lite project_name="Brain Age" init_git=false
```

Run `scilaunch --help` for all options.

### 📂 Explore your new project

The research project template comes with example data, literature, and code to show how to use the structure.

Example files are tagged in the local file `.scilaunch.examples` (git ignores it).
The project file `.scilaunch` records the template and its version, and is committed with the project.
Once you do not need them anymore, just clean them up with:

```shell
scilaunch clean         # asks per stage: example data, literature, code
scilaunch clean --list  # only list the remaining example files
```

### 📝 List open TODOs

The template marks the places in the project files that need your input with `TODO(scilaunch)` comments,
e.g., the keywords in `pyproject.toml`. To list them (from within your project), run:

```shell
scilaunch todo
```

Once a TODO is done, delete its `TODO(scilaunch)` marker. Your own TODO comments are not listed.

### 📖 Helpful project READMEs

The initial READMEs of the project describe what belongs in each of their sections:

```markdown
## Publications

<!-- scilaunch:placeholder: List publications that resulted from this project (including papers, posters, talks, ...) -->
```

Note that these comments are not shown in the rendered README.

Write your text below these comments – comments can then stay or go.

Comments with `scilaunch:hint` hold advice, which you can delete once you no longer need it.

To list the README sections that still need text, and the hints that are left, run (from within your project):

```shell
scilaunch todo
```

It lists them after the TODOs that the template left in other files (marked with `TODO(scilaunch)`).

### 👥 Add authors

To add a co-author to your project, run (from within your project):

```shell
scilaunch add author
```

It asks for the name and, optionally, the email, ORCID iD, and affiliation.

---

## Cookiecutter templates

`scilaunch` is a wrapper around the great [`cookiecutter`](https://github.com/cookiecutter/cookiecutter) package
and is mainly built around this template: [`research-project`](https://github.com/SHEscher/research-project).

For how to build your own template(s) and to contribute to this project, please check out: `CONTRIBUTING.md`.

Note, after running `scilaunch` the first time, you can adapt your default values in `~/.cookiecutterrc` at any time.
Check out the `cookiecutter` [documentation](https://cookiecutter.readthedocs.io/en/stable/index.html) for more information on the `~/.cookiecutterrc`.
