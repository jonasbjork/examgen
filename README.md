# Karoshi Exam Generator (`examgen`)

Frågebanker och tentor lagras som YAML och versionshanteras i Git. `examgen` validerar dem och
exporterar importerbara examinationspaket. Formatet beskrivs i [doc/FORMAT.md](doc/FORMAT.md) och
projektreglerna i [AGENTS.md](AGENTS.md).

**Status:** MVP (version 0.1.0). Alla kommandon är implementerade och har automatiska tester.
Exporterna till itslearning (QTI 2.1) och Moodle (GIFT) är **inte verifierade genom import i
plattformen ännu**; se [doc/status.md](doc/status.md) och [doc/compatibility.md](doc/compatibility.md).

```bash
examgen validate examples/banks/linux-basics.yaml
examgen stats examples/exams/linux-final.yaml
examgen generate examples/exams/linux-final.yaml          # seed krävs (i tentan eller --seed)
examgen export examples/exams/linux-final.yaml -f qti21   # eller gift, markdown
examgen key examples/exams/linux-final.yaml               # lärarfacit
```

Allt programmet skapar hamnar i `output/` (ignoreras av Git) och kan återskapas från YAML-källorna.
QTI-paket, GIFT-filer och lärarfacit innehåller facit och får inte delas med studenter.

## Dokumentation

- [doc/usage.md](doc/usage.md): användarguide, kommandon, felsökning
- [doc/FORMAT.md](doc/FORMAT.md): YAML-formatet (normerande)
- [doc/compatibility.md](doc/compatibility.md): plattformskompatibilitet och importprotokoll
- [doc/status.md](doc/status.md): acceptanskriterier och kvarvarande begränsningar
- `examples/`: syntetisk exempelbank och tentor. `compat/`: testpaket för manuell import.

## Utveckling

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[dev]"
python -m pytest
ruff check .
ruff format --check .
```

## Licens

GNU General Public License version 2 (`GPL-2.0-only`), se [LICENSE](LICENSE). Licensen gäller
källkoden samt de syntetiska exemplen och testpaketen i repot, inte skarpa frågebanker.
