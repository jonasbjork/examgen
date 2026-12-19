# Status och kvarvarande begränsningar

Läget 2026-12-19, version 0.1.0 (MVP). Dokumentet skiljer **interna tester** från **verklig import i
en lärplattform**. Ingen plattformsimport har gjorts ännu.

## Acceptanskriterier (FORMAT.md §13)

| Kriterium | Status | Underlag |
|---|---|---|
| Giltig bank och tenta läses, valideras och kan genereras | Klart | `tests/test_validator.py`, `test_generator.py`, `test_examples.py` |
| Åtta frågetyper har typvalidering och poängmodell | Klart | `tests/test_models.py`, `test_scoring.py` |
| Felaktig YAML, ogiltiga alternativ och otillräckligt urval ger tydliga fel | Klart, se begränsning 3 | `tests/test_loader.py`, `test_validator.py`, `test_generator.py`, `test_cli.py` |
| Fixerat seed ger reproducerbart urval utan dubbletter | Klart | `tests/test_generator.py`, `test_markdown.py` (radera `output/` och återskapa) |
| Rättning, delpoäng, manuell bedömning och summor har enhetstester | Klart | `tests/test_scoring.py` |
| QTI-export har giltigt manifest och alla refererade filer | Klart | `tests/test_qti21.py`; IMS XSD-validering 2026-12-19 (manuell, `tools/validate_qti_xsd.py`) |
| **QTI-import verifierad i itslearning** (typ, svensk text, facit, poäng) | **Ej verifierad** | Kontrollista och protokoll i `doc/compatibility.md` väntar på testare |
| **GIFT verifierad i Moodle** | **Ej verifierad** | Kontrollista och protokoll i `doc/compatibility.md`; testerna använder en port av Moodles importregler |
| Markdown skapar separata student- och lärarversioner | Klart | `tests/test_markdown.py` (läckagetester) |
| Exportrapport över manuella inställningar och inkompatibiliteter | Klart | `*.report.txt`, testade i `test_qti21.py`, `test_gift.py`, `test_markdown.py` |

## Kvalitetskontroller

- `python -m pytest`: 239 tester passerar.
- `ruff check .` och `ruff format --check .`: rena.
- Wheel byggt med `pip wheel .`, installerat i en ren venv och kört mot kopierade exempel: samma artefakt-ID som i utvecklingsmiljön, alla kommandon fungerar.
- IMS XSD-validering av `compat/itslearning` efter sista ändringen: manifest, test och alla 11 items godkända.

## Kvarvarande begränsningar

1. **Ingen verklig plattformsimport.** Det är kvar för både itslearning och Moodle. QTI-uppgifter som
   är gissningar tills import har gjorts: maxpoäng som både `normalMaximum` och `MAXSCORE`, provtid
   som `timeLimits`, jämförelse av textsvar utan trimning.
2. **`scoring: partial` stöds inte av QTI-exporten** (beslut). Frågor med `partial` måste ändras till
   `all_or_nothing` för QTI, och GIFT kräver tvärtom `partial` för flerval och matchning. Samma
   fråga kan därför inte alltid exporteras till båda.
3. **Överlappande urvalsregler kan misslyckas för vissa seed.** Reglerna körs uppifrån och ned med
   slumpade val; `validate` kontrollerar bara nödvändiga villkor. Felet anger regel, efterfrågat och
   tillgängligt antal. En urvalsalgoritm som alltid hittar en lösning när en finns skulle ändra
   specens semantik och kräver ett beslut.
4. **Felpositioner:** semantiska fel anger fråge-ID och fält men inte YAML-radnummer.
5. **Likvärdiga varianter:** reglerna ger inte garanterat lika totalpoäng mellan seed.
6. **QTI:** bilder stöds inte, `true_false` kräver språk `sv` eller `en`, textsvar trimmas inte av
   plattformen, tentainställningar importeras inte automatiskt.
7. **GIFT:** ordering kan inte exporteras, poäng per fråga finns inte i formatet, en lucka per
   fråga, textsvar är alltid skiftlägesokänsliga. Se `doc/compatibility.md`.
8. **Markdown:** ingen PDF/HTML-rendering (utanför MVP).
9. **Obesvarad essä** får 0 poäng direkt (beslut i FORMAT.md §8); FORMAT.md saknade regel.
10. **Manifest:** `export` och `key` använder det senast skrivna manifestet om `--manifest` inte anges.
11. **Licens:** GPL v2 (`GPL-2.0-only`), beslutad av projektägaren 2026-12-19 och angiven i
    `pyproject.toml`. Gäller källkod, exempel och testpaket; skarpa frågebanker ingår inte.
12. Utvecklat och testat på Python 3.15.2 (macOS); kravet är 3.12+, men det är inte provat på 3.12–3.14 eller Linux.

## Genomförda faser

| Fas | Innehåll |
|---|---|
| 1 | Paket, CLI, säker YAML 1.2-inläsning |
| 2 | Datamodell, validering, JSON Schema |
| 3 | Urval, manifest, poängregler, `stats`, `generate` |
| 4 | QTI 2.1-export, kompatibilitetspaket för itslearning |
| 5 | Markdown (student), lärarfacit, rapporter |
| 6 | GIFT-export, kompatibilitetspaket för Moodle |
| 7 | Exempel, dokumentation, slutkontroll |
