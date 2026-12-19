# AGENTS.md — Karoshi Exam Generator

## 1. Projektöversikt

**Projektnamn:** Karoshi Exam Generator  
**Organisation:** Karoshi AB  
**CLI-namn:** `examgen`  
**Status:** MVP implementerad (version 0.1.0). Import i itslearning och Moodle är ännu inte verifierad; se [doc/status.md](doc/status.md).  
**Primär formatspecifikation:** [FORMAT.md](doc/FORMAT.md)

Karoshi Exam Generator är ett plattformsoberoende verktyg för att skapa, validera, versionshantera och exportera frågebanker och tentor.

Projektet är avsett för utbildare, i första hand inom yrkeshögskolan. Karoshi AB undervisar bland annat inom Linux, nätverk, cybersäkerhet, DevOps, containrar, Kubernetes, OpenShift/OKD och identitets- och åtkomsthantering. Samma examinationsmaterial ska kunna återanvändas mellan utbildningar och skolor som använder olika lärplattformar.

Frågor och tentamensdefinitioner lagras i YAML och hanteras som vanlig källkod i Git. Ett lokalt CLI ska kunna generera importerbara examinationspaket, facit och lärarrapporter utan att materialet behöver skrivas in manuellt i varje lärplattform.

### Ursprung och verifierad status

Ett första fristående QTI 2.1-paket med tio svenska Linuxfrågor och totalt 20 poäng skapades och provades i itslearning. Projektägaren rapporterade att importen såg ut att stämma. Detta motiverar QTI 2.1 som första prioritet.

Detta är inte en fullständig kompatibilitetsverifiering. En generell exporterare, YAML-parser, datamodell, generator och testsvit återstår att implementera. Påstå inte att funktioner är färdiga eller att samtliga frågetyper och poängregler fungerar i en viss plattform utan verifiering.

## 2. Primärt mål

Göra det möjligt att gå från en återanvändbar frågebank till en färdig tenta genom några få kommandon:

```bash
examgen validate banks/linux.yaml
examgen stats banks/linux.yaml
examgen generate exams/linux-final.yaml --seed 20261219
examgen export exams/linux-final.yaml --format qti21
examgen key exams/linux-final.yaml
```

Den skapade QTI-filen importeras i itslearnings ordinarie testverktyg, inte som en SCORM-resurs.

Verktyget ska också kunna skapa flera likvärdiga tentamensvarianter och omtentor utifrån samma frågebank, med urval baserat på ämnen, svårighetsgrad och kursmål.

## 3. Instruktioner till utvecklingsagenter

- Läs alltid `AGENTS.md` och `doc/FORMAT.md` innan du påbörjar utvecklingsarbete.
- `FORMAT.md` är den normerande specifikationen för YAML-format, datatyper, poängregler och exportpolicy. Dokumenten ska läsas tillsammans.
- Vid konflikt mellan specifikation, kod och test: identifiera skillnaden, bevara användarens avsedda funktionalitet och lös den uttryckligen. Ändra inte formatets semantik i tysthet.
- Inspektera det faktiska repositoriet innan arbete påbörjas. Projektstrukturen nedan är en målbild, inte bevis på att filerna redan finns.
- Implementera projektet inkrementellt i små, testbara steg.
- Prioritera korrekthet, läsbarhet, reproducerbarhet och pedagogisk användbarhet framför onödig komplexitet.
- Lägg tester till ny eller ändrad funktionalitet. Kör relevanta tester innan arbetet avslutas.
- Dokumentera genomförda ändringar, kvarvarande begränsningar och testresultat. Skilj interna tester från faktisk import i en lärplattform.
- Skapa inte nya externa tjänster, databaser, AI-beroenden eller molninfrastruktur utan ett uttryckligt behov och projektägarens godkännande.
- Ändra inte befintliga frågebanker, tentor, poänggränser eller kursmål utan uttryckligt uppdrag.
- Använd inte riktiga, sekretessbelagda tentor, facit eller studentuppgifter i publika exempel och testfixturer.
- Om en fråga om examinationens pedagogiska innehåll eller poängsättning är oklar, be projektägaren förtydliga istället för att hitta på krav.

## 4. Omfattning

### MVP

