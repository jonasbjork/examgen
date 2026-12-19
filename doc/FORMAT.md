# Karoshi Exam Generator – YAML-formatspecifikation

**Schemaversion:** 1  
**Specifikationens status:** Förslag för MVP  
**Organisation:** Karoshi AB  
**Datum:** 2026-12-19

## 1. Syfte

Formatet är ett plattformsoberoende originalformat för frågebanker, tentor, övningsprov och omtentor. Det ska vara enkelt att skriva för hand, generera med AI, granska, validera och versionshantera med Git.

Frågor och facit lagras i YAML. En separat generator kan skapa exempelvis IMS QTI 2.1-paket för itslearning, GIFT-filer för Moodle samt Markdown, HTML, PDF och JSON.

Detta dokument beskriver Karoshis eget format, inte ett officiellt itslearning- eller QTI-schema. Ett tidigare QTI 2.1-testpaket med tio Linuxfrågor har provats av läraren i itslearning och såg ut att fungera. Den föreslagna YAML-specifikationen och dess framtida exporterare är däremot inte implementerade eller fullständigt testade.

## 2. Grundregler

- Filer använder YAML 1.2, UTF-8 och två mellanslags indrag.
- Nycklar och uppräknade värden anges på engelska. Frågor, svar och anvisningar kan skrivas på valfritt språk.
- Varje dokument har `schema_version: 1`.
- En fil innehåller antingen `bank` eller `exam`, aldrig båda.
- Fråge-ID:n är stabila och unika inom hela den uppsättning frågebanker som används tillsammans.
- ID:n får innehålla bokstäver, siffror, bindestreck och understreck, men börjar med en bokstav.
- Okända fält, dubblettnycklar och felaktiga datatyper avvisas vid validering. YAML laddas med en säker parser utan godtyckliga objekttaggar.
- Text som kan tolkas som tal, datum eller boolean i YAML ska citeras, exempelvis `"53"`, `"true"` och `"1.0.0"`.
- Markdown används i textfält. Kodblock kan anges med trippel-backticks. Rå HTML tillåts inte i MVP.
- Poäng anges som positiva heltal. Beräknade delpoäng får vara decimala.
- Versionen för en frågebank eller tenta är oberoende av `schema_version`. Använd semantisk versionering för innehållet, exempelvis `"1.1.0"`.

## 3. Frågebank

En frågebank är en återanvändbar samling frågor. Den innehåller inte regler för tentatid eller betygsgränser.

```yaml
schema_version: 1

bank:
  id: linux-administration
  title: Linuxadministration
  author: Jonas
  organization: Karoshi AB
  language: sv-SE
  version: "1.0.0"
  description: Frågor om grundläggande Linuxadministration.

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
        text: cd
      - id: d
        text: whoami
    correct: b
    explanation: pwd visar sökvägen till aktuell arbetskatalog.
```

| Fält | Datatyp | Obligatoriskt | Beskrivning |
|---|---|---|---|
| `schema_version` | integer | Ja | Formatets version, exakt 1. |
| `bank` | object | Ja | Metadata för frågebanken. |
| `bank.id` | string | Ja | Stabilt ID. |
| `bank.title` | string | Ja | Frågebankens namn. |
| `bank.language` | string | Ja | Språkkod, t.ex. sv-SE. |
| `bank.version` | string | Nej | Innehållsversion. |
| `bank.author` | string | Nej | Författare. |
| `bank.organization` | string | Nej | Organisation. |
| `bank.description` | string | Nej | Beskrivning. |
| `questions` | list | Ja | Minst en fullständig fråga. |

## 4. Gemensam frågestruktur

Alla frågetyper delar följande fält.

| Fält | Datatyp | Obligatoriskt | Beskrivning |
|---|---|---|---|
| `id` | string | Ja | Unikt och stabilt fråge-ID. |
| `type` | enum | Ja | Frågetyp enligt avsnitt 5. |
| `points` | integer | Ja | Maxpoäng, större än noll. |
| `question` | string | Ja | Frågetext i Markdown; får inte vara tom. |
| `category` | string | Nej | Ämnesområde, exempelvis networking. |
| `difficulty` | enum | Nej | basic, intermediate eller advanced. |
| `bloom` | enum | Nej | remember, understand, apply, analyze, evaluate eller create. |
| `learning_outcomes` | list[string] | Nej | Kursmåls-ID:n. |
| `tags` | list[string] | Nej | Sökbara etiketter. |
| `estimated_time` | integer | Nej | Uppskattad svarstid i sekunder, större än noll. |
| `explanation` | string | Nej | Förklaring till facit; inte del av frågetexten. |

