# Silnik oceny równoważności: siedem etapów i co z nich już jest

Ten dokument odnosi etapy silnika z planu (`docs/plan.md`, blok 3) do tego, co narzędzie robi dziś. Nie opisuje nowego kodu: mówi, który etap ma które miejsce w kodzie, co czyta, co zapisuje, na czym się opiera i czego jeszcze nie umie. Ośmiokrokowy proces dla człowieka (`GET /projects/{id}/assessment-workflow`, `services/workflow.py`) jest widokiem tych samych etapów: nic w nim nie jest zapisywane, każdy krok jest wyliczany z uruchomień agentów, mapowań, luk, weryfikacji i wymagań.

## Jak czytać

- **Etap** to jedna rzecz, którą silnik robi z kodem obu aplikacji.
- **Dowód** to wskazanie pliku, linii i commitu (`Evidence`); wynik bez dowodu nie jest przyjmowany (`DiscoveredFeature` wymaga co najmniej jednego).
- **Decyzja człowieka** jest osobno od wyniku: etap może być zakończony ze złym wynikiem, a to, co ludzie zdecydowali, jest w historii decyzji (`Decision`), nigdy w wyniku etapu.
- **Stan** dla etapu: gotowe, częściowo, brak.

## Przegląd

| # | Etap silnika | Miejsce w kodzie | Stan |
|---|--------------|------------------|------|
| 0 | Skan (wstęp do etapów) | `services/scanner.py`, `services/api_spec.py`, `services/secret_findings.py`, `services/codeowners.py` | gotowe dla Java/Kotlin, Python, JS/TS; bez wtyczek parserów |
| 1 | Semantic Analysis | `agents/semantic_mapping.py` (+ `agents/llm.py`), `agents/vocabulary.py` | częściowo: słownik zawsze, model językowy tylko z dostawcą AI |
| 2 | Behavioral Analysis | `agents/behavior.py` | częściowo: parametry i treść żądań |
| 3 | Structural Analysis | `agents/architecture.py`, `agents/feature_discovery.py`, `agents/gap_analysis.py` | gotowe dla usług, API, danych, integracji; bez łańcucha wywołań |
| 4 | UI Journey Analysis | `services/ui_journey.py`, `ui_artifacts` w `services/scanner.py` | częściowo: ekrany, wywołania API, linki, kliknięcia do operacji i porównanie B z A; bez formularzy, menu i wspólnych komponentów (`docs/ui-journey.md`) |
| 5 | Equivalence Mapping | `agents/semantic_mapping.py`, `services/decision_carry.py`, `services/trust.py` | gotowe: N:M, pewność, decyzja człowieka, stan krawędzi |
| 6 | Evidence & Verification | `Evidence`, `services/verification.py`, `services/trust.py` | częściowo: dowody są, testy na commicie celu tylko jako uruchomienia |
| 7 | Equivalence Assessment | `services/requirements.py`, `services/verdict.py`, `services/exit_plan.py` | gotowe: ocena na wymaganiu, werdykt wyliczany |

Kolejność etapów 1–4 nie jest sztywna: pierwsze dwa wypełniają mapowanie, trzeci luki, a czwarty jeszcze nie istnieje. Etapy 5–7 zawsze idą po nich.

## Etapy

### 0. Skan

- **Czyta:** repozytorium (adres git albo ścieżka), jedno po drugim, tylko do odczytu.
- **Zapisuje:** `RepositorySnapshot` na jednym commicie: usługi, artefakty (endpointy, trasy, encje, integracje, testy, operacje ze specyfikacji, miejsca sekretów, bez wartości), plus plik CODEOWNERS.
- **Dowód:** każdy artefakt ma plik i linię; wycinki kodu są ucinane i pozbawione sekretów (`redact`), a po zamknięciu migracji usuwane.
- **Czego nie umie:** wtyczek parserów dla Spring, gatewayów i Angulara, więc nie widzi łańcucha ekran → kontroler (`todo` w planie, blok 6).

### 1. Semantic Analysis

- **Czyta:** cechy obu stron (`Feature`) i słownik synonimów projektu.
- **Zapisuje:** kandydatów mapowania z wynikiem i uzasadnieniem (`MappingTarget`), `method` (`heuristic`, `llm`, `heuristic_fallback`) i zużycie modelu.
- **Dowód:** uzasadnienie wskazuje cechy i pliki; model dostaje tylko ucięte, pozbawione sekretów fragmenty.
- **Decyzja człowieka:** mapowanie poniżej progu 0,8 trafia do przeglądu.
- **Czego nie umie:** kanonicznych możliwości niezależnych od nazw (osobna pozycja planu); bez dostawcy AI krok jest pomijany, a działa słownik.

### 2. Behavioral Analysis