- Lokalt Pythonbaserat kommandoradsverktyg.
- Säker inläsning av YAML 1.2.
- Stöd för separata frågebanker och tentamensdefinitioner.
- Datavalidering med tydliga felmeddelanden.
- Åtta definierade frågetyper.
- Pedagogisk metadata: kategori, svårighetsgrad, Blooms taxonomi, kursmål, taggar och uppskattad svarstid.
- Frågeurval utan dubbletter, med möjlighet att ange seed.
- Poängmodell med stöd för automatisk och manuell bedömning.
- Export till QTI 2.1, GIFT och Markdown.
- Separat facit, studentversion och export-/lärarrapport.
- Automatiserad testsvit och användardokumentation.

### Inte del av MVP

- Webbapplikation, fleranvändarstöd, inloggning och databas.
- Direktintegration mot lärplattformarnas API:er.
- Automatisk AI-generering eller AI-bedömning av svar.
- Genomförande, övervakning eller administrering av riktiga tentor.
- PDF-, HTML-, JSON- och SCORM-export som fullt stödda CLI-format.
- Bild-, ljud- och videofrågor.
- Automatisk synkronisering av studentresultat.

Dessa funktioner kan utvärderas senare. Lägg inte till dem på bekostnad av MVP.

## 5. Teknik och utvecklingsprinciper

| Område | Föreslagen teknik |
|---|---|
| Språk | Python 3.12 eller senare |
| Paketering | `pyproject.toml`, src-layout, konsolskript `examgen` |
| YAML | PyYAML med säker loader, strikt dubblettkontroll och anpassad YAML 1.2-typning |
| Validering | Pydantic v2 och JSON Schema |
| Kommandorad | Typer |
| Tester | pytest |
| Kodkvalitet | Ruff för lint och formatering |
| XML/ZIP | Pythons standardbibliotek och etablerade bibliotek om det behövs för säker schemavalidering |
| Versionshantering | Git |

Verktyget ska kunna köras lokalt på macOS och Linux. Håll kärnan oberoende av operativsystemet och beroenden på ett minimum. Använd inga hårdkodade absoluta sökvägar. En aktuell Python-miljö och versionshanterade beroenden ska räcka för installation.

Skriv kod, modulnamn och identifierare på engelska. Använd typannoteringar, små funktioner, tydliga gränssnitt och ändamålsenliga kommentarer. Svenska är primärt språk för exempel och pedagogiskt innehåll, med korrekt UTF-8-hantering.

Föreslagen lokal utvecklingsrutin när projektet har initialiserats:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[dev]"
python -m pytest
ruff check .
ruff format --check .
```

Konfigurera utvecklingsberoenden och verktyg i `pyproject.toml` innan dessa kommandon anges som fungerande i README.

## 6. Projektstruktur

```text
karoshi-examgen/
├── README.md
├── AGENTS.md
├── doc/
│   └── FORMAT.md
├── pyproject.toml
├── .gitignore
├── schemas/
│   ├── question-bank.schema.json
│   └── exam.schema.json
├── src/
│   └── examgen/
│       ├── __init__.py
│       ├── cli.py
│       ├── models.py
│       ├── loader.py
│       ├── validator.py
│       ├── generator.py
│       ├── scoring.py
│       ├── reporting.py
│       └── exporters/
│           ├── __init__.py
│           ├── qti21.py
│           ├── gift.py
│           └── markdown.py
├── banks/
│   ├── linux.yaml
│   ├── networking.yaml
│   ├── podman.yaml
│   ├── openshift.yaml
│   └── keycloak.yaml
├── exams/
│   ├── linux-final.yaml
│   └── linux-retake.yaml
├── tests/
│   ├── fixtures/
│   ├── test_loader.py
│   ├── test_models.py
│   ├── test_validator.py
│   ├── test_generator.py
│   ├── test_scoring.py
│   ├── test_qti21.py
│   ├── test_gift.py
│   ├── test_markdown.py
│   └── test_cli.py
└── output/
```

Strukturen får förenklas eller utvecklas när det finns goda skäl. Håll dock domänmodellen och exportörerna separerade.

### Modulansvar

| Modul | Ansvar |
|---|---|
| loader | Säker YAML-inläsning, fil- och sökvägshantering. |
| models | Typade modeller för banker, tentor, frågetyper och inställningar. |
| validator | Referensintegritet, poängsummor och semantiska regler. |
| generator | Frågeurval, ordning, seed, urvalsmanifest och tentamensvariant. |
| scoring | Plattformsoberoende poängregler och beräkning utifrån typspecifika svar. |
| reporting | Statistik, facit och exportrapporter. |
| exporters | Konvertering av den färdiga tentamensmodellen till externa format. |
| cli | Kommandon, argument, felhantering och exitkoder. |

CLI ska anropa kärnmoduler, inte själv innehålla logik för validering, slumpurval eller XML-generering.

## 7. Datamodell och format

YAML är projektets enda normerande källformat. QTI, GIFT och andra exportformat är härledda artefakter.

Två typer av YAML-dokument stöds:

1. **Frågebank:** metadata i `bank` och frågorna i `questions`.
2. **Tentamensdefinition:** metadata i `exam`, samt antingen frågor i `questions` eller källbanker i `banks` och urvalsregler i `selection`.

Båda använder `schema_version: 1`.

```yaml
schema_version: 1
bank:
  id: linux-administration
  title: Linuxadministration
  language: sv-SE