Exempel på pedagogisk metadata:

```yaml
category: selinux
difficulty: intermediate
bloom: understand
learning_outcomes:
  - K1
  - F2
tags:
  - linux
  - security
  - rhel10
  - selinux
estimated_time: 60
```

Frågetypsspecifika fält ska användas endast på sin respektive frågetyp. Scenariofrågor är inte en egen frågetyp: en scenariofråga kan exempelvis använda `single_choice` eller `essay`.

## 5. Frågetyper

| Typ | Syfte | Bedömning |
|---|---|---|
| `single_choice` | Ett korrekt alternativ | Automatisk |
| `multiple_choice` | Flera korrekta alternativ | Automatisk |
| `true_false` | Sant eller falskt | Automatisk |
| `short_answer` | Kort text med förväntat svar | Automatisk |
| `essay` | Längre motiverat svar | Manuell |
| `fill_blank` | En eller flera luckor | Automatisk |
| `matching` | Matcha par | Automatisk |
| `ordering` | Ordna alternativ i rätt ordning | Automatisk |

Alla exempel nedan är element i en `questions`-lista.

### 5.1 Single choice

```yaml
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
      text: cd
    - id: d
      text: whoami
  correct: b
  explanation: pwd visar sökvägen till aktuell arbetskatalog.
```

Regler:

- `options`: minst två alternativ med unika ID:n och icke-tom text.
- `correct`: exakt ett befintligt alternativ-ID.
- Rätt svar ger full poäng; felaktigt eller uteblivet svar ger noll.
- Alternativen får blandas eftersom facit hänvisar till ID, inte position.

### 5.2 Multiple choice

```yaml
- id: LIN-002
  type: multiple_choice
  points: 3
  category: processes
  difficulty: basic
  scoring: all_or_nothing
  question: Vilka tre kommandon kan användas för att visa processer?
  options:
    - id: a
      text: ps
    - id: b
      text: top
    - id: c
      text: chmod
    - id: d
      text: htop
    - id: e
      text: mkdir
  correct:
    - a
    - b
    - d
```

Regler:

- `options`: minst tre alternativ med unika ID:n.
- `correct`: lista med minst två unika, giltiga alternativ-ID:n. Minst ett alternativ måste vara felaktigt.
- `scoring`: `all_or_nothing` (standard) eller `partial`.
- `all_or_nothing`: full poäng endast om exakt alla korrekta alternativ och inga felaktiga alternativ valts.
- `partial`: poäng = maxpoäng × max(0, (antal valda korrekta − antal valda felaktiga) / antal korrekta). Poäng kan aldrig överstiga maxpoängen.
- Inget val ger noll poäng.

### 5.3 True/False

```yaml
- id: LIN-003
  type: true_false
  points: 1
  category: permissions
  question: Användaren root har normalt UID 0.
  correct: true
```

Regler:

- `correct` är ett YAML-booleanvärde: `true` eller `false`, inte en citerad sträng.
- Rätt svar ger full poäng; fel eller uteblivet svar ger noll.
- Svarstexterna lokaliseras enligt dokumentets språk, exempelvis Sant/Falskt.

### 5.4 Short answer

```yaml
- id: LIN-004
  type: short_answer
  points: 2
  category: filesystems
  question: Vilket kommando används för att skapa en katalog?
  correct:
    - mkdir
  case_sensitive: true
```

Regler:

- `correct` är en lista med en eller flera icke-tomma textsträngar. Varje svar är en godkänd variant.
- `case_sensitive` är boolean, standard `true`.
- Inledande och avslutande blanksteg ignoreras. Inre blanksteg behålls.
- Om skiftlägeskänslighet är avstängd jämförs svaren utan skillnad på små och stora bokstäver.
- Exakt matchning mot en godkänd variant ger full poäng, annars noll. Inga reguljära uttryck i MVP.

