# Changelog

## 0.6.0

* **changed:** `scilaunch new PARENT_DIR` creates a project in another folder (before: `scilaunch PARENT_DIR`).
  Plain `scilaunch` still creates a project in the current folder. Any other word after `scilaunch` stops with an
  error instead of creating a project in a folder of that name (e.g., a typo like `scilaunch claen` suggests
  `scilaunch clean`), and `scilaunch help` shows the help. `-o PARENT_DIR` still works, for scripts
* **changed:** `scilaunch todo` also lists the README sections that still need text, so `scilaunch readme` is gone.
  `scilaunch todo --check` exits with status 1 while TODOs or README sections are left (e.g., in scripts or CI)
* create a project without questions, e.g., in scripts or by AI assistants: `--no-input`, `--variant`
  (comprehensive, lite or no-python), and the answers as `KEY=VALUE` (e.g., `project_name="Brain Age"`)
* **changed:** the options `--no-verbose`, `--no-version` and `--out_dir` (old spelling of `--out-dir`) are gone
* **changed:** the example files of a project are listed in the local file `.scilaunch.examples` (ignored by git),
  so `.scilaunch` can be committed and shared (template, version, commit). The template 3.2 needs scilaunch 0.6
* `scilaunch clean` also removes the example entry of the project's BibTeX file (between `% scilaunch:examples`
  lines), without a question while it is untouched, like the example files
* the help explains what plain `scilaunch` does, and how to give the answers as `KEY=VALUE`
* color the output only on a terminal, and not if the environment variable `NO_COLOR` is set
  (before, a pipe or a log file got the color codes)
* `scilaunch todo` and `scilaunch add author` find the project folder from a subfolder too, also without a
  `.scilaunch` file (e.g., in a clone): the scilaunch badge or the note for AI assistants in README.md marks it
* `scilaunch add author` only changes files in a scilaunch project (before, it also edited the `Author(s):` line of
  any other folder with a README.md)
* the first run asks again if the name or email is still the placeholder (`NAME LASTNAME`, `NAME@EXAMPLE.com`),
  and `scilaunch config` treats these placeholders as invalid
* stop with a message instead of a traceback: on a broken `[[examples]]` table in `.scilaunch`, and when the parent
  folder cannot be written; `scilaunch clean` skips files it cannot read (e.g., a symlink to a missing file)
* drop the dependency `tomli-w`: `scilaunch clean` writes `.scilaunch` with `tomlkit` now
* the documentation website has no source code tab anymore (it only listed internal functions), and the docs
  dependencies that only it needed are gone
* internal: the code for `~/.cookiecutterrc` moved from `project.py` to `rc.py`, and the helpers that several
  commands share (yes/no answers, git calls with UTF-8 output, finding the project folder) to `common.py`

## 0.5.0

* `scilaunch clean` only rewrites `.scilaunch` when its content changed, and keeps the order of its tables
  (before, declining every stage still changed the file)
* `scilaunch todo` also works in a project folder without a `.scilaunch` file, like `scilaunch readme`
  (e.g., in a clone, since new projects keep `.scilaunch` out of git)
* add `scilaunch config` to show and change the defaults for new projects in `~/.cookiecutterrc`
  (e.g., after a typo): `--list` shows them, `--path` prints the path of the file, `KEY VALUE` sets one, and without arguments it goes through all of them
* add `scilaunch add author` to add an author to a project: to `CITATION.cff` (with ORCID iD and affiliation),
  to `authors` (and, if wanted, `maintainers`) in `pyproject.toml`, and to the `Author(s):` line in `README.md`
  (new dependency: `tomlkit`, which keeps the comments in `pyproject.toml`)
* `config` and `add` are commands now: to create a project in a parent folder with one of these names,
  run, e.g., `scilaunch ./config` (or `scilaunch -o config`)

## 0.4.1

* keep the line endings of `~/.cookiecutterrc` when rewriting it (on Windows, a file with LF line endings
  was rewritten with CRLF)

## 0.4.0

* make it possible to continue when no template fetch is possible
* add the option `--no-template-check` to skip the update check of the local template clone
* rename the option `--out_dir` to `--out-dir` (the old spelling still works)
* stop with an error on unknown options instead of ignoring them
* let users choose the package manager for the project environment (`pixi`, `uv`, `conda`, `pip`, or `none`);
  `package_manager` replaces `create_conda_env` in `~/.cookiecutterrc` (migrated automatically:
  `true` becomes `conda`, `false` becomes `none`)
* rewrite `~/.cookiecutterrc` only when something changes, atomically, and after saving the original file as
  `~/.cookiecutterrc.scilaunch-backup`; stop with a clear message (no traceback) on invalid values in it
* let users choose the notebook tool (`marimo` or `jupyter`); a Jupyter kernel is only registered for `jupyter`
* add `scilaunch clean` to review and delete the template's example files in stages
  (tagged in the new project file `.scilaunch`); it only acts inside the project, skips symlinked paths,
  and finally offers to remove the note about the example files from `README.md`
* add `scilaunch todo` to list the open TODOs that the template left in a project (marked with `TODO(scilaunch)`)
* add `scilaunch readme` to list the README sections that still need text (marked with `scilaunch:placeholder`
  comments) and the hints for the authors that are left (`scilaunch:hint`)
* stop without a traceback if a template hook fails (e.g., when the chosen package manager is missing)
* end with the next steps (`cd` into the new project folder first; printed by the template)
* add `TEMPLATE_API`: the template stops with an update hint if the installed `scilaunch` is too old for it
* drop the dependencies `GitPython` and `python-box`; the template update check works without git, compares with
  the clone's upstream branch, and only fast-forwards a clone without local commits or changes
* require Python 3.11 or newer and support Python 3.15; drop the dependency `tomli`
* move the development and docs tools to dependency groups (`uv sync`); remove the `requirements*.txt` files
* run CI with `uv` instead of `tox`
* minor clean-ups

## 0.3.1

* add support up to Python 3.14
* end support for Python 3.8

## 0.3.0

* simplify settings further
* return version info via a flag
* upgrade deps
* minor clean-ups

## 0.2.2

* simplify default settings

### Misc

* add a verbose option to declutter output
* update logo

## 0.2.1

* add checks if boolean vars in `.cookiecutterrc` are set correctly to `true` or `false`

### Misc

* add more info

## 0.2.0

* adapt to the [`research-project`](https://github.com/SHEscher/research-project) template version`2.0.0`

### Misc

* add the last-update badge to README.md
* add a script to auto-update last-update badge
* bump cookiecutter version to 2.5.0 to use [nested configuration files](https://cookiecutter.readthedocs.io/en/stable/advanced/nested_config_files.html#nested-configuration-files)
* switch some defaults to boolean values

## 0.1.2

### Documentation

Init documentation using [`Mkdocs`](https://www.mkdocs.org) and [`mkdocstrings`](https://mkdocstrings.github.io).
More to come.

### Misc

* Tidy up `README.md`
* Add `CHANGELOG.md`
* Add `CONTRIBUTING.md`