questions:
  - id: LIN-001
    type: single_choice
    points: 2
    category: filesystems
    difficulty: basic
    question: Vilket kommando visar aktuell arbetskatalog?
    options:
      - id: a
        text: ls
      - id: b
        text: pwd
      - id: c
        text: whoami
    correct: b
```

### Frågetyper

- `single_choice`
- `multiple_choice`
- `true_false`
- `short_answer`
- `essay`
- `fill_blank`
- `matching`
- `ordering`

Alla typer, deras obligatoriska och valfria fält, valideringsregler och poängmodeller finns i `FORMAT.md`.

Använd stabila fråge-ID:n och alternativ-ID:n. Utgå aldrig från ett svarsalternativs position när facit skapas. Markdown, svenska tecken, kodexempel och XML-specialtecken ska hanteras korrekt.

JSON Schema och Pydantic-modeller ska hållas synkroniserade med `FORMAT.md`. Semantiska regler som inte kan uttryckas i JSON Schema implementeras i separat valideringslogik.

## 8. Tentamensgenerering

Generatorn ska kunna:

- Läsa flera frågebanker från samma projekt.
- Kontrollera unika fråge-ID:n.
- Filtrera frågor på kategori, frågetyp, svårighetsgrad, Blooms taxonomi, taggar och kursmål.
- Välja exakt det antal frågor tentamensdefinitionen anger.
- Avbryta med ett tydligt fel när urvalskraven inte går att uppfylla.
- Undvika dubbletter mellan överlappande urvalsregler.
- Använda deterministisk sortering och en lokal slumptalsgenerator.
- Beräkna total maxpoäng och uppskattad svarstid när relevanta värden finns.
- Spara ett privat urvalsmanifest så att en viss tentamensvariant kan återskapas.

Urvalsregler ska följas enligt `FORMAT.md`, inklusive ordningen för reglerna. Ett fixerat seed med samma indata och generatorversion ska ge samma valda frågor och ordning.

Alla exporter av samma tentamensvariant, inklusive facit, ska baseras på det redan skapade urvalsmanifestet. En export får inte göra ett nytt slumpmässigt urval i bakgrunden. Om ett manifest saknas, är föråldrat eller inte motsvarar indata ska verktyget ge ett tydligt fel eller kräva ny generering. Självständiga tentor utan urval kan exporteras direkt, förutsatt att samma ordning bevaras för studentversion och facit.

## 9. CLI-kontrakt

| Kommando | Funktion |
|---|---|
| `examgen validate FILE` | Validera frågebank eller tenta. |
| `examgen stats FILE` | Visa fördelning av frågetyper, kategorier och svårighetsgrad samt poäng. |
| `examgen generate FILE [--seed N]` | Generera en tentamensvariant och spara dess urvalsmanifest. |
| `examgen export FILE --format qti21` | Skapa QTI 2.1 ZIP-paket. |
| `examgen export FILE --format gift` | Skapa GIFT-fil. |
| `examgen export FILE --format markdown` | Exportera studentversion i Markdown. |
| `examgen key FILE` | Skapa separat lärarfacit. |

Varje kommando ska ha hjälputskrift. Stöd användarstyrd utdata via ett konsekvent CLI-alternativ, exempelvis `--output`, där relevant.

Exitkod 0 betyder att kommandot lyckades. Valideringsfel, saknade filer och misslyckad export ska ge en positiv exitkod samt ett begripligt felmeddelande. Skriv inte ut privata facit i loggar eller felmeddelanden.

## 10. Exportstrategi

### QTI 2.1 — första prioritet

Skapa ett IMS QTI 2.1-paket i ZIP-format med manifest i arkivets rot och tydliga referenser mellan bedömning och frågor.

```text
linux-final.zip
├── imsmanifest.xml
├── assessment.xml
└── items/
    ├── LIN-001.xml
    └── LIN-002.xml