### 5.5 Essay

```yaml
- id: LIN-005
  type: essay
  points: 6
  category: containers
  difficulty: advanced
  question: |
    Förklara skillnaden mellan en Linuxcontainer och
    en virtuell maskin.

    Resonera kring operativsystemets kärna, isolering
    och lämpliga användningsområden.
  assessment:
    method: manual
    criteria:
      - description: Förklarar hur kärnan används.
        points: 2
      - description: Beskriver skillnader i isolering.
        points: 2
      - description: Motiverar lämpliga användningsområden.
        points: 2
    model_answer: |
      En virtuell maskin kör ett eget operativsystem med
      egen kärna, medan Linuxcontainrar normalt delar
      värdens Linuxkärna. Virtuella maskiner kan vara
      lämpliga för olika operativsystem och starkare
      isolering; containrar för paketering och distribution
      av applikationer.
```

Regler:

- `assessment.method` måste vara `manual`.
- `assessment.criteria` är obligatorisk och innehåller minst ett kriterium med beskrivning och positivt heltal för poäng.
- Kriteriernas poäng måste summera till frågans maxpoäng.
- `assessment.model_answer` är valfritt och endast avsett för läraren.
- Frågan har inget `correct`-fält och ska förbli obedömd tills en manuell bedömning gjorts.

### 5.6 Fill blank

```yaml
- id: LIN-006
  type: fill_blank
  points: 2
  category: networking
  scoring: partial
  question: |
    DNS använder normalt port {{port}} för
    namnuppslagning. Protokollet SSH använder port {{ssh_port}}.
  blanks:
    port:
      correct:
        - "53"
    ssh_port:
      correct:
        - "22"
```

Regler:

- Varje lucka anges som `{{namn}}` i frågetexten (utanför Markdown-kodblock).
- Lucknamn matchar bokstäver, siffror och understreck och börjar med en bokstav.
- Varje namn får förekomma exakt en gång och måste finnas i `blanks`. Oanvända definitioner avvisas.
- Varje lucka har `correct` med minst en godkänd textsträng och valfritt `case_sensitive` (standard `true`).
- Normalisering av text följer samma regler som `short_answer`.
- `scoring: partial` (standard): lika stor andel av poängen per korrekt lucka.
- `scoring: all_or_nothing`: alla luckor måste vara korrekta för full poäng.

### 5.7 Matching

```yaml
- id: LIN-007
  type: matching
  points: 4
  category: commands
  scoring: partial
  question: Matcha varje kommando med rätt funktion.
  pairs:
    - left: pwd
      right: Visa aktuell katalog
    - left: mkdir
      right: Skapa katalog
    - left: chmod
      right: Ändra filbehörigheter
    - left: chown
      right: Ändra filens ägare
```

Regler:

- `pairs`: minst två par med icke-tomma texter.
- Vänster- respektive högervärden måste vara unika var för sig.
- Varje par i listan definierar en korrekt matchning. Högerkolumnen kan blandas vid presentation.
- `scoring: partial` (standard): lika stor andel av maxpoängen per korrekt par.
- `scoring: all_or_nothing`: full poäng endast om alla par matchats korrekt.

### 5.8 Ordering

```yaml
- id: LIN-008
  type: ordering
  points: 3
  category: scripting
  scoring: all_or_nothing
  question: Ordna stegen för att skapa och därefter läsa en ny fil.
  items:
    - Skapa en tom fil med touch.
    - Skriv innehåll i filen och spara.
    - Visa filens innehåll med cat.
```

Regler:

- `items`: minst två unika, icke-tomma textsträngar.
- Listans ordning är den korrekta ordningen. Presentationen ska blandas.
- `scoring: all_or_nothing` (standard): full poäng för exakt rätt ordning.
- `scoring: partial`: lika stor andel av poängen per alternativ som ligger på sin korrekta position.

## 6. Markdown, kod och scenarier

Frågetext, svarsalternativ och förklaringar kan innehålla Markdown med stycken, listor, länkar, betoning, inlinekod och kodblock. Exportörer ska hantera kodtecken och XML-specialtecken korrekt och får inte behandla kod som exekverbar.

