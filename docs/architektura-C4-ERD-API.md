*Pakiet projektowy: architektura C4, model danych ERD i backlog API*

Założenia wejściowe: aplikacja A jest systemem docelowym, aplikacja B
jest migrowana do A; architektura mikroserwisowa; repozytoria
rozdzielone; zakres obejmuje frontend i backend.

# 1. Decyzje architektoniczne

-   Jednostką analizy jest funkcjonalność biznesowa, a nie repozytorium
    ani pojedynczy mikroserwis.

-   Każdy wynik analizy musi mieć dowody: snapshot/commit, repozytorium,
    ścieżkę, symbol i opcjonalnie zakres linii.

-   AI proponuje odkrycia, mapowania i luki; człowiek zatwierdza decyzje
    niejednoznaczne.

-   Status FUNCTIONALLY_VERIFIED może nadać wyłącznie pozytywny wynik
    uruchomionych testów lub równoważnego procesu weryfikacji.

-   Wyniki są wersjonowane względem konkretnych commit SHA aplikacji A i
    B.

-   MVP działa w trybie read-only wobec repozytoriów i nie wykonuje
    automatycznych commitów ani wdrożeń.

# 2. C4 -- System Context

MIP jest narzędziem analitycznym używanym przez zespoły migracyjne,
architektów, developerów i QA. Odczytuje kod obu aplikacji, buduje
katalog funkcjonalności, mapuje odpowiedniki i wskazuje luki.

> flowchart LR\
> User\[Zespół migracyjny / Architekt / QA\]\
> MIP\[MIP - Migration Intelligence Platform\]\
> A\[System A - docelowy\]\
> B\[System B - źródłowy\]\
> Git\[GitHub / GitLab / Azure DevOps\]\
> CI\[CI / środowisko testowe\]\
> LLM\[LLM Provider\]\
> User \--\>\|analiza, przegląd, decyzje\| MIP\
> MIP \--\>\|read-only checkout\| Git\
> Git \--\> A\
> Git \--\> B\
> MIP \--\>\|analiza semantyczna\| LLM\
> MIP \--\>\|testy kontraktowe / integracyjne\| CI\
> CI \--\>\|wyniki weryfikacji\| MIP

# 3. C4 -- Container

Proponowany podział kontenerów logicznych. Na MVP mogą być wdrożone jako
modularny backend i osobne workery; nie ma potrzeby od razu tworzyć
osobnego mikroserwisu dla każdego agenta.

> flowchart TB\
> U\[Użytkownik\] \--\> FE\[Web UI - React + TypeScript\]\
> FE \--\> API\[API - FastAPI\]\
> API \--\> DB\[(PostgreSQL + pgvector)\]\
> API \--\> ORCH\[Orchestrator / Workflow Engine\]\
> ORCH \--\> SCAN\[Repository Scanner\]\
> ORCH \--\> CODE\[Code Intelligence\]\
> ORCH \--\> AI\[AI Analysis Layer\]\
> ORCH \--\> VERIFY\[Verification Worker\]\
> SCAN \--\> GIT\[Git Provider\]\
> CODE \--\> DB\
> AI \--\> LLM\[LLM Gateway\]\
> AI \--\> DB\
> VERIFY \--\> TEST\[Isolated Test Containers\]\
> VERIFY \--\> DB\
> API \--\> DB

# 4. C4 -- Component

Komponenty wewnątrz backendu/orchestratora. Granice są logiczne i mogą
zostać później wydzielone do osobnych usług.

> flowchart TB\
> API\[FastAPI Routes\]\
> API \--\> PRJ\[Project & Application Service\]\
> API \--\> REP\[Repository Service\]\
> API \--\> ANA\[Analysis Service\]\
> API \--\> REV\[Review & Decision Service\]\
> ANA \--\> ORCH\[Migration Orchestrator\]\
> ORCH \--\> ARCH\[Architecture Discovery\]\
> ORCH \--\> FEAT\[Feature Discovery\]\
> ORCH \--\> MAP\[Semantic Mapping\]\
> ORCH \--\> GAP\[Gap Analysis\]\
> ORCH \--\> REC\[Recommendation Engine\]\
> ORCH \--\> VER\[Verification Engine\]\
> ARCH \--\> EVID\[Evidence Registry\]\
> FEAT \--\> EVID\
> MAP \--\> EVID\
> GAP \--\> EVID\
> REC \--\> EVID\
> VER \--\> EVID\
> EVID \--\> DB\[(PostgreSQL / pgvector)\]