- **Czyta:** endpointy mapowanych par: parametry zapytania i treść żądania.
- **Zapisuje:** `findings` na mapowaniu, z wagą i oznaczeniem „możliwa celowa różnica”.
- **Czego nie umie:** reguł biznesowych, walidacji, wyników ani scenariuszy.

### 3. Structural Analysis

- **Czyta:** usługi, artefakty, pokrycie wymiarów mapowania.
- **Zapisuje:** `Gap` na mapowaniu z kategorią, wagą i dowodami (w tym luki ze specyfikacji API względem kodu i nazwane encje i integracje bez odpowiednika), potem `Recommendation` z priorytetem (z uwzględnieniem Sunset Blockera i liczby grup użytkowników).
- **Czego nie umie:** powiązań po nazwach z systemami zewnętrznymi (jest tylko deklarowany warunek wstępny) i zależności z dowodów (#23).

### 4. UI Journey Analysis

- **Czyta:** artefakty frontendu ze skanu: trasy, komponenty, wywołania API i linki między ekranami.
- **Wylicza** (nic nie zapisuje): ekrany, krawędzie między nimi, wejścia, najkrótszą ścieżkę do każdej operacji i, przez mapowania, czy interfejs A prowadzi do tego, co w B (`REACHED`, `NOT_REACHED`, `NO_COUNTERPART`).
- **Czego nie umie:** formularzy i pól, menu, wywołań z komponentów współdzielonych, klientów generowanych ze specyfikacji; `NOT_REACHED` nie jest jeszcze luką w liście luk. Szczegóły i pytania: `docs/ui-journey.md`. Bez porównywania wyglądu.

### 5. Equivalence Mapping

- **Czyta:** wyniki etapów 1–3.
- **Zapisuje:** `FeatureMapping` z celami (dowolna liczba, albo żadnego), `review_status` i `edge_status` (potwierdzone, sprzeczne, wnioskowane).
- **Decyzja człowieka:** przyjęcie, odrzucenie, „zamierzona różnica”; decyzja pamięta cele, na których zapadła, i po nowej analizie wraca do przeglądu, gdy cele się zmienią albo mapowanie zniknie (`decision_carry`, kolejka decyzji).

### 6. Evidence & Verification

- **Czyta:** dowody cech, uruchomienia testów na celu.
- **Zapisuje:** `VerificationRun` z wynikiem i `source_type` dowodu (kod, specyfikacja, konfiguracja, dokumentacja, test).
- **Czego nie umie:** twardej reguły „zweryfikowane tylko z testu” (#27) i izolowanego środowiska z limitami (#26).

### 7. Equivalence Assessment

- **Czyta:** wymagania (`MigrationRequirement`), ocenę (`EquivalenceAssessment`), pytania, warianty, warunki wstępne i użytkowników.
- **Zapisuje:** ocenę na wymaganiu i decyzje w historii; **werdykt (READY, NEEDS_WORK, BLOCKED, UNKNOWN, OUT_OF_SCOPE) jest wyliczany, nie zapisywany**, więc nie może się rozjechać z danymi.
- **Wyjście:** plan wyjścia, eksporty, gotowość obszaru do zobowiązania.

## Zasady wspólne

1. **Wynik etapu i decyzja człowieka to dwie rzeczy.** `COMPLETED` znaczy „analiza skończona”, nie „wynik dobry”.
2. **Nic nie jest nadpisywane.** Nowa analiza dodaje uruchomienia obok starych; stare zostają do odczytu. Ponowne uruchomienie od etapu bierze wcześniejsze etapy z uruchomienia bazowego (te same commity).
3. **Decyzja przeżywa ponowną analizę tylko wtedy, gdy nadal obowiązuje** (cele się zgadzają); inaczej wraca do przeglądu z wyjaśnieniem.
4. **Niepewność jest powiedziana słowami, nie liczbą:** certainty deklarowanych faktów (stwierdzone, założone, niezweryfikowane), status krawędzi, typ źródła dowodu. Zaufanie (`confidence`) tylko porządkuje kolejkę w obrębie grupy.
5. **Brak dowodu to nie dowód braku.** Usługa, której nie przeskanowano, jest „not analysed”, a nie „bez zależności”.

## Co zostaje (kolejność wynika z planu)

1. Kanoniczny model możliwości (`Canonical Business Capability Model`) i dopasowanie po znaczeniu, zachowaniu, danych i regułach, nie po nazwach.
2. UI Journey Analysis: formularze, menu, wspólne komponenty i luka z `NOT_REACHED` (pierwszy kawałek jest zrobiony).
3. Wyniki każdego etapu zaraz po jego zakończeniu z oznaczeniem „partial”, ponowienie jednego nieudanego etapu i etap skanu osobno (#03).
4. Wymagane dowody per typ oceny i zasady zatwierdzania mapowań.
5. Widok szczegółowy kroku i rozdzielenie trzech elementów w interfejsie: postęp, wyniki, decyzja.