Kodexempelfråga:

~~~~yaml
- id: LIN-009
  type: single_choice
  points: 2
  category: scripting
  bloom: apply
  question: |
    Studera följande Bash-skript:

    ```bash
    for i in {1..5}; do
        echo "$i"
    done
    ```

    Hur många gånger körs kommandot `echo`?
  options:
    - id: a
      text: "4"
    - id: b
      text: "5"
    - id: c
      text: "6"
    - id: d
      text: Oändligt antal gånger
  correct: b
~~~~

Bilder, ljud, video och externa bilagor ingår inte i MVP:s format. Stödet kan läggas till genom uttryckliga resurshänvisningar i en senare schemaversion.

## 7. Tentamensdefinitioner

Formatet stödjer två sätt att skapa en tenta:

1. En självständig tenta med egna frågor i `questions`.
2. En tenta som hämtar frågor ur en eller flera filer i `banks` och väljer frågor genom `selection`.

Dessa två former får inte blandas i samma fil.

### 7.1 Självständig tenta

```yaml
schema_version: 1

exam:
  id: linux-101
  title: Grundläggande Linuxadministration
  author: Jonas
  organization: Karoshi AB
  language: sv-SE
  version: "1.0.0"
  description: Examination i grundläggande Linuxadministration.

settings:
  duration: 90
  attempts: 1
  shuffle_questions: true
  shuffle_answers: true

grading:
  type: percentage
  thresholds:
    IG: 0
    G: 60
    VG: 85

questions:
  - id: LIN-001
    type: single_choice
    points: 2
    question: Vilket kommando visar aktuell arbetskatalog?
    options:
      - id: a
        text: ls
      - id: b
        text: pwd
      - id: c
        text: cd
    correct: b
```

Betygsgränserna ovan är endast exempel. De ska anpassas till den aktuella kursplanen och examinationsformen.

### 7.2 Tenta från frågebanker

```yaml
schema_version: 1

exam:
  id: linux-final-01
  title: Tentamen Linuxadministration
  language: sv-SE
  version: "1.0.0"

banks:
  - ../banks/linux.yaml
  - ../banks/networking.yaml
  - ../banks/security.yaml

selection:
  - category: filesystems
    type: single_choice
    count: 10
  - category: networking
    type: multiple_choice
    count: 10
  - category: permissions
    count: 5
    exclude_types: [essay]
  - category: selinux
    count: 5
    exclude_types: [essay]
  - category: systemd
    count: 5
    exclude_types: [essay]
  - type: essay
    count: 5

settings:
  duration: 90
  attempts: 1
  shuffle_questions: true
  shuffle_answers: true
  seed: 20261219

grading:
  type: percentage
  thresholds:
    IG: 0
    G: 60
    VG: 85
```

Denna definition efterfrågar 40 unika frågor, under förutsättning att tillräckligt många matchande frågor finns.

### 7.3 Metadata och inställningar

| Fält | Datatyp | Obligatoriskt | Standard / betydelse |
|---|---|---|---|
| `exam.id` | string | Ja | Tentamens-ID. |
| `exam.title` | string | Ja | Tentamensnamn. |
| `exam.language` | string | Ja | Språkkod, exempelvis sv-SE. |
| `exam.version` | string | Nej | Innehållsversion. |
| `exam.author` | string | Nej | Författare. |
| `exam.organization` | string | Nej | Utbildningsorganisation. |
| `exam.description` | string | Nej | Instruktioner eller beskrivning. |
| `settings` | object | Nej | Tentamensinställningar. |
| `settings.duration` | integer | Nej | Minuter, 0 = obegränsat (standard). |
| `settings.attempts` | integer | Nej | Positivt antal tillåtna försök, standard 1. |
| `settings.shuffle_questions` | boolean | Nej | Standard false. |
| `settings.shuffle_answers` | boolean | Nej | Standard true för flervalsfrågor. |
| `settings.seed` | integer | Nej | Seed för reproducerbart urval. |
| `grading` | object | Nej | Betygsgränser, ingen automatisk betygsberäkning om fältet saknas. |

