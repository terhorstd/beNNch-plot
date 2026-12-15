# Installation

Install a Python environment manager of your choice.
Well established options are `venv`, `virtualenv`, `uv`, and `miniconda`/`mamba`.
Then install the beNNch packages for your task.

## Quickstart

Assuming a Debian/Ubuntu operating system and choosing the `virtualenv` environment manager:

```shell
sudo apt install python3-virtualenv  # only once per computer
cd your/project/directory
virtualenv venv   # once per project
source venv/bin/activate   # once per session (e.g. terminal window)
pip install -U pip   # once per new venv
pip install "bennch.plot @ git+https://github.com/rihammohamed666/bennch-plot@doc-plots"  # once per new venv
```

:::{warning}
Repositories and package names above are temporary draft locations.
:::

For other combinations please consult the corresponding web resources.

To build this documentation locally, install the `[docs]` extra as described in {doc}`/developer/building-docs`.

Next, set up access to your datadump in {doc}`/remote-setup`.