```

XML ska skapas med XML-bibliotek, inte genom osäker strängkonkatenering. Kontrollera namespaces, resurs-ID:n, arkivreferenser, svarsalternativ, facit och poäng. Validera med relevanta QTI-/IMS-scheman när de finns tillgängliga.

Det slutgiltiga acceptanstestet är import till itslearnings testverktyg. För varje frågetyp och stödd poängvariant ska projektägaren eller en behörig testare kunna verifiera:

- Antal importerade frågor och korrekt frågetyp.
- Frågetext, kodblock och svenska tecken.
- Alternativ, korrekt facit och maxpoäng.
- Bedömning av rätt, felaktiga, partiella och uteblivna svar.
- Manuell bedömning av essäfrågor.
- Vilka tentamensinställningar som kräver manuell konfiguration.

### GIFT

GIFT-exporten ska rikta sig till Moodle. Implementera de frågetyper som formatet kan återge utan betydelseförlust. Hantera reserverade specialtecken, kodexempel och korrekt svarssyntax. Verifiera med verklig import i Moodle innan kompatibilitet påstås.

### Markdown

Skapa en studentversion med frågetext och svarsalternativ utan facit. Skapa separat lärarversion med korrekta svar, poäng, förklaringar och bedömningsanvisningar.

### Exportpolicy

Strikt export är standard. En fråga eller poängregel som inte kan återges korrekt får inte förändras tyst. Avbryt och förklara begränsningen.

Inställningar och metadata som inte stöds av målformatet ska redovisas tydligt i exportrapporten, inklusive manuella åtgärder. Dokumentera den verifierade kompatibiliteten per frågetyp, poängregel, plattform och testad version där sådan information är känd.

## 11. Informationssäkerhet och integritet

- Frågebanker, facit, QTI- och GIFT-paket, privata urvalsmanifest och lärarrapporter kan innehålla känsligt examinationsmaterial.
- QTI/GIFT innehåller rättningsdata och ska inte publiceras för studerande.
- Studentversioner får inte läcka facit, bedömningskriterier, modellösningar eller privata metadata.
- Använd en säker YAML-loader; tillåt inte godtyckliga Python-objekt, kodexekvering eller tysta dubblettnycklar.
- Behandla Markdown och kodexempel som data. Kör aldrig kommandon som finns i frågor.
- Validera filreferenser, avvisa sökvägar som lämnar projektroten och förhindra osäkra ZIP-medlemsnamn.
- XML och eventuell Markdown-till-HTML-konvertering ska byggas med ändamålsenlig escaping och utan exekverbar rå HTML.
- Skicka inte examinationsmaterial till externa API:er eller molntjänster som standard.
- Lägg temporära filer, `.venv`, cache och genererad utdata i `.gitignore`. Versionshantera syntetiska testfixturer medvetet.
- Förvara skarpa frågebanker i privata repositorier med lämplig åtkomstkontroll. En ignorering i Git är inte ett sekretesskydd för redan versionshanterat material.
- Källkoden i detta repo är licensierad under GNU General Public License version 2 (`GPL-2.0-only`, se `LICENSE`; beslut av projektägaren 2026-12-19). Licensen gäller även de syntetiska exemplen och testpaketen i repot. Skarpa frågebanker och tentor ingår inte i beslutet och ska förvaras i privata repositorier. Publicera inte ett repo utan projektägarens godkännande.

## 12. Teststrategi

Använd pytest och syntetiska testdata. Testa kärnmoduler oberoende av CLI.

| Testområde | Minimikrav |
|---|---|
| YAML | Giltig UTF-8, boolean kontra sträng, okända fält, dubblettnycklar, osäkra taggar. |
| Modeller | Alla åtta frågetyper, obligatoriska fält, felaktiga typer, unika ID:n. |
| Validering | Ogiltiga facitreferenser, luckor, matchningspar, bedömningskriterier och betygsgränser. |
| Urval | Exakt antal, inga dubbletter, reproducerbarhet och otillräckliga urval. |
| Poäng | Rätt, fel, obesvarat, delvis rätt; inga negativa poäng; obesvarad manuell bedömning. |
| QTI | ZIP-integritet, manifestreferenser, parsebar XML, korrekt frågetyp och facit. |
| GIFT | Representativa frågor, escaping, inkompatibla typer. |
| Markdown | Formatering, kodblock, svenska tecken, frånvaro av facit i studentversion. |
| CLI | Exitkoder, felmeddelanden, output och kommandonas grundflöde. |

Automatiska tester i ett lokalt repo är inte samma sak som ett integrationstest i en lärplattform. Manuella importtester dokumenteras med testfil, datum, resultat och kända begränsningar.

## 13. Implementationsordning

| Fas | Leverans |
|---|---|
| 1 — Grund | Initiera paket, CLI, utvecklingsmiljö, README, teststruktur och säker YAML-inläsning. |
| 2 — Datamodell | Implementera frågetyper, bank/tenta, JSON Schema och strikt validering mot FORMAT.md. |
| 3 — Urval och poäng | Skapa reproducerbar generator, urvalsmanifest, statistik och poängregler. |
| 4 — QTI | Implementera QTI 2.1-export och skapa ett syntetiskt kompatibilitetspaket för itslearning. |
| 5 — Facit och rapport | Implementera Markdown, separat facit och exportrapporter för samma variant. |
| 6 — GIFT | Implementera kompatibla GIFT-frågetyper och verifiera i Moodle. |
| 7 — Release | Kör testsvit, slutför dokumentation, dokumentera integrationstest och paketera MVP. |

Fortsätt inte med senare funktioner på bekostnad av korrekta kärnfunktioner. Om en lärplattform blockerar verifiering, fortsätt med lokalt verifierbara delar och redovisa blockeringen.

## 14. Definition of Done

En funktion är klar när:

- Den följer relevant avsnitt i `FORMAT.md`.
- Den har begriplig felhantering och relevanta automatiska tester.
- Relevanta tester samt lint- och formatkontroller passerar.
- Dokumentationen speglar faktiskt beteende.
- Den inte ändrar poäng, facit eller sekretess utan förvarning.

MVP är klar när ett komplett användarflöde från giltig YAML-frågebank till export, separat facit och provimport kan demonstreras, med alla acceptanskriterier i `FORMAT.md` uppfyllda eller uttryckligen redovisade som kvarvarande begränsningar.

## 15. Framtida utveckling

När MVP fungerar kan projektet byggas ut med bland annat:

- PDF-tentor och utskriftsvänliga bedömningsmallar.
- HTML-baserade självtester.
- JSON-export och integrationer.
- SCORM för interaktiva utbildningsmoment.
- Stöd för bilder och andra bilagor.
- Utökade urvals- och täckningsrapporter för kursmål.
- Webbaserad frågeredigerare och frågebanksförvaltning.

Funktionerna ska vara tillägg till den plattformsoberoende kärnan, inte ersätta YAML som källformat.

## 16. Projektägarskap och beslut

Projektägare är Jonas genom Karoshi AB.

De pedagogiska kraven och examinationsmaterialet tillhör projektägaren. Teknikvalen ovan (inklusive Python-version, lintverktyg och ytterligare interna moduler) är föreslagna standardval för att göra projektet enkelt att implementera och förvalta. De får justeras med tydlig motivering. Vid ändringar av formatets kontrakt, rättningsregler, målplattformar eller projektets huvudsakliga inriktning ska beslutet dokumenteras och förankras hos projektägaren.
