# pyscript

- **Scriptable:** yes
- **Command index:** [Commands](../Commands.md)

```text
pyscript [-async] scriptname.py [script_argv]
```

Executes a Siril python script

An optional argument **-async** may be provided. If it is provided it **must** be the first argument. This allows the script launched by pyscript to run in the background without blocking a script that calls it. This is expected to be useful for launcher-type scripts. The default is for the script to block until completion if pyscript is run as part of a script, but not to block if run from the GUI command entry (so the -async argument makes no difference when running like that).

The script name must be provided next (or first, if **-async** is not provided). If it is not found in the current working directory, the user-defined script paths specified in Preferences and the local siril-scripts repository will be searched. All subsequent arguments will be treated as script arguments and passed to the script as its argument vector. Note that the specific script must incorporate support for reading input from the argument vector
