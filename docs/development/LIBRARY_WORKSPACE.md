# Working on the library alongside

The integration fetches and parses catalog pages through
[`aiopolaris-powerpac`](https://github.com/apaperclip/aiopolaris_powerpac), a separate repository with its own
releases. The dev container can mount that repository's working copy next to this one, so a library change can be tried
in Home Assistant before it is released. Without it, everything works as before against the version on PyPI.

## Setting it up

1. **On the machine that runs Docker** — with VS Code's Remote-SSH, that is the SSH host, not your own computer — add
   the library's folder to `~/.profile` (or `~/.bash_profile` where it exists):

   ```bash
   export POLARIS_LIB_DIR="$HOME/<path to>/aiopolaris_powerpac"
   ```

2. Make VS Code read it: with Remote-SSH, run **Remote-SSH: Kill VS Code Server on Host…** and reconnect; locally,
   quit VS Code and start it again. `echo $POLARIS_LIB_DIR` in a terminal **on that machine** shows the path.
3. Run **Dev Containers: Rebuild Container**. A plain reopen does not apply a new mount.
4. Optionally open **File → Open Workspace from File…** → `polaris_powerpac.code-workspace` to see both repositories
   side by side, each with its own Git and search.

The path never reaches the repository: `.devcontainer/project-feature/devcontainer-feature.json` holds only the
variable's name, and the library always appears at `/workspaces/aiopolaris_powerpac` in the container.

> [!WARNING]
> The container does not start while `POLARIS_LIB_DIR` is unset or names a folder that does not exist — Docker
> refuses the mount. Set the variable, or remove the mount entry from the feature file for a container without the
> library.

## What the container does with it

| Where                                     | What                                                                                                                        |
| ----------------------------------------- | --------------------------------------------------------------------------------------------------------------------------- |
| `.devcontainer/hooks/post-create.post.sh` | runs `script/library setup` when the container is created                                                                   |
| `script/library setup`                    | pins the container's tools (`uv`, `rg`, …) for every folder, so they also work in the library's, and syncs its environment  |
| `script/hooks/setup/bootstrap.post.sh`    | installs the working copy editable into Home Assistant's environment, within Home Assistant's own package constraints       |
| `script/hooks/develop.pre.sh`             | starts Home Assistant with `--skip-pip-packages aiopolaris-powerpac`, so it does not install the PyPI release over the copy |

The library's own tools run in `~/.venvs/aiopolaris_powerpac`, outside the working copy and outside Home Assistant's
environment: the library's `.venv` on the host is never touched, and its ruff, mypy and pytest versions come from its
own `uv.lock`.

## Daily use

```bash
script/library check   # the library's CI: lint, strict mypy, tests with the 95 % coverage gate
script/library test    # only the tests
script/develop         # Home Assistant, running the library working copy
script/test            # the integration's tests, also against the working copy
```

Commit and push each repository on its own; the library's `fixtures/` folder holds real account pages and stays out of
both repositories.

## What to keep in mind

- **CI always installs the release pinned in `manifest.json` and `requirements.txt`.** When the integration starts
  using a library change that is not released yet, local tests pass and CI fails until the release is pinned.
- **A library dependency outside Home Assistant's constraints** stops the editable install with a warning, and the
  PyPI version stays. A real Home Assistant would refuse the same conflict.
- **Only the active Home Assistant environment** gets the editable copy; another one from `HA_ENVS` keeps PyPI.
- **After a requirements change,** `script/setup/bootstrap` reinstalls the PyPI pin and its hook installs the working
  copy again.
