# Quick start

The `examples/doc-plots` directory contains an example configuration for generating a scaling plot.
The following example uses a set of runs on `intel-intel-2task`.

:::{warning}
The repository and branch used for this example are a temporary draft location, see {doc}`/installation`.
:::

:::{note}
This page walks through one worked example.
How the configuration and the set fit together is explained in {doc}`/concepts`;
the details of each step are in {doc}`/user-guide/sets` and {doc}`/user-guide/creating-a-plot`.
The example reads from the datadump host `hambach`; the SSH setup it relies on is described in {doc}`/remote-setup`.
:::

## Prepare the example directory

From the repository root:

```shell
cd examples/doc-plots
```

All commands must be run from this directory, because the project configuration (`bennch.yaml`, or the former
`config.yaml`) is read from the current working directory.

Establish the SSH control connection to `hambach` in another terminal, as required by the example setup:

```shell
ssh hambach
```

## Create the example set

Create the example set using the UUID list below.
If this set is already cached locally, skip its creation and select it directly with
`bennch-plot set select 4e15640486d17fd2b67966b97117b9dd`.

:::{admonition} Example benchmark run UUIDs

```shell
bennch-plot set new
bennch-plot set from - <<EOF_UUIDS
03f5b56e-de8b-4e26-9601-c4480e352bd7
10513a17-bfe9-488b-b85e-8fa000f1db48
1358961d-423e-4e48-ad18-9c1ec25f0cd9
20cfe393-8ce5-48ff-8313-f5fd2872073c
28024b7c-5b35-487f-85f4-7c68b32f941c
2ef6b408-fa8e-4e37-87ed-e90b04b66356
46ed2570-1bc9-4b90-8e26-a612ca9908e3
62967832-97ba-4977-b7eb-755d3566f46d
7a72308c-e24f-48d4-ba5c-01bdd8799ae4
7bd04f26-43c7-4d33-b828-6cc25cc9fe6a
836ea21e-0073-4dfd-953b-987f93daae01
8e292285-2fae-4b1e-b698-871566330792
a1cb19fc-25e0-42cf-9795-bcdc3f5c0267
c0321133-2f6b-40f7-86cb-decbd6cb0f20
c4f7a67a-5b59-4487-a2b9-d4075e2986f5
c5117d8f-63f7-4a6e-a309-2c5b8e5ff23d
ca0b478c-5bab-4f96-b9a8-53018e21b94b
e6fe9717-22e3-4296-8957-f54ca8a3b6ea
f1c99cf5-6c8d-44d0-8ad8-6bc7c3056338
f2d05c3c-533a-480f-ab00-5954e9a90b1d
fcea89ea-fcf1-4b57-a057-797a20116742
EOF_UUIDS
```

:::

The expected set ID is `4e15640486d17fd2b67966b97117b9dd`.

## Generate the thread scaling plot

```shell
bennch-plot view save thread-scaling
```

To see which archives and extractors are accessed while the data is fetched, enable debug output for the
extraction module (see {doc}`/user-guide/debugging`):

```shell
bennch-plot --debug bennch.plot.io.tarball view save thread-scaling
```

The runs of the example set differ in the number of threads, hence the `thread-scaling` plot.
The resulting file is `thread_scaling_plot.png`.

```{figure} ../examples/doc-plots/thread_scaling_plot.png
:height: 300px
:alt: Thread scaling plot of the example set, showing wall time, real-time factor and simulation phase fractions.

Example thread scaling plot.
```
