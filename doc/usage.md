# Användarguide

`examgen` skapar tentor ur återanvändbara frågebanker. Allt källmaterial är YAML i Git; allt som
programmet skapar hamnar i `output/` och kan återskapas från källorna. Formatet beskrivs i
[FORMAT.md](FORMAT.md) och plattformskompatibilitet i [compatibility.md](compatibility.md).

## Installation

Kräver Python 3.12 eller senare.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[dev]"
examgen --version
```

## Arbetsflöde

```bash
examgen validate examples/banks/linux-basics.yaml      # 1. kontrollera källorna
examgen stats examples/exams/linux-final.yaml          # 2. se vad som finns och vad tentan efterfrågar
examgen generate examples/exams/linux-final.yaml       # 3. dra urvalet, spara manifest
examgen export examples/exams/linux-final.yaml -f qti21      # 4a. paket för itslearning
examgen export examples/exams/linux-final.yaml -f markdown   # 4b. studentversion utan facit
examgen key examples/exams/linux-final.yaml                  # 5. lärarfacit
```

`generate` skriver ett **urvalsmanifest** (`output/<tenta-id>/<artefakt-id>.manifest.json`). Alla
senare kommandon läser manifestet och drar aldrig något nytt slumpmässigt urval, så studentversion,
QTI-paket och facit för samma variant hör alltid ihop. Ändras tentan eller en bank efteråt avvisas
manifestet med uppmaningen att köra `generate` igen.

En omtenta är samma urvalsregler med ett annat seed (se `examples/exams/linux-retake.yaml`).
Varianterna är likvärdiga i urvalsreglerna men **inte garanterat lika i totalpoäng**; kontrollera
poängsumman i utskriften från `generate`.

## Kommandon

| Kommando | Funktion |
|---|---|
| `examgen validate FILE` | Validerar en bank eller tenta, inklusive refererade banker. Exitkod 1 vid fel. |
| `examgen stats FILE` | Fördelning av typer, kategorier och svårighet, poäng, svarstid och urvalsreglernas träffar. |
| `examgen generate FILE [--seed N] [-o DIR]` | Skapar en variant. Seed krävs, antingen här eller som `settings.seed`; `--seed` har företräde. |
| `examgen export FILE -f qti21\|gift\|markdown [--manifest P] [-o DIR]` | Exporterar den genererade varianten och skriver en exportrapport. |
| `examgen key FILE [--manifest P] [-o DIR]` | Lärarfacit i Markdown. |

Gemensamma alternativ: `--root DIR` anger projektroten som refererade banker måste ligga inom
(standard: närmaste katalog med `.git` eller `pyproject.toml`), och `-o/--output` anger utkatalog
(standard `<projektrot>/output/<tenta-id>`). Alla kommandon har `--help`.

## Vad som skapas

| Fil | Innehåll | Dela med studerande? |
|---|---|---|
| `*.manifest.json` | Urval, ordning, seed, indatahash | Nej |
| `*.qti21.zip` | QTI 2.1-paket med facit | **Nej** |
| `*.gift.txt` | GIFT-fil med facit | **Nej** |
| `*.student.md` | Studentversion utan facit | Ja |
| `*.key.md` | Lärarfacit med kriterier och modellsvar | **Nej** |
| `*.<format>.report.txt` | Manuella åtgärder och kända skillnader | Nej |

Rapporten säger vad som måste ställas in manuellt i plattformen (provtid, försök, betygsgränser,
poäng i Moodle, manuell bedömning av essäer). Importera i itslearnings ordinarie testverktyg, inte
som SCORM.

## Vilka frågor kan exporteras vart?

Exporten är strikt: en fråga som inte kan återges med samma poängregel avbryter exporten och
listas, i stället för att ändras tyst.

| Frågetyp | QTI 2.1 | GIFT | Markdown |
|---|---|---|---|
| `single_choice` | ja | ja | ja |
| `multiple_choice` | `all_or_nothing` | `partial` (2–10 eller 20 rätta) | ja |
| `true_false` | ja (`sv`, `en`) | ja | ja |
| `short_answer` | ja | `case_sensitive: false` | ja |
| `essay` | ja (manuell bedömning) | ja (manuell bedömning) | ja |
| `fill_blank` | `all_or_nothing` | en lucka, `case_sensitive: false` | ja |
| `matching` | `all_or_nothing` | `partial` | ja |
| `ordering` | `all_or_nothing` | nej | ja |

Standardvärdet för `scoring` är `partial` på `fill_blank` och `matching`. Skriv alltså
`scoring: all_or_nothing` på dem för att kunna exportera till QTI. Det som inte kan exporteras till
ett format kan fortfarande användas i de andra.

## Skriva frågor

- Fråge-ID:n är stabila och unika över alla banker som används tillsammans. Alternativ-ID:n (`a`, `b`, …) styr facit, aldrig positionen.
- Text som YAML kan tolka som tal, datum eller boolean ska citeras: `"53"`, `"true"`, `"1.0.0"`. Använd citattecken även när ett värde innehåller `: `.
- Skriv kod i backticks eller kodblock. Rå HTML tillåts inte.
- Luckor skrivs `{{namn}}` i frågetexten. Text i kod ignoreras.

## Vanliga fel

| Meddelande | Orsak |
|---|---|
| `invalid YAML: mapping values are not allowed here` | Kolon i ett oquotat värde. Citera värdet. |
| `duplicate key 'x'` | Samma nyckel två gånger i samma objekt. |
| `Input should be a valid string` | Ett tal eller en boolean där text krävs, t.ex. `correct: [53]`. Citera. |
| `a seed is required` | Tentan saknar `settings.seed` och `--seed` angavs inte. |
| `selection[N] (...): asks for X questions, only Y available` | Urvalsregel N hittar för få oanvända frågor. Överlappande regler kan ge fel för vissa seed; lägg de mest begränsande reglerna först eller byt seed. |
| `... have changed since the manifest was made` | Tenta eller bank har ändrats efter `generate`. Kör `generate` igen. |
| `no manifest in ...` | `generate` har inte körts, eller `output/` har raderats. |
| `cannot export to QTI 2.1` / `... GIFT` | Frågan kan inte återges med sin poängregel; meddelandet säger vad som ska ändras. |

## Säkerhet

Frågebanker, facit, manifest och exportpaket kan vara känsligt examinationsmaterial. Förvara skarpa
banker i privata repositorier; att `output/` ignoreras i Git är inget sekretesskydd för material som
redan är incheckat. YAML laddas med en säker loader utan taggar, aliaser eller dubblettnycklar, och
sökvägar som lämnar projektroten avvisas. Inget material skickas till externa tjänster.
