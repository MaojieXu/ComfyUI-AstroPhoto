<a id="preferences"></a>

# Preferences

Preferences are settings which are persistent for every session of Siril, and
which define your prefered choices for many of the tools.

Since version 1.2.0, they are accessible both from the [user interface](preferences/preferences_gui.md)
or programatically, by using [set/get commands](preferences/preferences_command.md).

By default, the preference file is located at:

- `~/.config/siril/configX.Y.ini` (Linux)
- `%LOCALAPPADATA%\siril\configX.Y.ini` (Windows)
- `~/Library/Application Support/org.free-astro.Siril/siril/configX.Y.ini` (MacOS)

Where X and Y are major and minor release numbers.

If you wish to have multiple configuration files, you can choose which one to
start from by opening a terminal and typing:

```bash
siril -i path/to/my_other_config.ini
```

**Warning**

Siril needs to be in your path to use **siril** as in the line above.
Otherwise, use the full path to Siril binary.
