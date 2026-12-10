# Plan produktu i prac

Status: jedyny plan prac. Powstał ze scalenia `todo/todo.md` i `todo/ebo-17208-plan.md` (patrz sekcja 12). Legenda: `[x]` zrobione, `[ ]` do zrobienia, ▲ pozycja przesunięta na początek przez przypadek wzorcowy EBO-17208. Numery `#NN` odnoszą się do zgłoszeń w `todo/.scratch/mip/issues/` (spec: `todo/.scratch/mip/spec.md`).

## 1. Cel

Narzędzie pomaga przenieść funkcje biznesowe ze starej aplikacji (źródłowej) do nowej (docelowej) i ma być **lepsze od dostępnych na rynku, a przede wszystkim zrozumiałe nawet dla laika**. Pytanie przewodnie brzmi: **„Co z tego, co robi stara aplikacja, może przejść do nowej, co wymaga jeszcze pracy, a co i dlaczego stoi w miejscu, i czy można ją bezpiecznie wyłączyć?”**

Hasło: „Know what the legacy system does. Track what the new system takes over. Prove when the legacy system can be retired.”

Rozwiązanie jest generyczne (dowolna para aplikacji), ale musi bez obejść obsłużyć sytuację z [EBO-17208](https://circlek.atlassian.net/browse/EBO-17208) i [jej opisu](https://circlek.atlassian.net/wiki/spaces/GD/pages/7445479425). To przypadek wzorcowy (sekcja 4).

## 2. Zasady, które się nie zmieniają

1. **Functional Equivalence over Implementation Similarity.** Różnice w nazwach, architekturze, technologii, API, modelu danych, UI i ścieżkach nie oznaczają braku równoważności, a podobna implementacja nie oznacza równoważności (`todo/functional-equivalence.md`).
2. **AI proponuje, człowiek decyduje.** Pewność AI służy tylko do porządkowania kolejki. „Verified” ustawia wyłącznie przechodzący test powiązany z commitem, nigdy wynik AI (#27).
3. **Werdykt jest liczony, nie wpisywany.** Stany pochodzą z faktów i decyzji, więc nie da się ich ustawić wbrew faktom.
4. **„Nie wiem” jest pełnoprawną odpowiedzią.** Kryterium, którego nikt nie potrafi udowodnić, ma wynik UNKNOWN, nie zgadywany MET.
5. **Każda zmiana stanu to decyzja w dzienniku** (`Decision`, append-only), z autorem, rolą, datą i powodem.
6. **Jedna nazwa na jedną rzecz** (`todo/GLOSSARY.md`, `labels.ts`). Etykiety dla użytkownika są tylko w warstwie etykiet.
7. **Dependency tylko z dowodów** (wywołanie, trasa, klient). To, co zadeklarował człowiek, ma inną nazwę i zawsze pokazuje swoją pewność.
8. **Notatka to nie decyzja.** Ustalenia mają pewność (ustalone, założone, niezweryfikowane) i źródło.
9. **Stack bez zmian:** SQLite, React, Vite, FastAPI/SQLAlchemy. Model pisany tak, by działał też na PostgreSQL. Priorytet to jak najszybsze uruchomienie, więc rozwijamy istniejący model, a nie przepisujemy go.

## 3. Stan dziś

Zrobione i działa: skan i analiza etapami z historią uruchomień, katalog funkcji z dowodami, mapowania z decyzjami, luki i rekomendacje, widoki Compare i Architecture (diagram SVG), weryfikacja testami, kolejka decyzji jako strona główna, wiersze referencyjne z raportem pokrycia (import CSV), webhook GitHub z analizą przyrostową, oś czasu, gotowość do wyłączenia (5 kryteriów wyliczanych, 6 poświadczanych) oraz **slice 1 modelu wymagań** (`business_capability`, `migration_requirement`, `equivalence_assessment`, decyzje z rolą, API `/requirements`, panel w rozwiniętym wierszu Compare).

Lukę zamykają etapy E1–E5 (sekcja 9). Dziś nie ma: werdyktu „może przejść / wymaga oceny”, właściciela z pewnością, pytań otwartych jako bytu, Sunset Blockera tak/nie/nieznane, rodzaju funkcji (widok, proces), użytkowników funkcji z uprawnieniami, wariantów ani warunków wstępnych.

## 4. Przypadek wzorcowy: EBO-17208

Zadanie: dla każdego widoku i procesu eBO ustalić, czy **może przejść do EVA**, czy **wymaga oceny albo uzgodnienia z innymi zespołami**, zanim ruszy migracja M4 (go-live 2027-05-01, koniec roku obrotowego 2027-04-30). Dziś 35 wierszy w 8 grupach (Customers 1, Companies 2, Sites 4, EVSE pools 10, Charger manufacturer 3, Charge model 3, Chargers after reverting 10, EVSEs 2), a kolumna Sunset Blocker jest pusta we wszystkich.

**Miara sukcesu (liczy ją narzędzie):** każdy wiersz w zakresie ma werdykt i odpowiedź Sunset Blocker, a każdy wiersz „wymaga oceny” ma nazwanego właściciela. Dziś 0 z 35, a 32 należą do Sparks.

| # | Co wynika z historyjki | Zasada w produkcie |
|---|---|---|
| 1 | Jednostką jest widok lub proces, nie plik czy serwis | `Feature` dostaje rodzaj (widok, proces, inne). Grupa widoków to istniejące `BusinessCapability`. |
| 2 | Prosty werdykt dla laika | Jeden werdykt: „gotowość funkcji” (#24, #25) plus „poza zakresem” (sekcja 5). Sunset Blocker to osobna flaga obok. |
| 3 | „Nie wiem” jest pełnoprawną odpowiedzią | Zasada 4, rozszerzona na werdykt i Sunset Blocker. |
| 4 | Właściciel bywa niepewny („Sparks?”) | Jedno pole właściciela ze źródłem i pewnością (sekcja 6.2). |
| 5 | Odpowiedź zależy od innych zespołów (Worktrix, Homekeepers) | Pytanie otwarte (#22) z adresatem, wagą i terminem. |
| 6 | Jeden widok, różne odpowiedzi (Transit gotowy, Home i Workplace nie) | Wariant z własnym werdyktem; werdykt widoku to najgorszy z wariantów. |
| 7 | Kto z tego korzysta i z jakim uprawnieniem | Użytkownicy funkcji: grupa, odczyt lub zapis, pewność. |
| 8 | Poza zakresem z uzasadnieniem (Hosts, User/Access, Customers, Companies) | Zakres zmienia się tylko decyzją z powodem i decydentem. `RETIRED_BY_DESIGN` to inny przypadek (funkcja znika celowo). |
| 9 | Notatki robocze nie są decyzjami | Zasada 8. |
| 10 | Ukryte zależności (EVA może logować się przez usługę eBO) | Warunek wstępny: deklarowane powiązanie z inną pracą, także cudzą (klucz Jira, zespół). |
| 11 | Twardy termin | Data docelowa projektu i lista rzeczy, które ją zagrażają. |

## 5. Werdykt, flagi i etykiety

Werdykt to **„gotowość funkcji”** (#24, #25), wyliczana z mapowań, luk, otwartych pytań i decyzji, zawsze z jednozdaniowym powodem.

| Werdykt (kod) | Etykieta w UI | Kiedy |
|---|---|---|
| `READY` | **Może przejść** | Wymaganie zatwierdzone, ocena „równoważne” lub „z zaakceptowanymi odstępstwami”, brak otwartych pytań. |
| `NEEDS_WORK` | **Wymaga oceny** | Brak oceny, ocena „częściowo” lub „nierówna”, albo jest otwarte pytanie. Zawsze pokazuje, **na kogo czeka** i **czego brakuje**. |
| `BLOCKED` | **Zablokowane** | Jest decyzja `BLOCK` (praca nie może ruszyć), z powodem. |
| `UNKNOWN` | **Nie wiadomo** | Za mało danych. To uczciwe „nie wiem”, nie błąd. |
| `OUT_OF_SCOPE` | **Poza zakresem** | Wyłączone decyzją, z powodem i decydentem. Nie liczy się do mianownika. |

- **Sunset Blocker** (`YES`, `NO`, `UNKNOWN`) to osobna flaga obok werdyktu. „Zablokowane” znaczy, że praca stoi. Sunset Blocker znaczy, że funkcja nie pozwala wyłączyć starej aplikacji. Zasila widok „sunset blockers” i gotowość.
- Otwarte pytanie wagi `BLOCKING` daje `NEEDS_WORK` z adresatem, nie `BLOCKED` (pytanie wagi `LATER` nie zmienia werdyktu). `BLOCKED` pochodzi tylko z decyzji `BLOCK`.
- Niepewny właściciel nie zmienia werdyktu, ale jest zawsze widoczny obok niego.
- Przykład zdania powodu: „Czeka na odpowiedź Homekeepers, 2 pytania otwarte”.

## 6. Model danych

Wszystko jako rozwinięcie obecnego kodu (`backend/mip/models.py`, `enums.py`, `services/requirements.py`, `services/readiness.py`). **Każda zmiana schematu to migracja Alembica** (`python -m mip.migrate new "..."`, patrz `docs/database-migrations.md`), wstecznie zgodna: nowe kolumny mają wartość domyślną po stronie bazy. (Starsza uwaga w `todo/data-model.md`, że osobnej migracji nie ma, jest nieaktualna.) Szczegóły slice'ów: `todo/data-model.md`.

### 6.1 Już jest
`Project`, `Application`, `Repository`, `RepositorySnapshot`, `Feature`, `Evidence`, `FeatureMapping` + `MappingTarget`, `Gap`, `Recommendation`, `MigrationRequirement`, `EquivalenceAssessment` (append-only), `Decision` (append-only, z `reviewer_role`), `ReadinessAttestation`, `ReferenceRow`, `RepositoryChange`, `AnalysisRun`, `AgentRun`, `VerificationRun`, `AuditEvent`, `BusinessCapability`.

`MigrationStatus` i `Feature.status` zostają bez zmian. Status wymagania (`RequirementStatus`) jest z nich **liczony**, więc jest pochodną, a nie zamiennikiem. Starą enumerację można usunąć dopiero, gdy wszystkie widoki przejdą na status wymagania. Pola workflow (blocker, `needs_input_from`, status i data decyzji) żyją na wymaganiu, nie na funkcji.

### 6.2 Nowe pola i byty (przypadek EBO-17208)

**`Feature`:** `kind` = `VIEW`, `PROCESS`, `OTHER`. `capability_id` pełni rolę grupy widoków.

**`MigrationRequirement`:** stan zakresu i Sunset Blocker **zmieniają się tylko przez `Decision`**. Kolumny są odczytem ostatniej decyzji, nie osobnym miejscem zapisu.
- `scope` = `IN_SCOPE` (domyślnie), `OUT_OF_SCOPE`. Decyzje `MARK_OUT_OF_SCOPE` (powód wymagany) i `MARK_IN_SCOPE`.
- `sunset_blocker` = `YES`, `NO`, `UNKNOWN` (domyślnie). Decyzja `SET_SUNSET_BLOCKER` z wartością i kryterium. Istniejące tekstowe `blocker` zostaje jako powód decyzji `BLOCK`.
- **Właściciel to jedno pole:** `owner_team`, `owner_source` (`CODEOWNERS`, `MANUAL`, `IMPORT`), `owner_certainty` (`CONFIRMED`, `PROBABLE`, `UNKNOWN`). Wpis z CODEOWNERS (#09) ma źródło `CODEOWNERS`. Wpis ręczny lub z importu (np. „Sparks?”) ma pierwszeństwo i niższą pewność, gdy są wątpliwości.
- `consulted_teams` (lista).
- `needs_input_from` zostaje przez jedno wydanie, potem zastępują je pytania.

**Nowe tabele:**

| Byt | Pola | Po co |
|---|---|---|
| `Question` (zrobione w E2) | `project_id`, `requirement_id` (wymagane), `gap_id` (opcjonalne, musi należeć do tego wymagania), `text`, `asked_of` (osoba lub zespół), `weight` (BLOCKING / LATER), `status` (OPEN / ANSWERED / DROPPED), `answer`, `answer_source`, `answered_by`, `due`, `external_ref`, `drop_reason` | Otwarte pytania (#22). Zadanie, odpowiedź i odrzucenie trafiają do dziennika decyzji (`QUESTION_ASKED`, `QUESTION_ANSWERED`, `QUESTION_DROPPED`). |
| `FeatureUser` (zrobione w E5b) | `feature_id`, `user_group`, `access` (READ / WRITE), `certainty`, `source_note`; jedna linia na grupę | Kto korzysta i z jakim uprawnieniem. Informuje, nie rozstrzyga. |
| `Variant` (zrobione w E5a) | `requirement_id`, `name` (np. Transit), `outcome` i `rationale` (ocena człowieka); pytania wskazują wariant przez `Question.variant_id` | Rozbicie jednego widoku na konteksty. |
| `Prerequisite` (warunek wstępny, zrobione w E5b) | `requirement_id`, `title`, `kind` (INTERNAL / EXTERNAL), `target_requirement_id` (nullable), `external_ref`, `team`, `status` (OPEN / DONE / DROPPED), `certainty`, `source_note`, `closing_note` | Zależność od innej pracy, **zadeklarowana przez człowieka**. |

**Warunek wstępny to nie `Dependency`.** Nie wchodzi do rankingu wąskich gardeł (#23), nie rysuje się w widoku Architecture i zawsze pokazuje pewność. Przy dodawaniu do kodu dopisać termin do `todo/GLOSSARY.md`.

**Pewność ustaleń** (`STATED`, `ASSUMED`, `UNVERIFIED`) i źródło są polami przy użytkownikach i warunkach wstępnych. Właściciel ma własne pola.

### 6.3 Dalsze encje (backlog modelu)
- [ ] Slice 2 i 3 z `todo/data-model.md`: `assessment_step_run` (kroki workflow), `mapping_members` (N:M), `feature_versions`, `user_journeys`, `business_rules`, `gap_evidence`, `analysis_snapshots`, `ruleset_versions`; do rozważenia `analysis_artifacts`, `analysis_events`, `review_decisions`. Sprawdzać, które już istnieją pod inną nazwą.
- [ ] **Wersjonowanie i odtwarzalność.** Historia wersji funkcji i mapowań, każda analiza powiązana z commitami i snapshotami, możliwość odtworzenia analiz i decyzji.
- [x] **Encje i API Assessment Workflow.** API dla workflow, wyników, dowodów i decyzji. `GET /projects/{id}/assessment-workflow` zwraca kroki (z dowodami), wyniki i decyzje; jest wyliczane z uruchomień agentów, mapowań, luk i wymagań, bez własnej tabeli, więc bez `assessment_step_run` (tabela z kroków workflow zostaje w pozycji „Slice 2 i 3”, jeśli okaże się potrzebna).

### 6.4 Gotowość wyłączenia
Do pięciu kryteriów wyliczanych i sześciu poświadczanych (`todo/replacement-readiness.md`) dochodzi kryterium **„inwentarz sklasyfikowany”**: każdy wiersz w zakresie ma werdykt i odpowiedź Sunset Blocker, a wiersz `NEEDS_WORK` ma właściciela. Wynik MET / NOT_MET / UNKNOWN z licznikiem (np. „3 z 32”). To dosłownie miara sukcesu z EBO-17208.

## 7. Ekrany

Zasady wyglądu: `docs/design/README.md`, bez nowych wariantów. Jeśli czegoś brakuje, dodajemy to przez ten plan, nie obok niego.

1. **Plan wyjścia** (nowy, pod `/p/:projectId`): jedno zdanie podsumowania („18 z 32 może przejść, 9 wymaga oceny, 2 zablokowane, 3 nie wiadomo; 4 Sunset Blockery; do terminu 142 dni”), karty grup widoków z paskiem werdyktów, lista „co stoi i na kogo czeka” pogrupowana po zespole, filtr „tylko to, co zagraża terminowi”.
2. **Karta widoku** (rozwinięcie `RequirementPanel`): werdykt z uzasadnieniem, właściciel z pewnością, użytkownicy, pytania, warianty, warunki wstępne, Sunset Blocker z powodem.
3. **Kolejka decyzji** (istniejąca, strona główna): pytania i werdykty do zatwierdzenia to zwykłe pozycje; źródłem stają się też wymagania w `NEEDS_REVIEW`.
4. Dalsze widoki z kierunku strategicznego (sekcja 9, blok 3): Assessment Workflow, Functional Migration Map, Evidence, Migration Control Center, Replacement Readiness Dashboard.

## 8. Wejście danych

Zespół ma już inwentarz w tabeli (Figma, Confluence). Narzędzie nie może zmuszać do przepisywania 35 wierszy.

- **Import tabeli** (CSV lub wklejenie) rozszerza istniejący import wierszy referencyjnych (#11) o mapowanie kolumn: nazwa, grupa, zespół-właściciel, priorytet, zależności, Sunset Blocker. „?” przy właścicielu daje pewność „prawdopodobny”.
- Notatki robocze (sticky notes) wchodzą jako `UNVERIFIED`, nigdy jako decyzje.
- **Dane demo:** 35 wierszy eBO w `samples/`, żeby sprawdzać model na realnym kształcie danych bez dostępu do Jiry.
- Klucze Jira i URL jako ręcznie wpisywany tekst na funkcji, luce i rekomendacji oraz pole „sugerowany epik” (G11, T25). Integracja z Jirą dopiero po MVP (1.2).

## 9. Kolejność prac

### Etap 0. Przed czymkolwiek
- [x] **Weryfikacja w przeglądarce.** Compare, Architecture, stronicowanie i rozwinięty wiersz przeszły tylko `tsc` i `vite build` (`python run.py --reset`). Slice 1 modelu wymagań też nie był sprawdzony w przeglądarce. Od teraz każdy etap kończy się takim sprawdzeniem. Sprawdzone w prawdziwej przeglądarce na demo (2026-12): Compare (24 wiersze na 2 stronach po 20 i 4, „Next” i „Previous”, filtr wracający na stronę 1, zwijanie grupy i „Collapse all”/„Expand all”, rozwinięty wiersz z paskiem adresu `open=`), Architecture (13 usług, 12 linii, karta usługi, przyciemnianie niewybranych i jego zdjęcie po zamknięciu), slice 1 modelu wymagań (zatwierdzenie szkicu wymagania w karcie: stan `APPROVED`, wpis w historii, karta po odświeżeniu), 18 stron bez żadnej odpowiedzi z błędem HTTP. Uwagi: pole wyszukiwania stosuje filtr po Enter albo po opuszczeniu pola (tak ma działać, ale nie jest to oczywiste); przeglądarka zgłaszała 404 dla `/favicon.ico`, bo aplikacja nie miała favikony (jest już `frontend/public/favicon.svg`).

### Ścieżka główna: etapy E1–E5 (▲)

| Etap | Zakres | Test akceptacyjny |
|---|---|---|
| **E1: model i werdykt** (zrobione, backend) | `Feature.kind`, `scope`, `sunset_blocker`, nowe decyzje, funkcja werdyktu (`READY` … `OUT_OF_SCOPE`), kryterium „inwentarz sklasyfikowany”, API. Gotowość funkcji (#24, #25). | Testy jednostkowe: każdy wiersz tabeli z sekcji 5 ma przypadek; „nie wiem” nigdy nie daje „może przejść”. |
| **E2: pytania i właściciele** (zrobione, backend; odczyt z CODEOWNERS zostaje w #09) | `Question` (#22), pole właściciela ze źródłem i pewnością (#09), przejście z `needs_input_from`. | Pytanie otwarte daje `NEEDS_WORK` i pokazuje, na kogo czeka. Wpis ręczny z „?” ma pierwszeństwo przed CODEOWNERS. |
| **E3: Plan wyjścia** (zrobione, bez testu z osobą spoza zespołu) | Ekran i karta widoku (sekcja 7). | Laik odpowiada na pytanie „co stoi i dlaczego” bez objaśnień (test z osobą spoza zespołu). |
| **E4: import** (zrobione; opis w `docs/inventory-import.md`) | Import tabeli inwentarza, dane demo eBO (sekcja 8). | 35 wierszy ładuje się; 3 wiersze Customers i Companies można oznaczyć „poza zakresem”. |
| **E5: warianty, użytkownicy, warunki wstępne** (zrobione: E5a warianty, E5b użytkownicy i warunki wstępne) | `Variant`, `FeatureUser`, `Prerequisite`. | „Chargers after reverting” da się rozbić na Transit, Home i Workplace z osobnymi werdyktami. |

Po każdym etapie: testy backendu, `tsc`, `vite build` i sprawdzenie w przeglądarce.

**Co zrobiono w E1 i co zostało** (backend: `services/verdict.py`, migracja `0003`, testy `tests/test_verdict.py`; 286 testów przechodzi, `tsc` przechodzi; w przeglądarce jeszcze nie sprawdzono, bo E1 nie ma ekranu):
- Werdykt jest w odpowiedzi API wymagania (`verdict`, `verdict_reason`), razem z `scope` i `sunset_blocker`. Nowe decyzje: `MARK_OUT_OF_SCOPE`, `MARK_IN_SCOPE`, `SET_SUNSET_BLOCKER` (tylko rola eksperta dziedzinowego; odpowiedź Sunset Blockera `YES` lub `NO` wymaga kryterium w komentarzu, `UNKNOWN` nie).
- Doprecyzowania, które wynikły z implementacji: wycofane wymaganie czyta się jako „poza zakresem”; wymaganie w stanie szkicu z oceną „równoważne” to „wymaga oceny” (czeka na zatwierdzenie przez człowieka); ocena „niezdecydowana” daje „nie wiadomo”, także gdy brakuje tylko testu.
- Kryterium `blockers` w gotowości liczy teraz także Sunset Blockery `YES`, dopóki funkcja nie jest zaakceptowana. Funkcje poza zakresem i wycofane nie wchodzą do żadnego kryterium.
- Kryterium „inwentarz sklasyfikowany” sprawdzało w E1 werdykt i odpowiedź Sunset Blocker; warunek „wiersz wymaga oceny ma właściciela” doszedł w E2 (patrz niżej).
- Konsekwencja dla istniejących projektów: dopóki nikt nie odpowie na Sunset Blocker, to kryterium ma wynik UNKNOWN, więc projekt nie może być „gotowy” do wyłączenia. To zamierzone (milczenie nie jest odpowiedzią), ale warto to pokazać na ekranie w E3.
- Brakuje jeszcze: ekranu (E3), a w interfejsie pole `kind` nie ma jeszcze edycji. (Zrzuty ekranów sprawdzone w etapie 0: 17 z 18 bez zmian, Readiness zmieniony o jeden wiersz.)

**Co zrobiono w E2** (backend: `services/questions.py`, `api/questions.py`, migracja `0004`, testy `tests/test_questions.py`; 303 testy przechodzą, `tsc` i lintery frontendu przechodzą):
- **Pytania.** `POST /requirements/{id}/questions`, `GET /projects/{id}/questions` (filtry `status`, `asked_of`, `weight`), `POST /questions/{id}/answer` (tekst i źródło wymagane), `POST /questions/{id}/drop` (powód wymagany, tylko rola eksperta, bo zdejmuje wstrzymanie). Zadawać i odpowiadać może każdy zalogowany.
- **Waga pytania wpływa na werdykt.** Otwarte pytanie `BLOCKING` daje `NEEDS_WORK` z adresatem („Waiting for an answer from Homekeepers (2 open questions).”), pytanie `LATER` jest tylko widoczne. `BLOCKED` i `OUT_OF_SCOPE` nadal mają pierwszeństwo. To doprecyzowanie względem sekcji 5, gdzie „otwarte pytanie” nie rozróżniało wagi.
- **Właściciel.** Decyzja `SET_OWNER` (rola eksperta): zespół i pewność `CONFIRMED` albo `PROBABLE` są wymagane, bo zgadywania nie wolno zapisać jako faktu; źródło to `MANUAL`. Brak właściciela to `UNKNOWN`.
- **Kryterium „inwentarz sklasyfikowany”** wymaga teraz właściciela dla wierszy „wymaga oceny”. Właściciel „prawdopodobny” liczy się (jest nazwany, a pewność widać obok).
- **Kolejka decyzji** pokazuje wymagania czekające na odpowiedź (rodzaj `question`) i nie pokazuje już wymagań poza zakresem (to była luka z E1).
- **`needs_input_from`** działa dalej (stare BLOCK), ale pytania mają pierwszeństwo; usunięcie tego pola dopiero w następnym wydaniu.
- **Poza E2:** odczyt właściciela z CODEOWNERS (#09) i pytania przypięte wyłącznie do luki (każde pytanie musi dziś należeć do wymagania).

**Co zrobiono w E3** (backend: `services/exit_plan.py`, `api/exit_plan.py`, testy `tests/test_exit_plan.py`; frontend: strona `ExitPlan`, komponent `ExitFacts` w karcie funkcji, nowe stany w `STATES`; bez migracji):
- **Ekran „Exit plan”** (menu, pod Overview; `GET /projects/{id}/exit-plan`): zdanie podsumowania w nagłówku, odliczanie do terminu, sześć liczb (cztery werdykty, „stop the switch-off”, „threaten the deadline”), obszary z paskiem werdyktów (najbardziej zagrożone pierwsze), lista „Waiting for” pogrupowana po tym, kto jest pytany, i lista funkcji z filtrami (szukanie, tylko zagrażające terminowi, werdykt, obszar), zapisanymi w adresie.
- **Karta funkcji** (szuflada, także w Decisions i Compare, bo to ten sam `RequirementPanel`): werdykt z uzasadnieniem, właściciel, Sunset Blocker, zakres i pytania, z formularzami. Wszystko to zwykłe decyzje i pytania z E1 i E2, bez nowej logiki.
- **Co zagraża terminowi** (doprecyzowanie): funkcja w zakresie, która nie jest gotowa i której Sunset Blocker nie jest `NO`. Brak odpowiedzi na Sunset Blocker liczy się jako zagrożenie. To nie jest prognoza dat.
- **Termin** to jedyna rzecz zapisywana na tym ekranie: `PUT /projects/{id}/exit-deadline`, w `Project.config` (nie nadpisuje innych ustawień). W zrzucie ekranu go nie ma, żeby nie zależał od dnia.
- **Nowy stan, nie nowy kolor:** `StatusBar` przyjmuje rodzaj stanu (`kind`), a komórka listy daje mu pełną szerokość (warstwa COMPONENTS). Zrzut ekranu `19-exit-plan` dopisany do testu ekranów.
- **Sprawdzone w przeglądarce** skryptem przez cały scenariusz (14 kroków: ustaw właściciela, odpowiedz na Sunset Blocker z kryterium, zadaj pytanie, zobacz je w „Waiting for”, ustaw termin, odpowiedz, filtry w adresie). Brakuje testu z osobą spoza zespołu (kryterium akceptacji E3).
- **Poza E3:** edycja rodzaju funkcji (`kind`) w interfejsie, warianty, użytkownicy, import. `GET /favicon.ico` zwraca 404 (aplikacja nigdy nie miała ikony), co daje jeden komunikat w konsoli przeglądarki; to nie jest zmiana z tego etapu.

**Co zrobiono w E4** (backend: `services/inventory.py`, `api/inventory.py`, `record_assessment` w `services/requirements.py`, testy `tests/test_inventory.py`; frontend: `InventoryImport`, przycisk „Import a table”, ocena i blok „z tabeli” w karcie funkcji; bez migracji):
- **Import w dwóch krokach:** `POST /projects/{id}/inventory`, najpierw `dry_run` (przeczytaj i pokaż, nic nie zapisuj; może każdy), potem import (rola eksperta, bo zapisuje decyzje). Tabela jako tekst (tabulatory, średniki lub przecinki, wiersz nagłówka), kolumny rozpoznawane po nazwach i poprawiane ręcznie, pusta grupa dziedziczy grupę z wiersza wyżej, kolumny bez mapowania zachowane tak, jak je napisano.
- **To, co mówi tabela, nie jest decyzją:** właściciel „Sparks?” to `PROBABLE`, źródło `IMPORT` (wpis ręczny wygrywa); odpowiedź Sunset Blocker tylko tam, gdzie nikt jeszcze nie odpowiedział, zapisana jako decyzja ze wskazaniem pochodzenia; priorytet, zależności i notatki jako niezweryfikowane. Grupy można wyłączyć z zakresu jednym powodem. Ponowny import niczego nie dubluje i nie nadpisuje decyzji ludzi.
- **Wiersz staje się funkcją źródłową z wymaganiem** (klucz `inventory.<grupa>.<nazwa>`, `manual`, więc kolejne analizy go nie dezaktywują) i **plan wyjścia działa bez żadnej analizy**.
- **Dodatek spoza planu, potrzebny do przypadku wzorcowego: ocena wpisana przez człowieka** (`POST /requirements/{id}/assessments`, rola eksperta, uzasadnienie obowiązkowe, dozwolone cztery wyniki bez „undetermined”). Bez niej wiersz z samej tabeli nie miałby jak przejść z „nie wiadomo” do „może przejść”, bo nie ma kodu do analizy (np. „dla Transit wszystko jest dobrze”). Człowiek nadal musi zatwierdzić wymaganie. Reguła „equivalent tylko po teście” dotyczy propozycji narzędzia, nie osądu człowieka (zapisane w komentarzu modułu).
- **Dane przykładowe:** `samples/inventory/ebo-exit-inventory-example.csv`: kształt tabeli z EBO-17208 (8 domen, 35 wierszy w tych samych liczbach, ten sam rozkład właścicieli z pytajnikami, pusta kolumna Sunset Blocker). **Nazwy wierszy są zmyślone**: to nie jest prawdziwa tabela, tylko sposób na wypróbowanie importu. Prawdziwej tabeli nie mam.
- **Sprawdzone w przeglądarce** skryptem (20 kroków): pusty projekt prowadzi do importu, podgląd nic nie zapisuje, 21 zgadywanych właścicieli, wyłączenie Customers i Companies wymaga powodu, „0 of 32 features can move… 3 left out of scope”, ocena człowieka i zatwierdzenie dają „Can move”, 0 błędów w konsoli.
- **Poza E4:** warunki wstępne z kolumny zależności (E5b; na razie tekst), import z Figmy i Confluence bez ręcznego wklejenia.

**Co zrobiono w E5a (warianty)** (backend: `services/variants.py`, `api/variants.py`, migracja `0005`, testy `tests/test_variants.py`; frontend: `components/Variants.tsx` w karcie funkcji):
- **Wariant to kontekst jednego wymagania** (np. Transit, Home, Workplace dla widoku ładowarek). Ma własną ocenę człowieka (cztery wyniki, uzasadnienie obowiązkowe, można ją cofnąć) i własne pytania (`Question.variant_id`). Dodawanie, ocena i usuwanie to rola eksperta; zadać pytanie o wariant może każdy. Każdy krok jest w historii decyzji (`VARIANT_ADDED`, `VARIANT_ASSESSED`, `VARIANT_REMOVED`).
- **Werdykt funkcji z wariantami to najgorszy z wariantów** (kolejność: zablokowane, wymaga oceny, nie wiadomo, gotowe; „nie wiadomo” jest lepsze niż „wiem, że czegoś brakuje”). Opis wymienia tylko warianty, które ją wstrzymują („Home: Waiting for an answer from Homekeepers; Workplace: Nobody has judged this yet”). Wymaganie nadal musi być zatwierdzone. Pierwszeństwo mają jak dotąd: poza zakresem, zablokowane i pytania do całego wymagania. **Ocena samego wymagania nie jest czytana, gdy są warianty.**
- **Pytanie o wariant wstrzymuje tylko ten wariant**; pytanie bez wariantu wstrzymuje całość. Usunięcie wariantu odrzuca jego otwarte pytania (z powodem), żeby nie zostały jako pytania do całości. Plan wyjścia pokazuje warianty przy funkcji, a w „Waiting for” podaje, którego wariantu dotyczy pytanie.
- **Sprawdzone w przeglądarce** (14 kroków): trzy warianty, ocena Transit z uzasadnieniem, pytanie o Home do Homekeepers wstrzymuje tylko Home, funkcja czyta się jako najgorszy z wariantów, odpowiedź i oceny pozostałych dają „Can move in every variant (Transit, Home, Workplace)”, usunięty wariant przestaje się liczyć, 0 błędów w konsoli.
**Uzupełnienie po E5 (instrukcja i kreator):** `docs/exit-plan.md` opisuje całą ścieżkę od tabeli do planu. Przy jej pisaniu wyszło, że kreator „New project” wymagał repozytorium źródła i celu oraz uruchamiał analizę, więc przypadek „mam tylko tabelę” nie miał drogi w interfejsie. Kreator ma teraz pole „I have a table of the views and processes, and no code to analyse yet”: tylko nazwa aplikacji źródłowej, bez repozytoriów, celu i analizy, a po utworzeniu otwiera plan wyjścia. Przy okazji poprawiony dawny błąd: strzałka „‹” przy linku „Projects” była uszkodzonym znakiem w `styles.css`.

**Właściciel z CODEOWNERS (#09)** (`services/codeowners.py`, testy `tests/test_codeowners.py`; bez migracji): skaner czyta plik CODEOWNERS (`.github/`, potem katalog główny, potem `docs/`, jak GitHub) i zapisuje jego reguły w migawce. Każdy plik z dowodów funkcji jest dopasowywany do reguł **jak u GitHuba: wygrywa ostatnia pasująca reguła**, a reguła bez właściciela odbiera własność. Funkcja dostaje właściciela, którego ma najwięcej jej plików: **CONFIRMED**, gdy wszystkie pliki się zgadzają, **PROBABLE**, gdy nie (nazwany jest ten z największą liczbą plików). Źródło `CODEOWNERS`. **Wpis człowieka (ręczny albo z tabeli) nigdy nie jest nadpisywany**; właściciel z pliku podąża za plikiem i znika, gdy plik nikogo już nie wskazuje. Nazwa wyświetlana: `@org/sparks-team` to „Sparks Team”, a projekt może nadać uchwytowi swoją nazwę (`config.owner_names`). Zapis w historii (`SET_OWNER`, wpisał „CODEOWNERS”). Dwie poprawki z drogi: skrót zawartości lokalnego katalogu (bez gita) uwzględnia teraz pliki CODEOWNERS, a właściciele czytają dowody z bazy, nie przez relację (po analizie w tej samej sesji kolekcja była jeszcze stara, więc dopiero druga analiza zmieniała właściciela). **Poza tym punktem:** pokazanie właściciela w Compare i Architecture oraz tabela „uchwyt, nazwa, kontakt” w interfejsie (na razie tylko przez konfigurację projektu).

**Korekta funkcji** (`PATCH /features/{id}`, `services/feature_edit.py`, karta funkcji: „Correct the feature”): nazwa, grupa i rodzaj (widok, proces, inne) zaimportowanej lub dodanej ręcznie funkcji; u funkcji znalezionej w kodzie tylko rodzaj, bo analiza i tak zapisuje jej nazwę i obszar od nowa. Rola eksperta, zapis w historii (`FEATURE_EDITED`). Poprawione pola zapamiętane w `components.edited`, więc ponowny import tabeli ich nie cofa. Klucz funkcji się nie zmienia, więc tabela nadal ją znajduje. **Uwaga, wynika z klucza:** wiersz, któremu w tabeli zmieniono nazwę lub grupę, jest nowym wierszem (stary zostaje, dopóki ktoś go nie wyłączy z zakresu); opisane w `docs/inventory-import.md`.

**Co zrobiono w E5b (użytkownicy i warunki wstępne)** (backend: `services/users.py`, `services/prerequisites.py`, `api/declared.py`, migracja `0006`, testy `tests/test_declared.py`; frontend: `FeatureUsers.tsx` i `Prerequisites.tsx` w karcie funkcji):
- **Użytkownicy funkcji** (`FeatureUser`): grupa, odczyt albo zapis, pewność (stwierdzone, założone, niezweryfikowane) i skąd to wiadomo; jedna linia na grupę (ponowny wpis tej samej grupy ją zmienia). **Informuje, nie rozstrzyga:** nie zmienia werdyktu. Dodać może każdy, kto wie; usunąć rola eksperta. Zmiany w historii decyzji (`USER_ADDED`, `USER_CHANGED`, `USER_REMOVED`).
- **Warunek wstępny** (`Prerequisite`) to to, na co wymaganie czeka, zadeklarowane przez człowieka: **inne wymaganie projektu** (kończy się samo, gdy tamto jest zaakceptowane) albo **cudza praca** (zespół, system; kończy ją człowiek notatką, co zrobiono). **Wstrzymuje funkcję, dopóki jest otwarty i stwierdzony lub założony** („Waiting for HappySherpas: User and access management.”). **Niezweryfikowany trop jest widoczny i niczego nie wstrzymuje**, tak jak notatka nie jest decyzją. Błędny odrzuca się z powodem; odrzucony można zadeklarować ponownie.
- **To nie jest `Dependency` ze słownika** (tylko z dowodów): nie ma go w rankingu wąskich gardeł ani w widoku Architecture. Dodawać może każdy (jak pytanie); zakończyć lub odrzucić rola eksperta. Plan wyjścia liczy funkcję raz pod tym, kto ją wstrzymuje, i podaje powód („Prerequisite: …”). W słowniku `todo/GLOSSARY.md` (poza repozytorium) warto dopisać termin.
- **Kolumna zależności z tabeli inwentarza** (E4) daje teraz niezweryfikowane warunki wstępne („Depends on Driivz”, po jednym na nazwę, zespół jako kto); ponowny import ich nie dubluje i nie przywraca tych, które człowiek odrzucił.
- **Sprawdzone w przeglądarce** (14 kroków): logowanie czeka na pracę HappySherpas i mówi to, praca oznaczona jako zrobiona (notatka obowiązkowa) uwalnia funkcję, zależność z tabeli jest niezweryfikowanym tropem i niczego nie wstrzymuje, warunek wewnętrzny kończy się sam po zaakceptowaniu wymagania, użytkownicy z pewnością, zmiana grupy zostawia jedną linię, 0 błędów w konsoli.

### Blok 2. Dokończenie funkcji już w aplikacji (robić razem z modelem, gdzie wskazano)
- [ ] **Decyzje po ponownej analizie (#18).** Zrobione: stan „changed since you decided”. Decyzja o mapowaniu pamięta cele, na których zapadła (`Decision.decided_targets`, migracja `0007`); po nowej analizie `services/decision_carry.py` porównuje je z tym, na co analiza mapuje funkcję teraz. Jeśli cele się różnią, mapowanie wraca do kolejki (`NEEDS_REVIEW`, grupa „Changed since you decided”) ze zdaniem „you decided on X; the analysis now maps it to Y” i wpisem analizy w historii; decyzja sprzed tej zmiany (bez zapamiętanych celów) jest przenoszona jak dotąd. Lista „No longer matching”: funkcja, na której ktoś zdecydował, a której ostatnia analiza nie mapuje już na nic, trafia do kolejki decyzji (grupa za „Changed since you decided”). Zostaje widoczne i odwracalne przeniesienie decyzji.
- [ ] **Mapowania i review (#15, #16).** Pełny zestaw wyników decyzji (accept, reject, do przeglądu, poza zakresem, wycofane, oczekujące z właścicielem) i zapis, kto i kiedy zdecydował. Przejmuje to wymaganie plus decyzja o równoważności; mapowanie zostaje jako relacja kandydująca. „Poza zakresem” zapewnia E1.
- [ ] **Luki i rekomendacje (#19–21).** Luka to Functional Gap powiązany z wymaganiem. Luki ze specyfikacji API vs kod (#20) są zrobione: skaner czyta pliki OpenAPI/Swagger (`openapi*.json|yaml`, `swagger*`), `services/api_spec.py` porównuje operacje (metoda i ścieżka, nazwa parametru nie ma znaczenia) z endpointami kodu tej samej usługi, a luka „API spec and code disagree” (średnia) mówi, co jest w specyfikacji bez kodu, a co w kodzie bez specyfikacji; porównywane są tylko operacje, nie kształt żądań i odpowiedzi, a operacja bez własnej funkcji trafia na funkcję tego samego zasobu (szczegóły, potem lista). Luki danych i integracji (#21) nazywają teraz to, czego brakuje, z miejscem w B (encja bez odpowiednika o tej samej nazwie w A, integracja bez niczego tego rodzaju w A, z dowodem w pliku i linii). Luki API, backendu i dostępu (#21) też nazywają, o które endpointy B chodzi, z plikiem i linią (metody HTTP, których A nie oferuje; endpointy B, którym nic nie odpowiada w A; endpointy chronione regułą dostępu, a po stronie A nic nie jest chronione). Brakuje oznaczania powiązań po nazwach z systemami zewnętrznymi (ręczne przypisanie rekomendacji do epiku lub ticketa (#19) jest zrobione: pole `Recommendation.ticket`, migracja `0008`, zachowane przy nowej analizie, edytowane w karcie zadania).
- [ ] **Uruchomienie etapami (#03).** Zrobione: ponowne uruchomienie od wybranego etapu. Zrobione: analiza, która się zatrzymała, startuje od etapu, w którym stanęła (`services/orchestrator.stages_done`, `POST /analyses/{id}/rerun` na uruchomieniu `FAILED`): wcześniejsze etapy są przejmowane, nie liczone od nowa, a start po etapie, którego nie osiągnęła, jest odrzucany (409 `stages_missing`, z podpowiedzią, od którego zacząć); workflow mówi `retry_from`, a etapy zakończone w takim uruchomieniu mają znacznik „partial” („Done, run not whole”). To start od etapu, nie ponowienie samego jednego etapu: etapy po nim liczą się znów. Scan jest osobnym zadaniem od początku (`POST /repositories/{id}/scans`; analiza bierze ostatnie ukończone snapshoty i sama skanuje tylko to, co nigdy nie było skanowane); krok „Functional Discovery” w workflow mówi teraz, ile repozytoriów jest przeskanowanych, i nazywa nieudany skan z powodem. Zostaje to, że wyniki częściowego uruchomienia (poza listą etapów) nie są jeszcze pokazywane na innych ekranach, bo te czytają ostatnie ukończone. Etapy stają się krokami Assessment Workflow; **robić razem z blokiem 3**.
- [ ] **Katalog funkcji i dowody (#08, #10).** Zmiana nazwy, scalanie, dzielenie i ukrywanie funkcji, zachowanie edycji po ponownym skanie, dowody zostają przy artefakcie. Zrobione: poprawka nazwy, grupy i rodzaju (widok albo proces) funkcji dodanej ręcznie lub z importu tabeli, zapamiętana tak, że ponowny import jej nie cofa (rodzaj można ustawić każdej funkcji; nazwy i grupy funkcji znalezionej w kodzie nie da się poprawić, bo każda analiza zapisuje je od nowa). Brakuje scalania, dzielenia i ukrywania funkcji (scalanie obszarów, nie funkcji, jest w „Canonical Business Capability Model”).
- [x] **Skaner a wtyczki (#02, #04–06).** Widok „co narzędzie potrafi odczytać, a czego nie” per repozytorium, jawna blokada zapisu do analizowanych repozytoriów, oznaczanie usług nieanalizowanych jako „not analysed”. Zrobione dla tego bloku (parsery Spring, bramek i Angulara, czyli #04–07, są dalej w bloku 6): „not analysed” w wersji z deklaracji (system lub zespół, na którego pracę funkcja czeka) jest na stronie Architecture; jawna blokada zapisu: skaner może uruchomić tylko `git clone`, `rev-parse` i `status` (inne polecenie jest odrzucane przed startem gita), a `GIT_OPTIONAL_LOCKS=0` sprawia, że `git status` nie dotyka nawet indeksu cudzego repozytorium; widok „co narzędzie potrafi odczytać” w karcie repozytorium (`GET /repositories/{id}/readability`, `services/scan_coverage.py`): jakie rodzaje plików odczytano i co się z nich bierze, co znaleziono, jakich rodzajów plików nie umie czytać (z liczbą), ile plików było za dużych, czego narzędzie nie czyta nigdy, i że tylko czyta.
- [x] **Bezpieczeństwo AI (#12, #13).** Rejestr tego, co wysłano do modelu (audyt), limity kosztu na uruchomienie i miesiąc z alertem przy 80%, zatrzymanie etapów AI po przekroczeniu limitu, ponowne użycie wcześniejszych wyników AI. Zrobione: rejestr (`AiCall`, migracja `0014`, `services/ai_register.py`): każde zapytanie do modelu z tekstem tak, jak poszedł (fragmenty kodu już bez sekretów), plikami, funkcjami do porównania, tokenami i ceną; `GET /projects/{id}/ai-calls` i `GET /ai-calls/{id}`; po zamknięciu migracji tekst jest usuwany, a zapis zostaje; limity `MIP_LLM_RUN_BUDGET_USD` i `MIP_LLM_MONTH_BUDGET_USD` (po osiągnięciu nie ma kolejnych wywołań, reszta mapowań idzie ze słownika i jest oznaczona do przeglądu; wywołania w toku kończą się, więc limit można przekroczyć o ich koszt); `GET /ai/spend` i baner przy 80% i 100% miesiąca. Ponowne użycie wcześniejszych wyników AI: to samo zapytanie (ten sam tekst, ta sama wersja promptu, ten sam projekt) nie jest wysyłane i opłacane drugi raz, odpowiedź jest brana z rejestru (`AiCall.response`, `reused_from`, migracja `0015`); zapis o ponownym użyciu ma koszt 0, a podsumowanie analizy mówi, ile odpowiedzi użyto ponownie; nie dotyczy modelu demo (jest darmowy) ani odmów i błędów (nie ma odpowiedzi do zachowania). Brakuje widoku rejestru w interfejsie (jest API).
- [ ] **Weryfikacja testami (#26, #27).** Izolowane środowisko z limitami zasobów i bez sekretów produkcyjnych (#26); twarda reguła „verified tylko z testu” (#27).

### Blok 3. Silnik i interfejs strategiczny (po E1–E5)
**B. Functional Equivalence Engine.**
- [x] Specyfikacja silnika, siedem etapów: Semantic, Behavioral, Structural, UI Journey, Equivalence Mapping, Evidence & Verification, Equivalence Assessment. Odnieść do istniejących etapów (scan, chains, catalogue, mappings, gaps). Zrobione w `docs/engine.md`: dla każdego etapu miejsce w kodzie, co czyta i zapisuje, dowód, decyzja człowieka i czego jeszcze nie umie; ośmiokrokowy proces jest widokiem tych samych etapów.
- [ ] **Canonical Business Capability Model.** Krok 1 z `docs/capability-model.md` zrobiony przy rekomendowanych odpowiedziach na cztery pytania (jedna możliwość na funkcję, scala i zmienia nazwy ekspert, plan wyjścia grupuje po możliwościach, nieznana nazwa trafia po aliasie): `CapabilityAlias` (migracja `0010`), `services/capabilities.py`, `GET /projects/{id}/areas` (lista z aliasami i liczbami; `GET /projects/{id}/capabilities` to nadal zwykła lista nazw dla filtrów), `PATCH /capabilities/{id}` (nowa nazwa, stara zostaje aliasem), `POST /capabilities/{id}/merge`; zaakceptowane mapowanie dołącza funkcje A do możliwości funkcji B; skan, import tabeli i korekta trafiają przez alias do możliwości, która została. Ekran „Areas” w planie wyjścia (lista obszarów z innymi nazwami i liczbami, zmiana nazwy, „Put into…”) jest zrobiony i sprawdzony w przeglądarce. Krok 2 zrobiony: funkcja pamięta, dlaczego jest w obszarze (`Feature.capability_source`, migracja `0013`: z nazwy ze skanu, z importowanej tabeli, z zaakceptowanego mapowania albo od człowieka; skan nie nadpisuje tego, co powiedział człowiek lub mapowanie), a panel „Areas” pokazuje to słowami („In it 11 by name, 1 from an accepted mapping”). Brakuje kroku 3 (N:M). Oryginalny opis pozycji: kanoniczne możliwości niezależne od nazw (np. `Customer Search` w B i `Party Lookup` w A), relacje N:M, pewność, dowody, korekta człowieka; dopasowanie po znaczeniu, zachowaniu, danych, regułach, rezultatach.
- [ ] **Analiza frontendu na trzech poziomach** (pierwszy kawałek zrobiony: `docs/ui-journey.md`, `services/ui_journey.py`, `GET /projects/{id}/ui-journeys`; skan czyta komponenty, wywołania API i linki, wylicza ścieżki od wejść do operacji, a krok „UI Journey Analysis” i jego panel porównują B z A po mapowaniach; Angular w różnych wersjach jest obsłużony według `package.json` (trasy zagnieżdżone i leniwe, szablony `.html`, serwisy wstrzyknięte w konstruktorze lub przez `inject()`, komponenty samodzielne od 14); brakuje formularzy, menu, komponentów osadzonych w ekranie i luki z `NOT_REACHED`; do sprawdzenia na prawdziwych repozytoriach eBO i EVA): Business User Journey, Functional UI Capabilities, Technical UI Implementation (tylko kontekst). Nie porównujemy bezpośrednio komponentów, ekranów ani wyglądu.
- [ ] **Confidence score i częściowa równoważność**, obsługa N:M.
- [ ] **Wymagane dowody per typ oceny** oraz zasady human review i zatwierdzania mapowań.

**C. UI / UX.**
- [x] **Functional Equivalence Assessment Workflow.** Ośmiokrokowy proces (Functional Discovery … Equivalence Assessment). Status kroku: `NOT_STARTED`, `IN_PROGRESS`, `COMPLETED`, `NEEDS_REVIEW`, `BLOCKED`, `FAILED`, `SKIPPED`. `COMPLETED` oznacza zakończoną analizę, nie pozytywny wynik. Zrobione: strona Assessment i `GET /projects/{id}/assessment-workflow` (`services/workflow.py`); status jest wyliczany z uruchomień agentów, nic nie jest zapisywane.
- [x] **Widok szczegółowy kroku:** cel, wyniki, dowody, problemy i różnice, pewność, decyzje wymagane od człowieka. Zrobione w panelu kroku: cel, zakres, fakty (wyniki), problemy i różnice, pewność, decyzje wymagane od człowieka, wcześniejsze uruchomienia oraz dowody: do pięciu miejsc, na których stoi wynik kroku, każde z funkcją, plikiem, linią i typem źródła (odkrywanie: z czego znaleziono funkcje; analiza semantyczna i mapowanie: dowody zmapowanych funkcji, najpierw czekających na decyzję; analiza behawioralna: linie, w których widać różnicę; strukturalna: dowody otwartych luk). Kroki, które nie stoją na pliku (UI Journey, ocena), nie mają dowodów.
- [x] **Rozdzielić trzy elementy:** Assessment Workflow (postęp), Assessment Results (wyniki, dowody, różnice), Equivalence Decision (końcowa ocena i decyzja człowieka). Zrobione: strona Assessment ma trzy osobne sekcje „Workflow”, „Results” i „Decision”, a odpowiedź API trzy osobne części (`steps`, `results`, `decision`). Dowody są w krokach (panel kroku), a sekcja „Results” pokazuje wyniki i różnice.
- [x] **Ponowne uruchomienie wybranego kroku** bez utraty historii. Zrobione jako start od wybranego kroku (kroki po nim liczą się znów, wcześniejsze są przejmowane z tych samych commitów); poprzednie uruchomienie zostaje w historii kroku. Ponowienie samego jednego kroku jest opisane przy #03.
- [ ] **Functional Migration Map.** Rozwinąć Compare (Overview, Focused Comparison, Architecture Detail; dwie kolumny B i A, domeny, capabilities, features, N:M, nie wszystkie połączenia naraz). Kolory: zielony przejęta i zweryfikowana, szary źródłowa odwzorowana, biały z przerywaną ramką brak odpowiednika, żółty potencjalny odpowiednik do weryfikacji.
- [ ] **Migration Control Center** i **Replacement Readiness Dashboard** (po bloku 4).
- [ ] **Widoki Evidence, uzasadnień, różnic funkcjonalnych i końcowego Equivalence Assessment Result.**

### Blok 4. Ciągła analiza i gotowość
- [x] Webhooki GitHub i Incremental Analysis Engine (webhook z podpisem, zmiany oczekujące, „Rescan and analyse” tylko zmienionych repozytoriów; bez automatycznego uruchamiania analizy).
- [ ] **Migration State Engine.** Timeline zrobiony; silnik stanu nadal do zrobienia. Zmiana kodu nie oznacza automatycznie zakończenia migracji.
- [ ] **Wpływ zmian.** Zmiany w A mogą realizować istniejące wymagania, zmiany w B mogą zmieniać zakres. Mechanizm ponownej oceny zmienionych funkcji (razem z #18).
- [x] Kryteria gotowości do wyłączenia B (pierwszy zakres). Poza tym zakresem: reguły biznesowe z analizy, zależności z architektury, sygnały użycia, dashboard portfelowy.
- [ ] **Warunki wyłączenia Aplikacji B** i **Source Retirement Readiness.**

### Blok 5. Walidacja koncepcji
- [ ] **PoC na dwóch realnych aplikacjach**, jedna domena, 20–30 funkcji o różnych nazwach i implementacjach, w tym zmiany UI i technologii frontendowej (razem z „Pilot na prawdziwych repozytoriach”). Realny przypadek to eBO → EVA.
- [ ] **Metryki jakości:** precyzja i kompletność wykrywania funkcji, precyzja mapowania, jakość wykrywania braków, kompletność dowodów, oszczędność czasu analityków, nakład na review. Raport pokrycia z wierszy referencyjnych jest metryką wejściową (cel 90%).
- [ ] **Pozycjonowanie i zakres MVP.** Zatwierdzić „Continuous Functional Replacement Assurance” i zdefiniować zakres MVP.

### Blok 6. Pozostałe usprawnienia (kolejność: wartość do kosztu)
- [x] Kolejka decyzji jako strona główna (#17). Zostają: luki do potwierdzenia, pytania do mnie (z E2). Pomiar czasu i skróty klawiszowe (U05) są niżej.
- [x] Wiersze referencyjne i raport pokrycia (#11).
- [ ] **Zależności i wąskie gardła (#23).** Zależności tylko z dowodów, sumowane do funkcji, z węzłami „not analysed”; ranking top 10 wąskich gardeł. Warunki wstępne z E5 nie wchodzą do tego rankingu.
- [x] **Eksport i widoki tylko do odczytu (#25).** Zrobione (zostaje drobiazg: przyciski zmieniające dane nie są ukrywane viewerowi, tylko odrzucane): eksport planu wyjścia jako CSV lub Markdown (`GET /projects/{id}/exit-plan/export?format=csv|markdown`) z identyfikatorem analizy i commitami, z tymi samymi liczbami co ekran (`services/exit_export.py`; komórka wyglądająca na formułę jest zapisana jako tekst). Plan wyjścia ma przyciski „Export CSV” i „Export report” (pobranie z nagłówkami logowania, sprawdzone w przeglądarce testem `e2e/downloads.spec.ts`). Widok tylko do odczytu zrobiony jako rola `viewer` (grupa w `MIP_AUTH_ROLES`): każda zmiana jest odrzucana (403 `read_only`), `/me` mówi `read_only`, a interfejs pokazuje baner „You are a viewer”; ktoś, kto jest też `domain_expert`, jest ekspertem. Przyciski zmieniające dane nie są jeszcze ukrywane dla viewera, tylko odrzucane. Do wdrożenia: grupa Okta „MIP Viewers” i wpis w `MIP_AUTH_ROLES`.
- [x] **Zamknięcie migracji (#28).** Zrobione po stronie API (`services/closure.py`): `POST /projects/{id}/closure` (rola eksperta, trzeba wpisać nazwę projektu) usuwa surowe fragmenty kodu (wycinki w skanie i w funkcjach, cytaty w dowodach i lukach), a decyzje, mapowania, luki, wymagania i plan zostają; zamknięty projekt nie przyjmuje skanu ani analizy, a nadpisanie konfiguracji go nie otwiera; `GET /projects/{id}/closure` mówi, czy jest zamknięty. Nie da się tego cofnąć. Na stronie Setup jest sekcja „Close the migration” z panelem, który wymaga wpisania nazwy projektu (przycisk jest wyłączony, dopóki nazwa się nie zgadza), po zamknięciu baner z autorem, datą i powodem, a na liście projektów podpis „Closed”; sprawdzone w przeglądarce.
- [x] **Status krawędzi i wiarygodność dowodów (G5, G6).** Mapowanie ma `edge_status`: `CONFIRMED` (człowiek zdecydował), `CONFLICTING` (odrzucone, odesłane przez analizę po zmianie celów albo kod pokazuje różnice o wadze wysokiej lub krytycznej), `INFERRED` (propozycja narzędzia); dowód ma `source_type`: kod, specyfikacja, konfiguracja, dokumentacja lub test (`services/trust.py`). Wywiad nie jest dowodem z repozytorium, jest w deklarowanych faktach z pewnością. Widoczne w karcie mapowania; wyliczane, nic nie jest zapisywane.
- [x] **Węzły `EXTERNAL / NOT_ANALYZED` w Architecture (G4, T08).** Zrobione w wersji z deklaracji: system lub zespół, na którego pracę czeka funkcja (zewnętrzny warunek wstępny, otwarty), jest na stronie Architecture w sekcji „Not analysed” z funkcjami, które na nim polegają; te, o których nie wiadomo, że są nieszkodliwe, są pokazane jako zagrożone (`services/not_analysed.py`, `GET /projects/{id}/not-analysed`). Zależności wykryte w kodzie (z dowodów) nadal czekają na #23.
- [x] **Reguły priorytetu luk (T22).** Priorytet zadania rośnie o jeden stopień, gdy funkcja jest Sunset Blockerem (YES), i o jeden, gdy ma co najmniej 3 grupy użytkowników stwierdzone lub założone (niezweryfikowany trop nie liczy się); nigdy nie maleje, najwyżej P1, a powód jest wpisany w opis zadania (`services/gap_priority.py`). Priorytet ustawiony ręcznie zostaje (`Recommendation.priority_by_hand`, migracja `0009`).
- [x] **Readiness na poziomie epiku (T28).** Obszar planu wyjścia (grupa funkcji) mówi, czy jego zakres jest gotowy do zobowiązania: nie jest, gdy jest w nim funkcja jeszcze nieoceniona albo praca bez właściciela, i podaje, ile tego jest (`commit_state` w `services/exit_plan.py`). To nie mówi, że praca jest zrobiona.
- [x] **Pole na sygnały użycia funkcji źródłowej (G12).** Tylko pole i wpis ręczny, bez integracji: `FeatureUsage` (migracja `0011`; liczba użyć w oknie dni, data ostatniego użycia, skąd wiadomo i pewność), `POST /requirements/{id}/usage` dla każdego, kto wie, wpisy zostają (najnowszy jest odpowiedzią), sprzeczność („0 użyć w oknie, a ostatnie użycie w nim”) jest odrzucana, wpis trafia do historii decyzji. Widoczne w karcie funkcji w planie wyjścia i jako kolumna `usage` w eksporcie CSV. Niczego nie rozstrzyga: werdykt się nie zmienia. Telemetria „akcje w źródle = 0” zostaje w 1.5.
- [x] **Pomiar czasu review i skróty klawiszowe (U05).** Karta mapowania: `A` przyjmij, `R` odrzuć, `D` zamierzona różnica (ekspert), `N` do ponownej analizy; w kolejce `J` i `K` przechodzą do następnej i poprzedniej pozycji; skróty nie działają, gdy ktoś pisze w polu (`useShortcuts`). Interfejs mierzy czas od otwarcia karty do decyzji i wysyła go (`Decision.spent_seconds`, migracja `0012`, do godziny); `GET /projects/{id}/review-time` daje liczbę, sumę, medianę i najdłuższy czas, ogółem i na rodzaj decyzji (decyzje bez pomiaru i odesłane przez analizę się nie liczą). To miara wysiłku, nie jakości decyzji. Nie ma jeszcze widoku z tą liczbą; to źródło dla metryk „nakład na review” i „oszczędność czasu analityków” (blok 5).
- [x] **Raport znalezisk sekretów przez API (T07).** Skan zapisuje miejsce, w którym coś wygląda na sekret (plik, linia, rodzaj), nigdy wartość; czyta pliki kodu oraz konfiguracji (`.env*`, `.properties`, `.yml`, `.yaml`, `.ini`, `.toml`, `.cfg`, `.conf`); wartość czytana ze środowiska lub zastępcza się nie liczy (`services/secret_findings.py`). `GET /projects/{id}/secret-findings` zwraca listę i repozytoria, których jeszcze nie przeskanowano. To podpowiedź, nie audyt. Brak widoku w interfejsie.
- [x] **Eksport łańcucha i grafu jako Markdown i Mermaid z SHA analizy (T15, T29).** Zrobione dla grafu architektury (usługi B i A, linie z liczbą wspólnie zmapowanych funkcji): `GET /projects/{id}/architecture-export?format=mermaid|markdown|json` z identyfikatorem analizy i commitami w nagłówku (`services/graph_export.py`). Łańcuch wywołań (ekran → kontroler) czeka na wtyczki parserów; przycisku w interfejsie nie ma.
- [ ] Endpoint z gotowym widokiem porównawczym (dopiero powyżej 20 000 pozycji) i eksport Structurizr DSL (pominięty świadomie).
- [x] Ocena zgodności specu ze stackiem: stack bez zmian (zasada 9).

### Nie teraz (świadomie na koniec)
- [ ] Wtyczki parserów i łańcuch wywołań (#04–07): Spring, gateway, Angular, łańcuch ekran → kontroler z oznaczeniem confirmed / inferred. Duży koszt; sens przy rzeczywistym eBO → EVA, nie przy demo.
- [ ] Dostawca AI i limity kosztów w pełnej formie (#12, #13, #30), po zatwierdzeniu dostawcy i limitu.
- [ ] Opisy funkcji pisane przez AI (#14).
- [ ] Wdrożenie na wspólnej maszynie zespołu (#29), pomiar KPI pilotażu (#31), raport pilotażu i decyzja o skalowaniu (#32).
- [ ] Test użyteczności z ekspertem (U06), razem z KPI.
- [ ] Embeddings do kandydatów mapowania (T19), po ocenie zgodności ze stackiem.
- [ ] Pilot na prawdziwych repozytoriach (T02, T08): cztery repozytoria z przypiętymi SHA i trzy specyfikacje SwaggerHub (`api-for-ebo-fe`, `api-for-evapl-fe`, `internal-api`).

### Po MVP
- [ ] **1.1** Kolejne domeny (roaming EVP-6462, Fees EVP-5744), kolejne serwisy za BFF, eventy i kolejki jako pełne kontrakty. Warunek: KPI MVP osiągnięte.
- [ ] **1.2** Integracja z Jira (zadania po akceptacji, import hierarchii epików). Warunek: rekomendacje uznane za użyteczne.
- [ ] **1.3** Integracja z rejestrem API (SwaggerHub), wykrywanie dryfu spec ↔ kod.
- [ ] **1.4** Walidacja migracji danych i porównanie schematów.
- [ ] **1.5** Sygnały użycia (telemetria „akcje w źródle = 0”), analiza ciągła.
- [ ] **1.6** Zaawansowane E2E i porównanie zachowania A/B.
- [ ] **2.x** Propozycje zmian i PR z human approval; wiele par źródło/cel, widoki portfelowe, kolejne frameworki.

### Poza aplikacją
- [ ] **Bypass dla automatycznych wydań.** Poprosić DevOps o dodanie `github-actions[bot]` do bypass list rulesetu `branch-protection-main`. Do tego czasu każde wydanie wymaga ręcznego PR-a `chore(release): X.Y.Z`.
- [ ] **Tłumaczenie planu i `docs/` na angielski** (interfejs i generowane teksty są już po angielsku).

## 10. Decyzje otwarte (przed E1)

1. ~~Wariant a osobne wymagania.~~ Rozstrzygnięte w E5a: **warianty jednego wymagania** (prostsze dla laika, a odpowiedzi innych zespołów dotyczą części jednego wiersza).
2. **Kto ustawia Sunset Blocker i zakres.** W historyjce PM, potem być może grupa wyjścia z eBO (jej nazwa i mandat nie są zdefiniowane). Proponuję istniejącą rolę zatwierdzającą, bez nowej roli; każda zmiana to decyzja, więc jest w dzienniku.
3. **Nazwa „widok”.** W repo „view” znaczy ekran UI. W modelu proponuję neutralną „funkcję” z rodzajem, a w etykietach brać nazwę z projektu (widok, proces).
4. **Jira.** Klucz i link jako zwykły tekst (proponowane) czy integracja. Integracja jest w 1.2.
5. **Kryteria Sunset Blockera.** Nie są jeszcze zdefiniowane po stronie biznesu (PM decyduje na początku). Narzędzie wymaga tylko, by odpowiedź miała kryterium w tekście.

## 11. Poza zakresem

- Automatyczne czytanie Figmy i Confluence.
- Własny proces zatwierdzania spoza istniejących ról.
- Prognozowanie terminu: pokazujemy liczby i to, co zagraża datą.
- Przepisywanie istniejących statusów (`MigrationStatus` zostaje).
- Samo przeprowadzenie migracji M4 i cudze wiersze eBO poza zebraniem odpowiedzi.

## 12. Pliki źródłowe tego planu

- `todo/todo.md` i `todo/ebo-17208-plan.md` zostały scalone tutaj. Od tej chwili **ten plik jest źródłem prawdy** o kolejności i zakresie; oba wymienione pliki zostają do czasu decyzji, co z nimi zrobić, i nie należy ich już edytować.
- Nadal obowiązujące specyfikacje: `todo/functional-equivalence.md` (zatwierdzona), `todo/data-model.md`, `todo/replacement-readiness.md`, `todo/GLOSSARY.md`, `todo/.scratch/mip/spec.md` (materiał źródłowy).