# 5. ERD -- model danych

Poniższy model jest logicznym punktem startowym. W implementacji należy
dodać standardowe pola audytowe (created_at, updated_at, created_by),
soft-delete tam, gdzie jest wymagany, oraz indeksy pod najczęstsze
filtry.

> erDiagram\
> PROJECT \|\|\--o{ APPLICATION : contains\
> APPLICATION \|\|\--o{ REPOSITORY : has\
> REPOSITORY \|\|\--o{ REPOSITORY_SNAPSHOT : scanned_as\
> REPOSITORY_SNAPSHOT \|\|\--o{ SERVICE : discovers\
> APPLICATION \|\|\--o{ FEATURE : contains\
> FEATURE \|\|\--o{ EVIDENCE : supported_by\
> REPOSITORY_SNAPSHOT \|\|\--o{ EVIDENCE : captured_in\
> FEATURE \|\|\--o{ FEATURE_MAPPING : source_or_target\
> FEATURE_MAPPING \|\|\--o{ MAPPING_TARGET : decomposes_to\
> FEATURE_MAPPING \|\|\--o{ GAP : identifies\
> GAP \|\|\--o{ RECOMMENDATION : addressed_by\
> FEATURE \|\|\--o{ VERIFICATION_RUN : verified_by\
> ANALYSIS_RUN \|\|\--o{ AGENT_RUN : contains\
> PROJECT \|\|\--o{ ANALYSIS_RUN : runs\
> FEATURE_MAPPING \|\|\--o{ DECISION : reviewed_by\
> \
> PROJECT { uuid id PK string name }\
> APPLICATION { uuid id PK uuid project_id FK string role }\
> REPOSITORY { uuid id PK uuid application_id FK string provider_url }\
> REPOSITORY_SNAPSHOT { uuid id PK uuid repository_id FK string
> commit_sha }\
> SERVICE { uuid id PK uuid snapshot_id FK string name }\
> FEATURE { uuid id PK uuid application_id FK string name string status
> }\
> FEATURE_MAPPING { uuid id PK uuid source_feature_id FK string
> relation_type }\
> MAPPING_TARGET { uuid id PK uuid mapping_id FK uuid target_feature_id
> FK string coverage_dimension }\
> GAP { uuid id PK uuid mapping_id FK string category string severity }\
> RECOMMENDATION { uuid id PK uuid gap_id FK string title string
> priority }\
> EVIDENCE { uuid id PK uuid feature_id FK uuid snapshot_id FK string
> path string symbol }\
> VERIFICATION_RUN { uuid id PK uuid feature_id FK string result string
> commit_sha }\
> ANALYSIS_RUN { uuid id PK uuid project_id FK string status }\
> AGENT_RUN { uuid id PK uuid analysis_run_id FK string agent_name
> string model }\
> DECISION { uuid id PK uuid mapping_id FK string decision string
> reviewer }

## 5.1. Kluczowe encje i reguły

-   PROJECT: przestrzeń obejmująca porównywane aplikacje i konfigurację
    analizy.

-   APPLICATION: rola SOURCE (B) albo TARGET (A); w jednym projekcie
    mogą być kolejne aplikacje i wersje.

-   REPOSITORY / REPOSITORY_SNAPSHOT: repozytorium oraz niezmienny
    snapshot konkretnego commita.

-   FEATURE: funkcjonalność biznesowa odkryta w aplikacji; nie należy
    utożsamiać jej z klasą lub endpointem.

-   FEATURE_MAPPING: relacja między funkcjonalnością źródłową i
    docelową; relation_type: ONE_TO_ONE, ONE_TO_MANY, MANY_TO_ONE,
    MANY_TO_MANY, NO_EQUIVALENT.

-   MAPPING_TARGET: rozbicie pokrycia na wymiary: FUNCTIONAL, BACKEND,
    API, FRONTEND, DATA, INTEGRATION, SECURITY, CONFIGURATION, TESTING.

-   GAP: brak, rozbieżność lub ryzyko w konkretnym wymiarze; severity i
    status powinny być niezależne.

-   EVIDENCE: referencja do kodu, API, testu, schematu, dokumentacji lub
    wyniku uruchomienia.

-   DECISION: jawna decyzja człowieka, np. ACCEPT_MAPPING,
    REJECT_MAPPING, DIFFERENT_BY_DESIGN, NEEDS_REVIEW.

-   VERIFICATION_RUN: rezultat testów przypięty do commit SHA,
    środowiska, wersji testów i artefaktów.

## 5.2. Statusy migracji

  -----------------------------------------------------------------------
  Status                              Znaczenie
  ----------------------------------- -----------------------------------
  NOT_STARTED                         Nie rozpoczęto prac nad
                                      funkcjonalnością.

  IDENTIFIED                          Funkcjonalność została wykryta i
                                      opisana.

  PARTIALLY_MIGRATED                  Część zakresu istnieje w systemie
                                      docelowym.

  IMPLEMENTED                         Implementacja istnieje, ale nie ma
                                      wystarczających dowodów poprawnego
                                      działania.

  FUNCTIONALLY_VERIFIED               Pozytywna weryfikacja testami dla
                                      wskazanego snapshotu.

  DIFFERENT_BY_DESIGN                 Różnica jest świadoma i
                                      zaakceptowana.

  REQUIRES_REVIEW                     Brak pewności lub sprzeczne dowody;
                                      wymaga decyzji człowieka.
  -----------------------------------------------------------------------

# 6. Backlog API -- REST /api/v1

Konwencje: JSON, UUID, paginacja cursor lub page/limit, błędy w
jednolitym formacie, OpenAPI generowane z FastAPI. Długie zadania (scan,
analysis, verification) zwracają 202 Accepted i identyfikator job/run.

## P0 -- Foundation / Project

POST /projects -- utworzenie projektu; GET /projects -- lista; GET
/projects/{projectId} -- szczegóły; PATCH /projects/{projectId} --
aktualizacja metadanych.

## P0 -- Applications

POST /projects/{projectId}/applications -- dodanie aplikacji z rolą
SOURCE/TARGET; GET /projects/{projectId}/applications -- lista; GET
/applications/{applicationId} -- szczegóły.

## P0 -- Repositories

POST /applications/{applicationId}/repositories -- podpięcie
repozytorium; GET /applications/{applicationId}/repositories -- lista;
POST /repositories/{repositoryId}/scans -- uruchomienie skanowania; GET
/repositories/{repositoryId}/snapshots -- historia snapshotów.

## P0 -- Analysis

POST /projects/{projectId}/analyses -- start analizy z wybranymi
snapshotami; GET /analyses/{analysisId} -- status; GET
/analyses/{analysisId}/results -- podsumowanie i linki do wyników.

## P1 -- Features & Mapping

GET /applications/{applicationId}/features -- katalog funkcjonalności;
GET /features/{featureId} -- szczegóły i evidence; GET
/projects/{projectId}/mappings -- mapowania; GET /mappings/{mappingId}
-- szczegóły; POST /mappings/{mappingId}/review -- decyzja człowieka.

## P1 -- Gaps & Recommendations

GET /projects/{projectId}/gaps -- lista luk z filtrami; GET
/gaps/{gapId} -- szczegóły; GET /gaps/{gapId}/recommendations --
zalecane działania; PATCH /recommendations/{recommendationId} --
status/przypisanie/priorytet.

## P2 -- Verification

POST /features/{featureId}/verification-runs -- uruchomienie zestawu
testów; GET /verification-runs/{runId} -- wynik i artefakty; GET
/features/{featureId}/verification-runs -- historia.

## P2 -- Audit & Operations

GET /projects/{projectId}/decisions -- historia decyzji; GET
/analysis-runs/{runId}/agents -- ślad pracy agentów; POST
/repositories/{repositoryId}/webhooks -- konfiguracja webhooka (po MVP).

## 6.1. Minimalne kontrakty

> POST /api/v1/projects/{projectId}/analyses\
> {\
> \"source_application_id\": \"uuid-B\",\
> \"target_application_id\": \"uuid-A\",\
> \"analysis_scope\": \[\"BACKEND\", \"FRONTEND\", \"API\", \"DATA\",
> \"INTEGRATION\"\],\
> \"repository_snapshots\": {\
> \"source\": \[\"snapshot-uuid-B\"\],\
> \"target\": \[\"snapshot-uuid-A\"\]\
> }\
> }\
> Response: 202 Accepted\
> {\
> \"analysis_id\": \"uuid\",\
> \"status\": \"QUEUED\",\
> \"status_url\": \"/api/v1/analyses/{analysisId}\"\
> }\
> \
> POST /api/v1/mappings/{mappingId}/review\
> {\
> \"decision\": \"ACCEPT_MAPPING\",\
> \"comment\": \"Potwierdzone z właścicielem domeny\"\
> }

# 7. Niefunkcjonalne wymagania i bezpieczeństwo

-   Repozytoria analizowane w trybie read-only; tokeny Git przechowywane
    w secrets managerze i nigdy nie trafiają do promptów.

-   Kod i dokumentacja repozytorium są niezaufanym wejściem;
    zabezpieczenie przed prompt injection i redakcja sekretów.

-   Wykonywanie testów w izolowanych kontenerach z limitami CPU, RAM,
    czasu i sieci; bez poświadczeń produkcyjnych.

-   RBAC na poziomie projektu, audyt decyzji i zmian, szyfrowanie danych
    w spoczynku i transmisji.

-   Wszystkie wyniki AI walidowane schematami (np. Pydantic);
    niepoprawne odpowiedzi nie trafiają do modelu danych jako fakty.

-   Każda analiza musi być odtwarzalna z zapisanych commit SHA, wersji
    promptów, modelu i konfiguracji.

# 8. Kolejność realizacji

-   Sprint 1: projekty, aplikacje, repozytoria, snapshoty, podstawowy
    interfejs.

-   Sprint 2: skaner repozytoriów, wykrywanie języków, frameworków,
    mikroserwisów i API.

-   Sprint 3: odkrywanie funkcjonalności backend/frontend wraz z
    evidence.

-   Sprint 4: semantyczne mapowanie funkcjonalności i proces ręcznego
    review.

-   Sprint 5: gap analysis i rekomendacje z kryteriami akceptacji.

-   Sprint 6: dashboard, filtrowanie, drill-down do evidence i eksport.

-   Sprint 7: podstawowa weryfikacja API/contract oraz wybrane testy
    E2E.

-   Sprint 8: pilot na jednym ograniczonym obszarze domenowym, ocena
    jakości i kalibracja.

# 9. Pierwszy eksperyment -- zakres pilota

Hipoteza robocza: MIP potrafi w ograniczonym obszarze domenowym odkryć
istotne funkcjonalności aplikacji B i A, zaproponować wiarygodne
mapowania oraz wskazać luki z odnośnikami do dowodów. Eksperyment ma
sprawdzić jakość procesu, a nie potwierdzić gotowość całego produktu.

-   Wybierz jeden obszar biznesowy i zamroź snapshoty/commity A i B.

-   Przygotuj referencyjną listę funkcjonalności z udziałem eksperta
    domenowego.

-   Uruchom discovery i mapping, a następnie wykonaj niezależny przegląd
    wyników.

-   Zmierz pokrycie discovery, precyzję mapowań po review oraz odsetek
    ustaleń z evidence.

-   Zapisz fałszywe trafienia, pominięcia, niejednoznaczności i czas
    analizy; na tej podstawie zdecyduj o kolejnym eksperymencie.

Wartości docelowe do sprawdzenia w pilocie (nie gwarancje): ≥90%
pokrycia referencyjnej listy funkcjonalności w wybranym zakresie; ≥85%
precyzji mapowań po review; ≥90% ustaleń popartych evidence; zero
statusów FUNCTIONALLY_VERIFIED bez pozytywnego wyniku testów.