### 7.4 Urvalsregler

Varje objekt i `selection` kräver `count` (positivt heltal) och minst ett filter.

| Filter | Datatyp | Betydelse |
|---|---|---|
| `category` | string | Matcha ämnesområde exakt. |
| `type` | enum | Matcha frågetyp exakt. |
| `exclude_types` | list[enum] | Uteslut angivna frågetyper. |
| `difficulty` | enum | Matcha svårighetsgrad exakt. |
| `bloom` | enum | Matcha kognitiv nivå exakt. |
| `tags` | list[string] | Kräver samtliga angivna etiketter. |
| `learning_outcomes` | list[string] | Kräver samtliga angivna kursmål. |

- Alla filter i samma objekt kombineras med logiskt AND.
- Regler utvärderas uppifrån och ned. En fråga får inte väljas mer än en gång.
- Vid för få tillgängliga frågor avbryts genereringen med ett fel som anger regel, efterfrågat antal och tillgängligt antal. Generatorn fyller inte på med orelaterade frågor.
- Bankfilernas sökvägar är relativa till tentamensdefinitionens katalog, inte till processens arbetskatalog. De måste ligga inom projektets rot.
- Frågorna sorteras stabilt efter ID innan ett seedbaserat urval görs.
- Samma seed, frågebanksinnehåll, tentadefinition och generatorversion ska ge samma urval och ordning. Seed, generatorversion och valda fråge-ID:n sparas i generatorns privata körmetadata.
- Generering kräver ett seed, antingen `settings.seed` eller `--seed`. Allt som skapas under `output/` ska kunna återskapas från YAML-källorna, så ett slumpat seed som bara finns i utdata tillåts inte. `--seed` har företräde framför `settings.seed`. Manifest och artefakt-ID härleds deterministiskt från seed, indata och generatorversion.
- Betyg, provtid och övriga inställningar gäller den skapade tentan, inte frågebankerna.
- Reglerna tar frågor slumpmässigt bland de som ännu inte valts. Vid överlappande regler kan en tidig regel ta en fråga som en senare regel behövde; då avbryter generatorn för just det seedet med ett fel som anger regel, efterfrågat antal och tillgängligt antal. `validate` kontrollerar bara nödvändiga villkor. Lägg de mest begränsande reglerna först.
- Utan `shuffle_questions` ligger frågorna i regelordning, och inom varje regel sorterade efter ID. Med `shuffle_questions` blandas hela urvalet.
- Svarsalternativens ordning (single/multiple choice) blandas om `shuffle_answers` är sant. Högerkolumnen i `matching` och alla alternativ i `ordering` blandas alltid, och aldrig till källordningen, eftersom källordningen är facit. Ordningen sparas i manifestet så att tentan och facit stämmer överens.
- Alla tentor, även självständiga, genereras med `examgen generate` och ett seed; export och facit utgår från det manifestet.

## 8. Betyg och poäng

```yaml
grading:
  type: percentage
  thresholds:
    IG: 0
    G: 60
    VG: 85
```

I schemaversion 1 stöds `percentage` för betygsberäkning.

- Maxpoäng är summan av de valda frågornas `points`.
- Resultatprocent = erhållna poäng / maxpoäng × 100.
- Gränser måste vara hela procenttal från 0 till 100, med strikt stigande värden. IG måste vara 0.
- Högsta uppnådda gräns avgör betyg enligt denna modell.
- Jämförelse görs före eventuell avrundning för presentation.
- En tenta med ännu obesvarade manuella bedömningar har inte ett slutligt betyg.
- Delpoäng beräknas utan mellanavrundning. Vid presentation visas högst två decimaler.
- Ingen fråga får ge negativa poäng.
- En obesvarad essäfråga (tom eller saknad) får 0 poäng direkt och väntar inte på manuell bedömning. En besvarad essäfråga är obedömd tills lärarens poäng finns.
- Detta är en generell poängmodell, inte ett krav på hur YH-betyg ska sättas. Kursmål och övriga examinationskrav kan kräva kompletterande manuell bedömning.

## 9. Export

YAML är källformatet; genererade filer är härledda artefakter.

