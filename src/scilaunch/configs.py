"""
Configuration file for `scilaunch`.

Relevant paths and links are stored in a nested dictionary, which is turned into nested `SimpleNamespace` objects
for attribute access (e.g., `path_to.templates.local.research_project`).

```python
_paths_json = {
    "templates": {
        "local": {
            "research_project": "~/.cookiecutters/research-project",
            "cookiecutterrc": f"{Path(__file__).parent}/templates/cookiecutterrc",
        },
        "remote": {"research_project": "https://github.com/SHEscher/research-project.git"},
    }
}
```
"""

# %% Imports
from pathlib import Path
from types import SimpleNamespace

# %% Config class & functions & objects  o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o

_paths_json = {
    "templates": {
        "local": {
            "research_project": "~/.cookiecutters/research-project",
            "cookiecutterrc": f"{Path(__file__).parent}/templates/cookiecutterrc",
        },
        "remote": {"research_project": "https://github.com/SHEscher/research-project.git"},
    }
}


def _to_namespace(mapping: dict) -> SimpleNamespace:
    """Turn a nested dictionary into nested `SimpleNamespace` objects for attribute access."""
    return SimpleNamespace(**{k: _to_namespace(v) if isinstance(v, dict) else v for k, v in mapping.items()})


path_to = _to_namespace(_paths_json)

# o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o >><< o END
