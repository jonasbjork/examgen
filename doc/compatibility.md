# Kompatibilitet med lärplattformar

Det här dokumentet skiljer på **intern verifiering** (automatiska tester och schemavalidering i
repot) och **faktisk import i en lärplattform**. Endast det senare visar att en plattform tolkar
paketet som avsett. En kolumn som är tom eller "Ej provad" betyder att ingen sådan verifiering
har gjorts.

## Intern verifiering

| Datum | Vad | Resultat |
|---|---|---|
| 2026-12-19 | QTI 2.1-paket för `compat/itslearning/` (11 frågor, alla åtta typer) validerat mot IMS XSD (`imsqti_v2p1.xsd` och `qtiv2p1_imscpv1p2_v1p0.xsd`) med `tools/validate_qti_xsd.py` | Manifest, test och alla 11 items godkända |
| löpande | `tests/test_qti21.py`: ZIP-integritet, manifestreferenser, parsebar XML, interaktionstyp, facit, poäng, kodblock, specialtecken | Passerar |

Schemavalideringen kräver nätverk och körs manuellt. Den ersätter inte en import.

## Stödda frågetyper i QTI-exporten

| Frågetyp | QTI-interaktion | Poängregel i exporten |
|---|---|---|
| `single_choice` | `choiceInteraction` (maxChoices 1) | Allt eller inget |
| `multiple_choice` | `choiceInteraction` (obegränsat antal val) | Endast `all_or_nothing` |
| `true_false` | `choiceInteraction` (Sant/Falskt, `sv` och `en`) | Allt eller inget |
| `short_answer` | `textEntryInteraction` | Exakt träff mot någon variant |
| `essay` | `extendedTextInteraction` | Ingen automatisk rättning |
| `fill_blank` | en `textEntryInteraction` per lucka | Endast `all_or_nothing` |
| `matching` | `matchInteraction` | Endast `all_or_nothing` |
| `ordering` | `orderInteraction` | Endast `all_or_nothing` |

**`scoring: partial` stöds inte av QTI-exporten** (beslut 2026-12-19). Exporten avbryter med ett
fel som listar frågorna. Eftersom standardvärdet för `fill_blank` och `matching` är `partial`
måste dessa frågor ange `scoring: all_or_nothing` för att kunna exporteras till QTI.

Övriga begränsningar: bilder stöds inte, `true_false` kräver språket `sv` eller `en`, och
textsvar jämförs exakt av plattformen (QTI kan inte trimma blanksteg).

## Manuellt importtest i itslearning

Testfil: syntetiskt paket från `compat/itslearning/`. Innehållet är påhittat.

```bash
examgen generate compat/itslearning/exam.yaml
examgen export compat/itslearning/exam.yaml --format qti21
# Importera output/kompat-itslearning/<artefakt-id>.qti21.zip i itslearnings testverktyg
```

Paketet är avsett att importeras i itslearnings ordinarie testverktyg, inte som SCORM-resurs.
Svarsalternativens ordning är slumpad men bestäms av seedet; samma kommandon ger samma paket.
Rapporten `<artefakt-id>.qti21.report.txt` listar vilka inställningar som måste göras manuellt.

### Kontrollista

Fyll i en rad per fråga. "Rätt" ska ge full poäng, "fel" noll poäng, och "obesvarat" noll poäng.

| Fråga | Typ | Maxpoäng | Antal/typ rätt vid import | Text, kod, åäö | Facit rätt | Rätt svar ger full poäng | Fel svar ger 0 | Obesvarat ger 0 | Anmärkning |
|---|---|---|---|---|---|---|---|---|---|
| KOMPAT-001 | single_choice (kodblock) | 2 | | | | | | | |
| KOMPAT-002 | single_choice (specialtecken) | 2 | | | | | | | |
| KOMPAT-003 | multiple_choice | 3 | | | | | | | |
| KOMPAT-004 | true_false (sant) | 1 | | | | | | | |
| KOMPAT-005 | true_false (falskt) | 1 | | | | | | | |
| KOMPAT-006 | short_answer (skiftlägeskänslig) | 2 | | | | | | | |
| KOMPAT-007 | short_answer (två varianter, ej skiftlägeskänslig) | 2 | | | | | | | |
| KOMPAT-008 | essay | 6 | | | – | – | – | | Manuell bedömning fungerar? |
| KOMPAT-009 | fill_blank (två luckor) | 4 | | | | | | | |
| KOMPAT-010 | matching | 4 | | | | | | | |
| KOMPAT-011 | ordering | 3 | | | | | | | |

Kontrollera också och anteckna:

- Totalt antal frågor (11) och total maxpoäng (30).
- Att svarsordningen i plattformen inte slumpas om (paketet anger `shuffle="false"`).
- Vad som händer när ett textsvar har inledande eller avslutande blanksteg (KOMPAT-006, 007, 009).
- Att `KOMPAT-007` godtar både "selinux" och "security-enhanced linux".
- Att `KOMPAT-009` visar texten `{{exempel}}` som kod och inte som lucka.
- Vilka inställningar som måste göras manuellt (provtid 30 min, försök, betygsgränser).

### Testprotokoll

| Datum | Plattform och version | Paket (artefakt-ID) | Testare | Resultat | Kända begränsningar |
|---|---|---|---|---|---|
| | itslearning | | | Ej provad | |

## GIFT/Moodle

**Status: implementerad, men inte verifierad genom import i Moodle.** Reglerna nedan är härledda ur
Moodles källkod (`question/format/gift/format.php`, `question/type/multichoice/question.php`,
`question/engine/bank.php`, läst 2026-12-19). `tests/test_gift.py` innehåller en port av Moodles
parsningsregler som kontrollerar att filen tolkas som avsett, och att Moodles poängsumma för
flersvarsfrågor stämmer med `scoring.py`. Det är en modell av Moodle och ingen import.

| Frågetyp | GIFT | Villkor för export |
|---|---|---|
| `single_choice` | Flerval, ett rätt | – |
| `multiple_choice` | Flerval, procentvikter | Endast `scoring: partial`, 2–10 eller 20 rätta alternativ |
| `true_false` | `{T}` / `{F}` | – |
| `short_answer` | Kortsvar | Endast `case_sensitive: false`, inga `*` i svaren |
| `essay` | `{}` | Manuell bedömning |
| `fill_blank` | Kortsvar med lucka | Exakt en lucka, `case_sensitive: false` |
| `matching` | Matchning | Endast `scoring: partial` |
| `ordering` | – | Kan inte exporteras |

Eftersom Moodle kräver `partial` för flerval och matchning, medan QTI-exporten kräver
`all_or_nothing`, kan samma frågor inte alltid exporteras till båda formaten. Exporten avbryter med
en lista över varje fråga och vad som behöver ändras. Se `compat/moodle/` för ett paket som följer
Moodles regler.

Kända skillnader som rapporten anger: poäng per fråga finns inte i GIFT (sätts i quizet),
svarsordningen styrs av Moodles egen blandningsinställning, högerkolumnen i matchning är oformaterad
text, och Moodle tar bort luckans markör när luckan står sist i texten.

### Manuellt importtest i Moodle

Testfil: syntetiskt paket från `compat/moodle/`.

```bash
examgen generate compat/moodle/exam.yaml
examgen export compat/moodle/exam.yaml --format gift
# Moodle: Frågebank > Importera > GIFT-format (UTF-8)
```

Importera med **Matcha betyg = Fel** (standard). Då avvisar Moodle vikter som inte är exakta, vilket
är det som ska provas.

| Fråga | Typ | Maxpoäng (sätts i quiz) | Rätt typ vid import | Text, kod, åäö | Rätt svar ger full poäng | Fel/obesvarat ger 0 | Delpoäng stämmer | Anmärkning |
|---|---|---|---|---|---|---|---|---|
| MOODLE-001 | single_choice (kodblock) | 2 | | | | | – | |
| MOODLE-002 | single_choice (GIFT-specialtecken) | 2 | | | | | – | |
| MOODLE-003 | multiple_choice (partial, 3 rätta) | 3 | | | | | | 1 rätt = 1/3, 3 rätt = full poäng, 2 rätt + 1 fel = 1/3, bara fel = 0 |
| MOODLE-004 | true_false (sant) | 1 | | | | | – | |
| MOODLE-005 | true_false (falskt) | 1 | | | | | – | |
| MOODLE-006 | short_answer (två varianter) | 2 | | | | | – | Gemener/versaler |
| MOODLE-007 | essay | 6 | | | – | – | – | Manuell bedömning |
| MOODLE-008 | fill_blank (en lucka, sist i meningen) | 1 | | | | | – | Hur visas luckan? |
| MOODLE-009 | matching (partial, 4 par) | 4 | | | | | | 2 av 4 rätt = 50 % |

Kontrollera också: att Markdown (kodblock) renderas som avsett, att svarsordningen följer Moodles
blandningsinställning, och att vikterna 1/3 ger full poäng när alla tre rätta alternativ valts.

| Datum | Plattform och version | Paket (artefakt-ID) | Testare | Resultat | Kända begränsningar |
|---|---|---|---|---|---|
| | Moodle | | | Ej provad | |