| Format | Syfte | MVP |
|---|---|---|
| IMS QTI 2.1 | Import till itslearning som ZIP-paket | Ja |
| GIFT | Import till Moodle | Ja |
| Markdown | Lärar- och studentversioner | Ja |
| HTML | Fristående övningsprov | Senare |
| PDF | Papperstenta och facit | Senare |
| JSON | Integrationer | Senare |
| SCORM | Interaktiva självtester | Senare |

### 9.1 QTI 2.1

```text
linux-final.zip
├── imsmanifest.xml
├── assessment.xml
└── items/
    ├── LIN-001.xml
    └── LIN-002.xml
```

Avsedda motsvarigheter i QTI:

| YAML-typ | QTI 2.1-interaktion |
|---|---|
| single_choice | choiceInteraction (ett val) |
| multiple_choice | choiceInteraction (flera val) |
| true_false | choiceInteraction (två alternativ) |
| short_answer | textEntryInteraction |
| essay | extendedTextInteraction |
| fill_blank | En eller flera textEntryInteraction |
| matching | matchInteraction |
| ordering | orderInteraction |

**Beslut (2026-12-19):** QTI-exporten stödjer inte delpoäng. En fråga med `scoring: partial` får inte ändras tyst till allt-eller-inget; exporten avbryter med ett fel som anger frågans ID. `scoring: partial` finns kvar i källformatet eftersom andra exportformat kan representera det (GIFT bedöms i fas 6, Markdown visar regeln i lärarversionen).

Exporteraren behöver omvandla ID:n, facit, normal maxpoäng och poängregler till QTI. Plattformens tolkning kan avvika. Ingen garanti ges för att testinställningar såsom provtid, försök, betygsgränser, särskilda delpoängsregler eller bedömningsmatriser importeras automatiskt. Efter import i itslearning måste läraren verifiera dem.

### 9.2 GIFT

GIFT-exporten ska överföra de frågetyper och poängregler som målplattformen kan representera. Till exempel behöver ordering en uttrycklig kompatibilitetskontroll. En fråga får inte konverteras till en annan typ utan tydlig information om betydelseförändringen.

**Beslut (2026-12-19), härledda ur Moodles importkod och ännu inte verifierade med verklig import:**

| YAML-typ | GIFT | Villkor |
|---|---|---|
| `single_choice` | Flerval, ett rätt (`=`/`~`) | – |
| `multiple_choice` | Flerval med procentvikter (+100/n för rätt, −100/n för fel) | Endast `scoring: partial`; n måste vara 2–10 eller 20 (Moodle accepterar bara vissa exakta vikter) |
| `true_false` | `{T}` / `{F}` | – |
| `short_answer` | Kortsvar | Endast `case_sensitive: false` (GIFT-import ignorerar alltid skiftläge); svar får inte innehålla `*` |
| `essay` | `{}` | Manuell bedömning i Moodle |
| `fill_blank` | Kortsvar med lucka i texten | Exakt en lucka och `case_sensitive: false` |
| `matching` | Matchning (`=vänster -> höger`) | Endast `scoring: partial` (Moodle ger alltid poäng per rätt par) |
| `ordering` | – | Saknar motsvarighet; exporten avbryts |

GIFT har inget fält för poäng per fråga. Poängen skrivs som kommentarer och listas i exportrapporten, och maxpoäng måste sättas i Moodles quiz. Övriga inställningar (provtid, försök, betygsgränser) och frågornas ordning hanteras i quizet. Moodle blandar svarsalternativ enligt egen inställning, så bokstäverna i lärarfacit stämmer bara när blandning är avstängd.

### 9.3 Exportpolicy och facit

- Strikt export är standard: avbryt om en frågetyp eller en poängregel inte kan representeras på ett tillfredsställande sätt.
- Inställningar och metadata som inte stöds av målformatet anges i en exportrapport med tydliga manuella åtgärder. Ingen funktion får utlovas om den inte kan bevaras.
- Studentversioner av Markdown, PDF och HTML utan facit ska inte innehålla korrekta svar, modellösningar eller lärarkriterier.
- En interaktiv HTML-självtestversion kan innehålla rättningsdata men är då inte lämplig som skyddad examination.
- QTI- och GIFT-paket innehåller med nödvändighet facit för automatisk rättning och är privata lärarartefakter. Dela dem inte direkt med studerande.
- Facit exporteras separat och innehåller fråga, korrekt svar, poäng, förklaring och eventuella bedömningskriterier.

