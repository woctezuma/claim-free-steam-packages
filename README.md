> [!Note]
> Code is written from scratch with MIT license at [`add-free-licenses`][repository-with-mit-license], which only relies on [tracked][luois45-gpl-repository] data.

# Free Packages

This repository contains Python code to automatically claim [free packages][steamdb-free-packages] on Steam.

## Requirements

- Install the latest version of [Python 3.X][python-download-url].
- Install the required packages:

```bash
pip install -r requirements.txt
```

## Usage

```bash
python activate_packages.py
```

The first run creates `config.json` with the IPC host, accounts, Steam username, and delays. The IPC password is never written to this file. Set the `ASF_IPC_PASSWORD` environment variable or leave it unset to enter the password through a hidden prompt. Any legacy `IPC.password` value is ignored; remove it from existing configuration files.

## Tests

```bash
python -m unittest discover -s tests -v
```

<!-- Definitions -->

[steamdb-free-packages]: <https://steamdb.info/freepackages/>
[python-download-url]: <https://www.python.org/downloads/>
[repository-with-mit-license]: <https://github.com/woctezuma/add-free-licenses>
[luois45-gpl-repository]: <https://github.com/Luois45/claim-free-steam-packages>
