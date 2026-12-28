[**◈ C1CAD4**](https://github.com/c1cad4)　/　`SYSTEM`　/　`TOOLING`

# cybOS

**Choose a cybOS component and reproduce its development environment.**

[Desktop](https://github.com/c1cad4/CybOS-demo) runs the native interface. [CybCore](https://github.com/c1cad4/CybCore) serves agents and memory. This repository tracks their dependencies, commands and pinned revisions.

### Start with the local API

Use Python 3.12+ and Git. Setup creates sibling directories beside this checkout. See [prerequisites](docs/INSTALL.md) before running it.

```sh
python3 cyb.py setup --profile core
python3 cyb.py doctor --profile core
python3 cyb.py test --profile core
python3 cyb.py run
```

**Farm pilot** · `python3 cyb.py check-farm` runs the [farm and Telegram checks](docs/INSTALL.md#проверка-заказов-фермы) on two pinned revisions. It covers stock, consent, handovers, two-user isolation, GUARD, prices and Sunday delivery with synthetic data. Requires Node.js 24+.

**Hive pilot** · Run `python3 cyb.py check-hives` with Node.js 24+ to try two agents requesting five of four available hives. The [simulation](docs/INSTALL.md#проверка-бронирования-ульев) fetches two pinned candidates into temporary directories and uses test inventory.

**Explore first** · Run `python3 cyb.py serve cybOS --port 8004` to browse the project map. For desktop setup use `--profile desktop`, then `python3 cyb.py run CybOS-demo`.

---

[Catalog](ecosystem.json) · [Pins](ecosystem.lock.json) · [Architecture](docs/ARCHITECTURE.md) · [Contributing](CONTRIBUTING.md) · [License](LICENSE)