## 10. Föreslagen validering

Generatorn ska kontrollera minst följande innan en tenta kan exporteras:

1. Giltig YAML och känd schemaversion.
2. Exakt en dokumenttyp (`bank` eller `exam`).
3. Alla obligatoriska fält, kända nycklar och korrekta datatyper.
4. Unika fråge-ID:n och giltiga referenser till alternativ.
5. Positiva poäng och korrekta kriteriesummor.
6. Giltiga värden för svårighetsgrad, Blooms taxonomi och frågetyp.
7. Att facit överensstämmer med frågetypens regler.
8. Att luckor, matchningspar och ordningsalternativ är kompletta.
9. Att urvalskriterier kan uppfyllas utan dubbletter.
10. Att betygsgränser är giltiga och växande.
11. Att exportformatets begränsningar redovisas.
12. Att inga lärarfacit av misstag inkluderas i studentversionen.

JSON Schema kan validera den strukturella delen. Tvärreferenser, poängsummering och urval kräver ytterligare programlogik, exempelvis i Pydantic.

## 11. Föreslagen CLI

```bash
examgen validate banks/linux.yaml
examgen stats banks/linux.yaml
examgen generate exams/linux-final.yaml
examgen generate exams/linux-final.yaml --seed 20261219
examgen export exams/linux-final.yaml --format qti21
examgen export exams/linux-final.yaml --format gift
examgen export exams/linux-final.yaml --format markdown
examgen key exams/linux-final.yaml
```

Exporter och facit för samma genererade tenta måste använda samma privata urvalsmanifest, så att facit inte råkar tillhöra en annan slumpmässig variant. Om en ny variant genereras, får den ett nytt manifest och ett nytt artefakt-ID.

## 12. Föreslagen projektstruktur

```text
karoshi-examgen/
├── README.md
├── AGENTS.md
├── FORMAT.md
├── pyproject.toml
├── schemas/
│   ├── question-bank.schema.json
│   └── exam.schema.json
├── src/
│   └── examgen/
│       ├── cli.py
│       ├── models.py
│       ├── loader.py
│       ├── validator.py
│       ├── generator.py
│       └── exporters/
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
└── output/
```

Föreslagen teknik: Python, PyYAML med säker inläsning och kontrollerade YAML 1.2-typer, Pydantic, Typer, pytest och JSON Schema.

## 13. Acceptanskriterier för MVP

- En giltig frågebank och tentamensdefinition läses, valideras och kan genereras.
- De åtta grundläggande frågetyperna har typvalidering och definierad poängmodell.
- Felaktig YAML, ogiltiga svarsalternativ och otillräckligt frågeurval ger tydliga fel.
- Ett fixerat seed ger ett reproducerbart urval utan dubbletter.
- Automatisk rättning, delpoäng, manuell bedömning och poängsummor har enhetstester.
- En QTI-export innehåller ett giltigt manifest och alla refererade XML-filer. Import av varje stödd frågetyp, svensk text, facit och poäng verifieras i itslearning.
- GIFT-export verifieras i Moodle med motsvarande frågor där formatet stödjer dem.
- Markdown-export kan skapa separata student- och lärarversioner.
- Exportören producerar en tydlig rapport om eventuella manuella plattformsinställningar eller inkompatibiliteter.

## 14. Beslut som behöver verifieras vid implementation

Formatet konkretiserar diskussionen genom att välja stabila ID:n, ett strikt schema, två dokumenttyper, en reproducerbar urvalsmodell och uttryckliga regler för delpoäng. Dessa är föreslagna designbeslut och kan justeras innan schemaversion 1 fastställs.

Det viktigaste kompatibilitetstestet är att itslearning faktiskt bevarar avsedd frågetyp, facit, poäng och bedömningsbeteende för varje exporterad variant. Stöd för alla åtta typer och kombinationer ska inte antas enbart utifrån ett lyckat första paket.
