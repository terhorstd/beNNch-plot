# Architecture

This page gives the developer's view on the structure of beNNch-plot.
For building this documentation see {doc}`/developer/building-docs`.

## Clean Architecture

The structure follows Uncle Bob's "Clean Architecture".

* All calls and dependencies between the dashed boxes ("components") point _towards "core"_.
* Data structures (DS) and interfaces define architectural boundaries.
* Every line labeled "implements" offers the possibility to have different classes that can do the job (see
  {abbr}`LSP (Liskov Substitution Principle)`).
  For example, different plot libraries or data exporters can show the same scaling data without any knowledge
  about how it was calculated.

## Component overview

```{uml}
!include <C4/C4_Component>

HIDE_STEREOTYPE()

Boundary(controller, "Controller") {
    Component(bennch, "bennch-plot", $techn="e.g. CLI")
    Component(transform, "transform", $techn="interface")
}

Boundary(core, "Core") {
    Component(extractor,"extractor")
    Component(io, "io", $techn="interface")
    Component(cache, "Cache", $techn="interface")
    Component(datafetch, "get_variables")
    Component(uuidset, "UuidSet", $techn="DS")
    Component(setscache, "UuidSet\ncache")
    Component(opaqdata, "Opaque\nData", $techn="DS")
}

Boundary(presenter, "Presentation") {
    Component(scaling, "scaling")
    ' "requires = []\ndef calculate(extracted):\n  …\n  return scalingdata")
    Component(scaling_data, "scaling\ndata-model")
    Component(scaling_vm, "scaling\nview-model", $techn="interface")
}
Boundary(view, "View") {
    Component(plot, "MplPlot", $descr="def view(data):\n  plt.plot(data)")
    Component(csv, "CSV", $descr="def view(data):\n  csvwriter.write(data)")
    Component(json, "JSON", $descr="def view(data):\n  json.dump(data)")
}
Boundary(backend, "Data Back-end", $descr="definition of data-dump\n(e.g. ssh remote folder)") {
    Component(tar, "io.tarfile")
    ComponentDb(uuid, "<uuid>.tgz", $techn="data blob")
}
Boundary(cache_component, "Local Cache", $descr="some cache structure (e.g.\n$XDG_CACHE_HOME/sets/v1.0-md5)") {
    Component(yamlcache, "YAML\ncache")
    'Component(mongocache, "MongoDB\ncache")
    ComponentDb(setyaml, "sets.yaml", $techn="data blob")
}
' core
Rel_D(extractor, io, "calls")
Rel_R(bennch, datafetch, "request data")
Rel_R(bennch, setscache, "requests")
Rel_L(datafetch, extractor, "calls")
Rel_D(datafetch, cache, "")
Rel_D(setscache, cache, "calls")
Lay_R(controller, core)
Rel_D(setscache, uuidset, "")
' backend
Rel_U(tar, io, "implements")
Rel_U(tar, opaqdata, "")
Rel_D(tar, uuid, "searches\n[ssh]")
' cache
Rel_U(yamlcache, cache, "implements")
'Rel_U(mongocache, cache, "")
Rel_U(yamlcache, uuidset, "")
Rel_U(setyaml, yamlcache, "")
Rel_U(scaling, transform, "implements")
' presenters
Rel_D(scaling, scaling_data, "produces")
Rel_D(scaling, scaling_vm, "calls")
Rel_U(scaling_vm, scaling_data, "uses")
Rel_U(plot, scaling_vm, "")
Rel_U(csv, scaling_vm, "implements")
Rel_U(json, scaling_vm, "")
Rel_D(bennch, transform, "call (user) functions")
Lay_R(plot, csv)
Lay_R(csv, json)
Lay_R(io, cache)

Lay_R(datafetch, setscache)
Lay_R(cache, uuidset)
Lay_L(io, opaqdata)

Rel_D(extractor, opaqdata, "")
```

## Package layout

`bennch.plot` is a namespace package in the `bennch` namespace:
there is no `__init__.py` in `src/bennch`, so other distributions can contribute packages to the same `bennch`
namespace.

## Plot definitions and loading

Plots are named plot definitions (`bennch.plot.view.definition.PlotDefinition`) found by name in an ordered list of
sources: the `views` of `bennch.yaml` (default `./` and `./plots`), the `views` of the per-user config and
`bennch.plot.builtins` (ADR 0003; see {doc}`/user-guide/extending` for the user view).

```{uml}
@startuml
skinparam componentStyle rectangle
[cli.view\n(view list / save / sources / add-…)] as cliview
[view.sources\nPlotSourceManager] as manager
[plotter.Plotter\nfetch, render, save] as plotter
[io.classes\nPlotResolver] as classes
[io.config\nbennch.yaml, user config] as config
[FileSource\npath: sources] as files
[PackageSource\nmodule: sources, builtins] as packages
[view.definition\nPlotDefinition, RenderedPlot] as defn
[io.tarball\nget_variables] as io

cliview --> manager : sources, resolver,\nadd/remove source
manager --> config : load_configs,\nedit_views
manager --> classes : configured_sources,\nPlotResolver
manager ..> classes : find(name)
classes --> files
classes --> packages
cliview --> plotter : plot(definition)
plotter --> io : required variables
plotter --> defn : render
@enduml
```

* `view.definition` does not depend on `io`; the `Plotter` fetches the data and passes plain values.
* `view.sources.PlotSourceManager` owns the plot sources: their lookup order, the `PlotResolver` over them and the
  setup operations that change the `views` of `bennch.yaml`. `io.classes` only finds and loads plot classes by
  name; `plotter` only fetches their data, draws and saves the plot; `cli.view` is a thin layer that parses
  arguments and presents results.
* `Plotter.render` creates the figure, calls `render(ax, values)` to draw the plot, adds the set ID and builds the
  `PlotMetadata`; `Plotter.save` writes the resulting `RenderedPlot` in the requested format.
* User files are inspected statically (`io.classes.files.scan_file`) and imported with
  `importlib.util.spec_from_file_location` under unique module names, without changing `sys.path`.
