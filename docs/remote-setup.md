# Remote systems setup

The main source of data is a joint definition of a *data-dump*. Any workflow producing benchmark runs can just drop uniquely named `<uuid>.tgz` files there and the group can use those runs as input for plots.
This page describes how to configure the SSH access to that system and how to tell beNNch-plot where the datadump is located.

See {doc}`/concepts` for the meaning of the terms used here.

### Configuring remote sources

Ask your group for the agreed-upon central data storage and configure `host` and `path` in your `config.yaml` accordingly.

  ```yaml
  source:
    host: mycluster
    path: /some/path/to/bennch-datadump
  ```

For this to work, it is important that any configuration needed to `ssh` into the location is known to SSH without requiring to specify more parameters on the command-line. To avoid entering passwords and second-factors for every query it is advisable to setup a `ControlChannel`. This tells SSH to re-use an existing connection whenever new connections to the same host are created. Edit (or create) your `~/.ssh/config` and add a section with the host alias that you used above.

```ini
Host mycluster
	Hostname cluster.inst.fz-juelich.de
	User yourusername
	ControlMaster auto
	ControlPath ~/.ssh/socket-%l-to-%r@%h:%p
	IdentityFile ~/.ssh/id_ec25519
	IdentitiesOnly yes
```

Replace the value of `Hostname` and `User` with values from your setup. The other configurations and more possible options are listed in [`man ssh-config`]; adapt to your situation. Interesting options may be `ProxyJump` or `AddKeysToAgent confirm`.

## Test your SSH setup

Test your setup by manually establishing a connection:
1. ```shell=
   ssh mycluster
   ```
   SSH will ask for your credentials, you may need other authentication factors, but no extra command-line options must be necessary.
2. When this works, keep the window open and open another terminal window. In the second terminal `ssh mycluster` should connect without further interaction.

[`man ssh-config`]: https://www.man7.org/linux/man-pages/man5/ssh_config.5.html


## Where to go from here

[Create a plot](/user-guide/creating-a-plot.md) by defining required variables and calling a plot method of your choice.
