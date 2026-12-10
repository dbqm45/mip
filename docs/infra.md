# Dostosowanie MIP do platformy EVNM (`circlek-global/evnm-infrastructure`)

Plan dostosowania aplikacji do wymagań repozytorium infrastruktury. Źródło: przegląd repozytorium `circlek-global/evnm-infrastructure` (płytki klon, tylko odczyt, bez uruchamiania czegokolwiek). Legenda jak w `todo.md`: `[x]` zrobione, `[ ]` do zrobienia. Rozmiar: **S** (do pół dnia), **M** (1–3 dni), **L** (powyżej 3 dni), orientacyjnie.

**Najważniejszy wniosek:** to repozytorium nie zawiera dziś niczego dla MIP. Opisuje platformę (AWS, ECS Fargate) i serwis wzorcowy `charger-infrastructure`. MIP ma być kolejnym serwisem na tej platformie, więc potrzebne są **dwie zmiany równolegle**: nowe pliki Terraform w `evnm-infrastructure` oraz zmiany w aplikacji. Zmiany w aplikacji (faza 1) można zacząć od razu, bez czekania na infrastrukturę.

## 1. Co narzuca platforma

| Obszar | Wymaganie (fakt z repozytorium) |
|---|---|
| Środowiska i konta | `test`, `qa`, `perf` w koncie `448049818452` (domena `evnm-test.alpaque.net`); `prod` w koncie `354918374277` (domena `evnm-prod.alpaque.net`). Region `eu-central-1`. |
| Uruchomienie | ECS Fargate, klaster `evnm-<env>`, jeden serwis na aplikację, `awsvpc`, prywatne podsieci, bez publicznego IP. Port kontenera **8080**. |
| Wzorzec serwisu | `charger-infrastructure`: `desired_count` 2 w prod (1 w test i perf), autoskalowanie 2–4 po CPU 75% i pamięci 90%, circuit breaker z automatycznym rollbackiem, `deployment_minimum_healthy_percent` 100 / maksimum 200, zaślepka `image = "dummy"` w definicji zadania. Terraform ignoruje `task_definition` i `desired_count`, więc **właściwą definicję zadania i obraz wdraża pipeline aplikacji**. |
| System plików | W definicji wzorcowej `readonlyRootFilesystem = true`. Zapis tylko do jawnie zamontowanych wolumenów. |
| Ruch | Prywatny ALB (`internal = true`), TLS 1.3/1.2, nagłówki niepoprawne odrzucane, wildcard ACM `*.evnm-<env>.alpaque.net` już istnieje. Serwis dostaje regułę nasłuchu po nagłówku `Host` i rekord Route53 A/AAAA `<serwis>-<env>-private`. Health check: ścieżka, port 8080, interwał 15 s, oczekiwany kod 200–399. Nazwa grupy docelowej ma **maksymalnie 32 znaki**. |
| Baza danych | Jedna wspólna instancja RDS **PostgreSQL 18.3** na środowisko (`db.m8g.large`, w prod `xlarge` i multi-AZ), szyfrowana kluczem KMS, backupy 7 dni (prod 30), AWS Backup z kopią do osobnego konta. Każdy serwis dostaje **własną bazę i własną rolę** przez osobny Terraform `databases-alpaque-<env>` (`service_databases`: `name`, `role_name`, `schemas`, `extensions`). Dostęp do RDS tylko z grup bezpieczeństwa serwisów (osobna reguła na serwis). |
| Dane dostępowe do bazy | Terraform zapisuje w SSM `/evnm/<env>/<serwis>/DB_URL` (format **`host:port/nazwa_bazy`**, bez schematu i bez danych logowania), `DB_USERNAME`, `DB_PASSWORD` (SecureString) oraz kopie w Vault. |
| Sekrety | Źródłem jest **Vault** (`kv/evnm/private/<env>/<serwis>/NAZWA`). Terraform kopiuje je do SSM `/evnm/<env>/<serwis>/NAZWA` (SecureString, klucz KMS projektu). Rola wykonawcza zadania czyta `ssm:*` pod `/evnm/<env>/*` i Secrets Manager pod `evnm/<env>/*`. |
| IAM | Dwie role na serwis (wykonawcza i zadania) z **permissions boundary** `evnm-<env>-permissions-boundary`. Nazwy zasobów `evnm-<env>-<serwis>-…`. Tagi `Project`, `Environment`, `ProjectRepository`, `Maintainer`. |
| Rejestr obrazów | ECR `evnm-<env>-<serwis>`, skan przy wypychaniu, zostaje 45 ostatnich obrazów. Obrazy buduje współdzielony workflow `arp-global-workflow-build-docker-ecr@v5` (przykład: obraz Fluent Bit). |
| Logi | Grupa CloudWatch `evnm-<env>-<serwis>`, retencja 7 dni. Fluent Bit (obraz `evnm-<env>-fluent-bit`) **parsuje JSON z pola `log`** (czas w polu `time` w formacie `%Y-%m-%dT%H:%M:%S %z`), scala wiadomości dzielone na części i dodaje pola `project=evnm` oraz `stage=<env>`. Dalej Logstash przenosi logi do OpenSearch na kontach „watch”. |
| Metryki | Moduł OTel Collector (`arp-global-tfmodule-otel-collector`) zbiera metryki Prometheus z serwisów wskazanych w `service_discovery` (`name_pattern`, `metrics_path`, `metrics_ports`) i wysyła je do Prometheus w koncie „watch”. Wzorzec: `/actuator/prometheus` na 8080. |
| Zmiany w infrastrukturze | Pull request z wpisem Jira `ARP-XXXX`, recenzja przez `@circlek-global/evnm-infrastructure-admins` i `global-infrastructure-admins`, lista kontrolna: plan Terraform przejrzany, numery kont sprawdzone, nazwy zgodne z konwencją (Confluence ARP), dokumentacja. Plan uruchamia się na PR, **scalenie do `main` uruchamia apply** (z bramką środowiska GitHub `<env>-apply`). Checkov i tflint: wyjątki wymagają komentarza z uzasadnieniem. |
| Sieć z zewnątrz | ALB jest wewnętrzny. Do bazy mają dostęp VPN (Forticlient) i runnery GitHub. **Z internetu nic nie wchodzi.** |

## 2. Stan aplikacji a wymagania

| # | Wymaganie platformy | Stan aplikacji | Luka | Rozmiar |
|---|---|---|---|---|
| 1 | Baza: PostgreSQL 18, dane z SSM w formacie `host:port/db` + osobno użytkownik i hasło | Obsługuje Postgresa (`psycopg`), ale czyta tylko jeden `MIP_DATABASE_URL` z pełnym adresem. Docker Compose i testy: Postgres 16 (obraz `pgvector`, którego kod nie używa) i SQLite. **CI uruchamia tylko SQLite.** | Złożenie adresu z trzech parametrów (z kodowaniem hasła i `sslmode`), CI na Postgresie 18, sprawdzenie zgodności typów. | M |
| 2 | Schemat bazy tworzy aplikacja jako właściciel bazy | `create_all` plus „minimalna migracja” `_add_missing_columns` przy starcie, bez blokady. Dwa zadania ECS startujące naraz (wdrożenie) mogą się ścigać o `CREATE TABLE`. Kod sam zaznacza, że to tymczasowe („use Alembic”). | Migracje (Alembic), blokada przy starcie, brak DDL poza migracjami. | M |
| 3 | Jeden kontener na porcie 8080 za ALB | Dwa obrazy: backend na **8000**, nginx na 8080 z `proxy_pass http://backend:8000` (nazwa z Docker Compose). W ECS (`awsvpc`) kontenery zadania nie mają takich nazw. | Jeden obraz serwujący API i interfejs na 8080 albo dwa kontenery w jednym zadaniu z konfigurowalnym adresem. | M |
| 4 | System plików tylko do odczytu | Zapisuje klony repozytoriów w `MIP_WORKDIR` (`/data/work`), a git i Python potrzebują zapisywalnego `HOME`/`/tmp`. Compose już montuje `tmpfs` dla `/data`. | Wolumeny tymczasowe w definicji zadania, `HOME=/tmp`, brak zapisu bajtkodu, test uruchomienia z `--read-only`. | S |
| 5 | Logi JSON z polem `time` w ustalonym formacie | `logging.basicConfig` w zwykłym tekście. Dla Fluent Bit to nie-JSON, więc pola nie zostaną rozpoznane. | Formatter JSON, ten sam format czasu, pola kontekstu, zakaz logowania sekretów i fragmentów kodu. | S |
| 6 | Metryki Prometheus | Brak endpointu `/metrics`. | Metryki HTTP, zadań, LLM (wywołania, tokeny, koszt) i bazy. | M |
| 7 | Health check ALB (200–399, 15 s) | `GET /health` zwraca stałe `{"status":"ok", …}`. | Wystarczy do ALB. Dodać osobny test gotowości z bazą tylko do diagnostyki (nie jako health check ALB, żeby awaria bazy nie powodowała wymiany wszystkich zadań). | S |
| 8 | Tożsamość użytkownika | `current_user` bierze nazwę z nagłówka `X-User` (kod mówi: „MVP identity … to be replaced by SSO/OIDC”). Każdy może się podpisać cudzym nazwiskiem, a decyzje zapisują recenzenta z tego nagłówka. | Logowanie SSO (Okta jest w platformie) i role, zanim decyzje będą traktowane jako ślad audytowy. | L |
| 9 | Wiele zadań ECS, wdrożenia rolling, skalowanie | Zadania w tle działają w puli wątków w procesie API (`jobs.py`, 2 wątki). **Nie ma odzyskiwania po przerwaniu:** analiza ze statusem `RUNNING` po zatrzymaniu zadania zostaje taka na zawsze, a `POST /projects/{id}/analyses` odmawia startu kolejnej (409 „analysis in progress”). W ECS zadania są zatrzymywane przy każdym wdrożeniu i skalowaniu. | Odzyskiwanie osieroconych analiz, łagodne zatrzymanie po SIGTERM, ustalenie liczby replik. | M |
| 10 | Dostęp do prywatnych repozytoriów w kontenerze | Klon zdalny używa tego, co ma system hosta (np. Git Credential Manager). W kontenerze nie ma żadnego. Dane logowania w adresie są zabronione. | Token tylko do odczytu z SSM wstrzykiwany do `git` bez zapisu w adresie, w logach i w konfiguracji klonu. Lista dozwolonych hostów i organizacji. | M |
| 11 | Środowiska współdzielone | `POST /demo` i `MIP_SEED_DEMO` ładują próbkę z obrazu; repozytorium można podać jako **lokalną ścieżkę** (odczyt dysku kontenera); `MIP_ALLOW_LOCAL_VERIFICATION` pozwala uruchamiać w kontenerze polecenia podane w żądaniu. | W AWS wyłączyć demo, lokalne ścieżki i uruchamianie testów z poziomu aplikacji. | S |
| 12 | Dostawca AI | Tylko bezpośrednie API Anthropic (`ANTHROPIC_API_KEY`). Zadanie #30 w `todo/.scratch` czeka na zatwierdzenie dostawcy. | Decyzja o dostawcy (API czy Amazon Bedrock) i o źródle klucza. | S–M |
| 13 | Webhook GitHub | Endpoint `/api/v1/webhooks/github` wymaga, żeby GitHub dotarł do aplikacji. **ALB jest wewnętrzny**, więc GitHub nie dotrze. | Decyzja: bez webhooka (ręczne „Rescan” lub okresowe sprawdzanie) albo dedykowana, ograniczona ścieżka publiczna. | decyzja |
| 14 | CORS, adresy | `MIP_CORS_ORIGINS` domyślnie `localhost:5173`. | Przy jednym obrazie same-origin, bez CORS. Inaczej adres z domeny środowiska. | S |
| 15 | Skan obrazu w ECR, nieuprzywilejowany użytkownik | Backend działa jako użytkownik `mip`, nginx jako nieuprzywilejowany. Baza `python:3.12-slim-bookworm`. | Przypiąć wersje bazowe, sprawdzić wyniki skanu. | S |

## 3. Decyzje przed rozpoczęciem (blokery)

- [x] **D1. Tożsamość (wiersz 8).** Rekomendacja: OIDC z Okta, tożsamość z tokenu zamiast nagłówka, prosta mapa grup na role (`reviewer`, `domain expert`, `admin`). Wejście przez ALB (`authenticate-oidc` w regule nasłuchu) albo w samej aplikacji. Do ustalenia z zespołem platformy, bo jedyne dane Okta w platformie (`/evnm/<env>/OKTA_CLIENT_ID`, `OKTA_PRIVATE_KEY`) pochodzą z sekretu serwisu `charger-infrastructure`, więc MIP potrzebuje własnej aplikacji Okta. Do czasu wdrożenia SSO: dostęp tylko przez VPN i **nie** traktować nazwy recenzenta jako dowodu. **Wybrane i zrobione (1.11): logowanie przez ALB.**
- [x] **D2. Topologia kontenerów (wiersz 3).** Rekomendacja: **jeden obraz** (API serwuje zbudowany interfejs, SPA z fallbackiem), jeden kontener na 8080 plus sidecar logów. Mniej elementów, zgodne ze wzorcem ECS (jeden `container_name` za ALB), metryki na tym samym porcie. Alternatywa: dwa kontenery w zadaniu, nginx na 8080 i API na `127.0.0.1:8000`. **Wybrane i zrobione (1.4).**
- [ ] **D3. Liczba replik (wiersz 9).** Rekomendacja na pilotaż: **1 zadanie, bez autoskalowania**. Zadania w tle są w procesie, a „jedna analiza na projekt” egzekwuje aplikacja zapytaniem do bazy (nie ograniczenie w bazie), więc przy dwóch zadaniach da się to teoretycznie ominąć. Przy rolling deploy i tak przez chwilę działają dwa zadania, więc odzyskiwanie osieroconych analiz (faza 1) jest potrzebne niezależnie.
- [ ] **D4. Webhook (wiersz 13).** Rekomendacja: nie wystawiać aplikacji publicznie. Na pilotaż zostaje ręczny „Rescan and analyse”. Okresowe sprawdzanie zmian (`git ls-remote`) to osobna, mała funkcja, gdy okaże się potrzebna.
- [ ] **D5. Dostawca AI (wiersz 12).** Ustalenia (Confluence „How-to Connect to Claude apps gateway”): firma ma bramkę Claude dla **ludzi** (Claude Code, Claude Desktop; logowanie Okta, poświadczenie dostawcy trzyma bramka, polityka wg grupy Okta, dostęp tylko z VPN lub biura, pełne prompty są logowane). Brak opisu dostępu dla **aplikacji** (konto usługi, token bez logowania, ścieżka z AWS). Nowe ustalenie (od osoby z zespołu AI Center of Enablement): zatwierdzono wyłącznie PoC dla ścieżki programista → Claude Code → Claude API Gateway → AWS Bedrock → modele Claude. Każdy przypadek użycia AI trzeba zgłosić formularzem „AI Project Intake”, a zgoda na narzędzie w jednym przypadku nie obejmuje innych. Claude Apps Gateway służy do uwierzytelniania użytkowników; Enterprise Architecture buduje platformę dla agentów AI, która ma spełnić wymagania bezpieczeństwa. W GitHubie jest dostępny Copilot z modelami Anthropic. Wniosek: MIP (aplikacja wołająca model) **nie jest objęty** obecną zgodą, więc najpierw „AI Project Intake”, dopiero potem pytania techniczne do właściciela AIGW (gotowy tekst: `docs/ai-gateway-request.md`). Rekomendacja: pilotaż w trybie `heuristic`. Aplikacja jest gotowa na bramkę: `ANTHROPIC_BASE_URL` + `ANTHROPIC_AUTH_TOKEN` i `MIP_LLM_FALLBACK=false` (bez bety, której bramka lub Bedrock może nie znać). Wymaga pisemnej zgody na wysyłanie kodu (#30). Jeśli Bedrock: rola IAM zadania zamiast klucza, a w aplikacji drugi dostawca obok `anthropic` (SDK ma klienta Bedrock). Jeśli API Anthropic: klucz w Vault/SSM i ruch wychodzący do internetu z prywatnych podsieci (do potwierdzenia, że jest).
- [ ] **D6. Zakres środowisk.** Czy MIP ma być w `test`, `qa`, `perf`, `prod`, czy na start tylko `test` i `prod`? Każde środowisko to osobny zestaw plików Terraform w `evnm-infrastructure`.
- [ ] **D7. Nazwa serwisu.** Rekomendacja: `migration-intelligence` w nazwach ECS, ECR, IAM, SSM i bazie (`migration_intelligence`). **Grupa docelowa musi mieć ≤32 znaki**, więc potrzebny krótszy skrót w jej nazwie (np. `evnm-prod-mig-intel-alb-priv`). Zweryfikować z konwencją nazw w Confluence ARP (nie miałem do niej dostępu).

## 4. Plan

### Faza 0: uzgodnienia (równolegle z fazą 1)

- [ ] Wpis Jira `ARP-XXXX` dla zmian w `evnm-infrastructure`.
- [ ] Rozstrzygnąć D1–D7 z zespołem platformy.
- [ ] Zapytać zespół platformy o brakujące informacje (sekcja 6).
- [ ] Zgłosić potrzebę roli GitHub OIDC dla repozytorium aplikacji (w platformie: „must be defined in arp-github script”) i środowisk GitHub `<env>-build`.

### Faza 1: zmiany w aplikacji (bez infrastruktury, można zacząć teraz)

Kolejność: 1.1 i 1.2 najpierw, bo odblokowują pozostałe testy na Postgresie.

- [x] **1.1 Adres bazy z parametrów platformy (M).** Gdy brak `MIP_DATABASE_URL`, złożyć `postgresql+psycopg://<DB_USERNAME>:<DB_PASSWORD z kodowaniem>@<host:port>/<baza>?sslmode=require` z `DB_URL`, `DB_USERNAME`, `DB_PASSWORD`. Testy jednostkowe: znaki specjalne w haśle, brak parametrów, SQLite bez zmian.
- [x] **1.2 CI na PostgreSQL 18 (M).** Drugi przebieg `pytest` na kontenerze `postgres:18` (usługa w workflow). Poprawić ewentualne różnice względem SQLite (sortowanie, wielkość liter, typy JSON, logika `ILIKE`). Docker Compose przestawić z `pgvector:pg16` na zwykły `postgres:18` (kod nie używa pgvector, więc rozszerzenia `extensions = []`).
- [x] **1.3 Migracje (M).** Zrobione: Alembic, punkt wyjścia `0001` (21 tabel, wygenerowany z modeli, bez niczego specyficznego dla SQLite). Aplikacja przy starcie migruje bazę (`MIP_MIGRATE_ON_START`, domyślnie włączone): pusta baza dostaje wszystkie migracje, a **baza sprzed migracji** (także bardzo stara, z kilkoma tabelami) jest uzupełniana jak dotąd i przyjmowana jako `0001` bez utraty danych (sprawdzone na kopii bazy demo). Na PostgreSQL cały krok idzie pod `pg_advisory_xact_lock`, więc równo startujące zadania ECS migrują po kolei (test: 6 równoległych startów na prawdziwym Postgresie). Z `MIP_MIGRATE_ON_START=false` aplikacja tylko sprawdza, że baza ma najnowszy schemat, i odmawia startu, jeśli nie ma. `python -m mip.migrate [upgrade|current|check|new "opis"]`. Test pilnuje, żeby migracje prowadziły dokładnie do schematu modeli (na SQLite i w CI na PostgreSQL 18), więc zmiana modelu bez migracji wywala CI. Zasada: migracje wstecznie zgodne, bo rollback ECS cofa obraz, nie bazę. Opis w `docs/database-migrations.md`.
- [x] **1.4 Jeden obraz na 8080 (M, wg D2).** Zrobione: wieloetapowy `backend/Dockerfile` (budowa interfejsu w obrazie `node`, wynik trafia do `/app/static`), a API samo serwuje interfejs (`MIP_STATIC_DIR`, moduł `frontend.py`): pliki z hashem w nazwie z cache na rok, `index.html` bez cache z nagłówkami `X-Frame-Options: DENY` i `nosniff`, strony aplikacji dostają `index.html`, a nieistniejący adres `/api/...` to 404 w formacie błędów API. Ochrona przed wyjściem poza katalog (4 warianty ataku w testach, sprawdzone mutacją). Port **8080**, health check `/health`. Nginx i `frontend/Dockerfile` usunięte; Compose ma jeden serwis `mip` (`http://localhost:8080`). Dodany `.dockerignore` (lokalne bazy, `.venv`, `node_modules` nie trafiają do obrazu). Uwaga: `index.html` ładuje czcionkę Figtree z Google Fonts, więc przeglądarka użytkownika łączy się z zewnętrznym serwisem; w sieci firmowej może to być zablokowane (do rozważenia: czcionka we własnym zakresie).
- [x] **1.5 System plików tylko do odczytu (S).** Zrobione: `HOME=/tmp` i `PYTHONDONTWRITEBYTECODE=1` w obrazie, zapis tylko do `/tmp` i `/data`. Sprawdza to zadanie CI `Image (build and run read-only)`: buduje obraz i uruchamia go jak platforma (`--read-only`, `tmpfs` dla `/tmp` i `/data`, `--cap-drop ALL`, `no-new-privileges`), po czym przechodzi **pełne demo** (klony, skan, analiza, testy) oraz sprawdza interfejs, API, nagłówki, metryki na osobnym porcie i że każda linia logu to JSON bez błędów. Pierwsze uruchomienie wykryło dwa błędy, już naprawione: brak odpowiedzi na `HEAD` (405) i ostrzeżenie z tracebackiem przy imporcie metryk, zapisywane zwykłym tekstem przed ustawieniem logowania.
- [x] **1.6 Logi JSON (S).** Formatter JSON: `time` w formacie `%Y-%m-%dT%H:%M:%S %z`, `level`, `logger`, `message`, `request_id`, `user`, `project_id`, `analysis_id`. Dotyczy też logów dostępu uvicorn. Test, że sekret ani fragment kodu nie trafia do logu (`redact` już istnieje w skanerze). Wyjątki w jednym rekordzie (pole `exception`), bo Fluent Bit scala tylko wiadomości dzielone na części.
- [x] **1.7 Metryki (M).** Zrobione: `prometheus-client`, serwer metryk na **osobnym porcie** `MIP_METRICS_PORT` (0 = wyłączony; obraz ustawia `9090`), którego nie ma za ALB, więc użytkownicy go nie widzą (API odpowiada 404 na `/metrics`). Metryki: `mip_http_requests_total` i `mip_http_request_duration_seconds` (etykieta trasy to **szablon** `/api/v1/projects/{project_id}`, nigdy ścieżka, więc zbiór wartości jest ograniczony), `mip_jobs_finished_total{kind,outcome}` i `mip_job_duration_seconds` (analiza, skan, weryfikacja, także przerwane), `mip_jobs_active{kind,state}` (z bazy w chwili odczytu, więc taka sama dla każdego serwera), `mip_llm_calls_total`, `mip_llm_failures_total`, `mip_llm_tokens_total{kind}`, `mip_llm_cost_usd_total` i `mip_llm_cost_incomplete_total` (z podsumowania analizy, bez drugiego rachunku), `mip_build_info{version}` (`--build-arg MIP_VERSION`) oraz standardowe metryki procesu. Do zrobienia w `evnm-infrastructure` (faza 2): reguła SG wpuszczająca kolektor OTel na port 9090 i wpis w `service_discovery` z `metrics_path = "/metrics"`, `metrics_ports = [9090]`.
- [x] **1.8 Odzyskiwanie po przerwaniu (M, wg D3).** Zrobione: każde zadanie (analiza, skan, weryfikacja) zapisuje właściciela (proces) i znacznik życia (`owner`, `heartbeat_at`), który wątek tętna odświeża co 30 s (`MIP_HEARTBEAT_S`). Zadanie bez tętna od 90 s (`MIP_STALE_AFTER_S`) i z innym właścicielem jest oznaczane jako przerwane (`FAILED`, a weryfikacja `ERROR`, z powodem i z przerwanym etapem), przez każdy serwer i przed każdym „już trwa” (start analizy, ponowne uruchomienie, skan, odświeżenie po pushu). Zatrzymanie serwera oznacza jego zadania od razu, a zadanie, które czekało i zostało oznaczone, już się nie uruchomi. Zostaje do ustalenia z platformą: `stopTimeout` zadania ECS (domyślnie 30 s) i czy dawać aktualnej analizie czas na dokończenie.
- [x] **1.9 Dostęp git w kontenerze (M).** Zrobione: `MIP_GIT_TOKEN` (token tylko do odczytu, np. z SSM) jest przekazywany do `git` jako nagłówek `Authorization` przez zmienne środowiskowe (`GIT_CONFIG_*`), **tylko dla** `MIP_GIT_TOKEN_HOST` (domyślnie `github.com`): nie trafia do adresu, do argumentów polecenia (widocznych dla innych procesów), do `.git/config` klonu, do komunikatów błędów ani do `repr` ustawień. `MIP_ALLOWED_REPO_HOSTS` (np. `github.com/circlek-global`, po przecinku; puste = dowolne) ogranicza repozytoria przy rejestracji (422) i przy klonowaniu, także tych zarejestrowanych wcześniej. Do ustalenia: jaki to token (GitHub App z uprawnieniem tylko do odczytu zawartości jest lepszy od tokenu osobistego, bo wygasa i ma ograniczony zakres) i kto go odnawia.
- [x] **1.10 Wyłączniki funkcji dla AWS (S).** Ustawienia `MIP_ENABLE_DEMO` (endpoint `/demo` i seed) i `MIP_ALLOW_LOCAL_PATHS` (repozytoria jako ścieżki lokalne) są domyślnie włączone, żeby nie zmieniać pracy lokalnej, a **obraz je wyłącza** (`false`); `docker-compose.yml` włącza je z powrotem. `MIP_ALLOW_LOCAL_VERIFICATION=false` jest domyślnie. Frontend chowa przyciski demo, gdy serwer je wyłączył.
- [x] **1.11 Tożsamość (L, wg D1).** Zrobione (wariant „logowanie przez ALB”): `MIP_AUTH_MODE=alb-oidc`. ALB loguje przez Okta (`authenticate-oidc`) i przekazuje podpisany ES256 token w `x-amzn-oidc-data`; aplikacja go **weryfikuje** (algorytm, podpis kluczem ALB pobranym po `kid` z walidacją identyfikatora, ważność, `signer` = `MIP_AUTH_ALB_ARN`, wystawca) i tylko jemu wierzy. Na każdym adresie API wymagany jest token (poza webhookiem GitHub, który ma własny podpis, oraz `/health`). Nazwa na decyzji to e-mail z tokenu; nagłówek `X-User` i `reviewer` z treści żądania są ignorowane (dwa endpointy takie pole przyjmowały). Brak `MIP_AUTH_ALB_ARN` zatrzymuje start. `GET /api/v1/me`, a interfejs pokazuje zalogowanego (bez pola do wpisania nazwiska). Grupy z tokenu są mapowane na role (`MIP_AUTH_ROLES`) i raportowane. **Nie zrobione:** egzekwowanie ról (decyzja, kto co może, jest do podjęcia z domain expertem: np. że wymaganie, odstępstwo i wycofanie zatwierdza tylko `domain_expert`) (kto wykonał zmiany, które nie zapisują nazwiska w bazie, jest teraz w logu: patrz niżej).
  - Zrobione: log audytowy `mip.audit`, jedna linia na każde żądanie POST/PUT/PATCH/DELETE do API (poza webhookiem): `user`, `method`, `route` (szablon adresu), `status`, `signed_in`. Bez logowania przez ALB nazwa to tylko deklaracja z `X-User` (`signed_in=false`). Od migracji `0002` ta sama informacja jest zapisywana w bazie (`audit_event`) i widoczna na ekranie „Activity”.
- [ ] **1.12 Dostawca AI (S–M, wg D5).** Zrobione po stronie aplikacji: wyłącznik bety `MIP_LLM_FALLBACK`, adres i token z `ANTHROPIC_BASE_URL` / `ANTHROPIC_AUTH_TOKEN`. Czeka na odpowiedź właściciela AIGW. Klucz z `ANTHROPIC_API_KEY` lub rola IAM; limity kosztu na uruchomienie i miesięczne (#13 z `todo.md` sekcja 2, „Bezpieczeństwo AI”).
- [x] **1.13 Dokumentacja (S).** Zrobione: `docs/deployment.md` (po angielsku, dla osoby, która pisze definicję zadania i Terraform): kontener i jego porty, wolumeny i system plików tylko do odczytu, wszystkie zmienne środowiskowe z podziałem na bazę, ustawienia z obrazu i te do decyzji per środowisko (które są sekretem i skąd w SSM), czego aplikacja potrzebuje od platformy, zadania i odzyskiwanie, pola logu, metryki z propozycją alertów oraz lista tego, czego aplikacja jeszcze nie robi (logowanie, czcionka z Google Fonts, brak webhooka, skan obrazu). Rozmiar zadania (1 vCPU, 2 GB) jest punktem wyjścia, nie pomiarem.

### Faza 2: zmiany w `evnm-infrastructure` (osobne PR-y, najpierw `test`)

Dla każdego środowiska (`infra-alpaque-<env>` i `databases-alpaque-<env>`), wzorując się na plikach `service-charger-infrastructure-*.tf`:

- [ ] **2.1 Baza (`databases-alpaque-<env>/tfvars/<env>/variables.tfvars`).** Wpis `service_databases["migration-intelligence"] = { name = "migration_intelligence", role_name = "migration_intelligence", schemas = ["public"], extensions = [] }`. Terraform sam utworzy bazę, rolę, hasło i parametry SSM `DB_URL`, `DB_USERNAME`, `DB_PASSWORD` (także w Vault). **Należy zastosować to przed serwisem.**
- [ ] **2.2 Sekrety w Vault (ręcznie, osoba z dostępem).** `kv/evnm/private/<env>/migration-intelligence/…`: `GIT_TOKEN`, klucz dostawcy AI (jeśli nie Bedrock), dane aplikacji Okta (D1). **Muszą istnieć przed apply**, bo `data "vault_kv_secret_v2"` zawiedzie przy brakującym sekrecie.
- [ ] **2.3 Pliki serwisu** `service-migration-intelligence-{ecr,ecs,iam,route53,ssm}.tf`:
  - ECR z lifecycle 45 obrazów i skanem przy wypychaniu;
  - SG serwisu: wejście 8080 z SG ALB, wejście na port metryk z SG kolektora OTel;
  - serwis ECS z zaślepką zadania, `desired_count = 1` (D3), circuit breaker, `health_check_grace_period_seconds` 300, **CPU/pamięć większe niż wzorzec** (256/512 nie wystarczy dla skanera i analizy; start od 1024/2048), `ephemeral_storage` powyżej 20 GiB, jeśli klony są duże;
  - wolumeny tymczasowe dla `/tmp` i `/data` (przy `readonlyRootFilesystem`);
  - grupa docelowa z health checkiem `/health` (port 8080) i **krótką nazwą ≤32 znaki**;
  - reguła nasłuchu po `Host` i rekordy Route53 `migration-intelligence-<env>-private`;
  - grupa logów `evnm-<env>-migration-intelligence`, retencja 7 dni;
  - IAM: rola wykonawcza (logi, SSM pod `/evnm/<env>/*`, KMS, ECR) i rola zadania (minimum; tylko Bedrock, jeśli D5), obie z permissions boundary;
  - parametry SSM kopiowane z Vault (`SecureString`, klucz KMS projektu), ustawienia nie-tajne jako `String`.
- [ ] **2.4 Reguła RDS.** W `rds.tf` dodać `aws_vpc_security_group_ingress_rule` z SG serwisu na port 5432 (wzór: `rds_sg_ecs_ingress_charger_infrastructure`).
- [ ] **2.5 Metryki.** W `service-otel-collector.tf` dopisać obiekt do `service_discovery` (`name_pattern` = nazwa serwisu ECS, `metrics_path`, `metrics_ports`).
- [ ] **2.6 Logowanie.** Potwierdzić, jak serwis dołącza Fluent Bit (sidecar FireLens z obrazem `evnm-<env>-fluent-bit`) i odtworzyć to w definicji zadania (patrz faza 3).
- [ ] **2.7a Logowanie (nowe).** W `evnm-infrastructure`: aplikacja Okta dla MIP (klient, grupa `MIP Experts`, scope `groups`), akcja `authenticate-oidc` w regule nasłuchu serwisu przed `forward` (health check grupy docelowej zostaje bez logowania), sekret klienta Okta w Vault i SSM, oraz w zadaniu `MIP_AUTH_MODE=alb-oidc`, `MIP_AUTH_ALB_ARN` (ARN `evnm-<env>-private`), `MIP_AUTH_ISSUER` i `MIP_AUTH_ROLES`.
- [ ] **2.7 Proces.** PR z Jira, plan Terraform dołączony do recenzji, sprawdzenie numerów kont (test/qa/perf: `448049818452`, prod: `354918374277`), nazwy zgodne z konwencją, wyjątki Checkov z uzasadnieniem. Merge do `main` = apply, więc kolejność: `test` → sprawdzenie → `qa`/`perf` (jeśli D6) → `prod`.

### Faza 3: pipeline aplikacji

- [ ] **3.1 Budowanie i wypychanie obrazu** (szkic: `.github/workflows/build-image-test.yml`, tylko ręczny start, wzór `docker-fluent-bit-test.yml` z `evnm-infrastructure`; wymaga repozytorium ECR (2.3), roli budującej w `arp-github` i środowiska `test-build`, a wejścia współdzielonego workflow, w tym obraz budowany z korzenia repozytorium z Dockerfile w `backend/`, trzeba sprawdzić pierwszym uruchomieniem) przez `arp-global-workflow-build-docker-ecr@v5` (jak obraz Fluent Bit w `evnm-infrastructure`): `ECR_REPOSITORY` = `evnm-<env>-migration-intelligence`, tagi: data + identyfikator uruchomienia oraz `latest`. Wyzwalacz: tag wydania z istniejącego procesu (Conventional Commits, `release.yml`).
- [ ] **3.2 Wdrożenie.** Nowa rewizja definicji zadania (obraz, `secrets` z SSM po ARN, zmienne `MIP_*`, log driver/FireLens, wolumeny, `readonlyRootFilesystem`, `stopTimeout`) i aktualizacja serwisu ECS. Którego współdzielonego workflow używa platforma do tego kroku, trzeba ustalić (sekcja 6).
- [ ] **3.3 Środowiska GitHub** `<env>-build`, `<env>-deploy` z zatwierdzeniem dla `prod`.
- [ ] **3.4 CI aplikacji.** Zrobione: przebieg na Postgresie 18 (1.2) oraz budowa obrazu z uruchomieniem `--read-only` i próbą `/health` (1.5). Skan obrazu (Trivy w jobie `image`, HIGH i CRITICAL z dostępną poprawką, wyjątki w `.trivyignore` z uzasadnieniem) dodany; nie był uruchomiony lokalnie (brak Dockera), więc pierwszy przebieg CI to jego test.
- [ ] **3.5 Migracje bazy** w pipeline. Aplikacja umie oba tryby (patrz 1.3). Rekomendacja na pilotaż: migracje przy starcie pod blokadą (domyślnie), bo działają przy jednym i przy kilku zadaniach i przy rolling deploy; osobne jednorazowe zadanie ECS (`python -m mip.migrate`, potem `MIP_MIGRATE_ON_START=false`) ma sens, gdy migracje staną się długie albo gdy rola bazy aplikacji nie ma mieć praw do zmiany schematu. Rola serwisu w platformie jest właścicielem bazy, więc DDL jej wolno.

### Faza 4: wdrożenie

- [ ] **4.1 `test`.** Wdrożyć obraz, sprawdzić: `/health` przez adres wewnętrzny (VPN), logi w OpenSearch (pola `project`, `stage`, JSON rozpoznany), metryki w Prometheus, uprawnienia roli bazy (tworzenie tabel przy migracji), restart zadania w trakcie analizy (1.8).
- [ ] **4.2 Test funkcjonalny na prawdziwych repozytoriach** `circlek-global` w trybie `heuristic`: dodanie repozytoriów przez ekran aplikacji, analiza, widok porównawczy, decyzje, eksport. Dopiero potem AI (D5).
- [ ] **4.3 `qa`/`perf`** (wg D6) i **`prod`** po akceptacji, z `desired_count` zgodnym z D3.

### Faza 5: eksploatacja

- [ ] Alerty: zadania ECS, 5xx na ALB, błędy analiz, koszt AI (80% limitu), pełne dyski tymczasowe. Platforma ma kanał SNS do Slacka na konto „watch”.
- [ ] Kopia zapasowa: baza jest we wspólnej instancji RDS objętej planem AWS Backup (tag `rds-backup = enabled`), więc osobna kopia nie jest potrzebna. Sprawdzić procedurę przywracania **jednej** bazy serwisu.
- [ ] Runbook: przerwana analiza, rotacja tokenu git i klucza AI, rollback obrazu.
- [ ] Zamknąć zadanie #29 „Deploy to the shared team machine” (zastępuje je ECS) i powiązać #30 z D5.

## 5. Ryzyka

| Ryzyko | Skutek | Zapobieganie |
|---|---|---|
| Osierocone analizy po wdrożeniu lub skalowaniu | Projekt zablokowany (409), brak wyniku | Faza 1.8 przed pierwszym wdrożeniem. |
| Brak SSO (D1) | Decyzje i akceptacje przypisane do dowolnego nazwiska | Nie używać jako śladu audytowego, dopóki nie ma 1.11. |
| Klony większe niż dysk tymczasowy (domyślnie 20 GiB) i mała pamięć (256/512) | Awaria analizy | Rozmiar zadania z 2.3, limit rozmiaru repozytorium. |
| Brak ruchu wychodzącego z podsieci prywatnych do GitHuba lub API AI | Analiza nie pobiera kodu, AI się nie łączy | Sprawdzić zanim zacznie się faza 4 (sekcja 6). |
| Różnice SQLite i Postgres 18 | Błędy dopiero w AWS | 1.2 przed wszystkim innym. |
| Wspólna instancja RDS | Obciążenie MIP wpływa na inne serwisy | Limity połączeń (pula), indeksy, monitoring po stronie platformy. |
| Dane z kodu klienta w bazie i w logach | Wyciek | Redakcja sekretów w skanerze (jest), brak fragmentów kodu w logach (1.6), dostęp przez SSO. |
| Webhook niedostępny z internetu (D4) | Brak automatycznej informacji o pushach | Ręczny „Rescan” na pilotaż. |

## 6. Czego nie widziałem lub nie zweryfikowałem

Do potwierdzenia z zespołem platformy, zanim ruszy faza 2:

- Konwencja nazw (strona Confluence ARP „Naming convention … Harvard standard”): niedostępna.
- **Definicja zadania serwisu wzorcowego** (obraz, `secrets`, log driver, sidecary): w `evnm-infrastructure` jest tylko zaślepka `dummy`, rzeczywista leży w repozytorium serwisu i jej nie przejrzałem.
- Współdzielony workflow wdrożenia do ECS i rola GitHub OIDC dla nowego repozytorium (`arp-github`): niedostępne.
- Czy podsieci `Tier=private` mają wyjście do internetu (NAT) do `github.com` i API dostawcy AI, albo czy są punkty końcowe VPC (np. Bedrock).
- Jak użytkownicy docierają do wewnętrznego ALB (VPN, adresacja).
- Czy Okta może zostać użyta przez ALB (`authenticate-oidc`) i kto zakłada aplikację Okta dla MIP.
- Limity: liczba baz na instancji RDS, rozmiar dysku (dziś 20–40 GiB, maksimum 50 GiB), czy instancja udźwignie dodatkowy serwis.
- Czy wolno wysyłać kod do wybranego dostawcy AI (D5).
- Czy w środowisku `perf` MIP jest potrzebny w ogóle (D6).

## 7. Powiązania

- `todo/.scratch/mip/issues/29-deploy-team-machine.md`: „jedna wspólna maszyna z tokenem” zostaje zastąpiona wdrożeniem na ECS z SSO (D1) za wewnętrznym ALB.
- `todo/.scratch/mip/issues/30-connect-approved-ai-provider.md`: odpowiada decyzji D5 i punktowi 1.12.
- `todo/todo.md`, sekcja 2 „Bezpieczeństwo AI”: limity kosztu i rejestr tego, co wysłano do modelu, to warunek włączenia AI na wspólnym środowisku.
- `docs/ai-analysis.md`: opis trybów AI lokalnie. Po fazie 1 dopisać sekcję o AWS (źródło kluczy, limity).

## 8. Lista rzeczy, których brakuje (żeby o nich nie zapomnieć)

Stan na dzień dodania. Pozycje odhaczać tutaj, a nie tylko w PR-ach.

#### Do zrobienia po stronie aplikacji

- [x] **Role: egzekwowanie.** Zrobione: przy włączonym logowaniu decyzje o wymaganiu (`APPROVE_REQUIREMENT`, `WITHDRAW_REQUIREMENT`, `ACCEPT_DEVIATION`, `RETIRE_BY_DESIGN`) i odstępstwo na mapowaniu (`DIFFERENT_BY_DESIGN`) wymagają roli `domain_expert` (403 `role_required`); reszta jest dla każdego zalogowanego. **Do zrobienia przy wdrożeniu:** `MIP_AUTH_ROLES` musi mapować grupę Okta na `domain_expert` (np. `{"domain_expert":["MIP Experts"]}`); bez tego nikt nie zatwierdzi wymagania. Interfejs pokazuje komunikat błędu, nie ukrywa jeszcze przycisków.
- [x] **Historia zmian w bazie.** Zrobione: tabela `audit_event` (migracja `0002`), jeden wiersz na każde żądanie zmieniające (także odmowy), `GET /api/v1/audit` (filtry `user`, `method`, `failed`) i ekran „Activity” na liście projektów. Eksport CSV (ekran „Activity”, `GET /api/v1/audit/export`, filtry także `since` i `until`) i retencja (`MIP_AUDIT_RETENTION_DAYS`, domyślnie 0 = bez usuwania) są zrobione; **do ustalenia:** jak długo trzymać historię (zasady firmy o zapisach) i kto może ją eksportować (dziś każdy zalogowany, jak oglądanie).
- [x] **Czcionka z Google Fonts:** zastąpiona czcionkami systemowymi (pakiet z czcionką ma licencję OFL-1.1, której polityka firmy nie zatwierdza; Orca).
- [x] **Sprzątanie w testach:** `conftest.py` usuwa katalog `mip-test-*` po sesji.
- [ ] **Skan obrazu:** wyjątki (`.trivyignore`) tylko z uzasadnieniem i datą; sprawdzać, czy obraz bazowy `python:3.12-slim-bookworm` jest aktualny.
- [ ] **Limity kosztu AI** na uruchomienie i miesięczne oraz rejestr tego, co wysłano do modelu (`todo/todo.md`, sekcja 2) przed włączeniem AI na wspólnym środowisku.

#### Do uzgodnienia z ludźmi

- [ ] **AI Project Intake (D5):** szkic odpowiedzi jest w `docs/ai-project-intake.md` (pola `[w nawiasach]` do uzupełnienia przez osobę); zgłosić MIP formularzem „AI Project Intake” (AI Center of Enablement); zgoda na Claude Code nie obejmuje aplikacji. Zapytać też, czy MIP ma czekać na platformę agentów AI od Enterprise Architecture i czy Copilot z modelami Anthropic jest dla tego przypadku drogą dozwoloną (dziś nie wiadomo, czy da się go użyć z aplikacji).
- [ ] **Dostęp aplikacji do modelu (D5):** odpowiedź właściciela AIGW na pytania z `docs/ai-gateway-request.md` (zgłoszenie jeszcze **nie wysłane**), pisemna zgoda na wysyłanie kodu (zadanie #30), źródło poświadczeń, ścieżka sieciowa z AWS. Do tego czasu: `MIP_AI_PROVIDER=heuristic`.
- [ ] **Okta (D1):** aplikacja Okta dla MIP, grupa `MIP Experts`, scope `groups`, `MIP_AUTH_ALB_ARN` i `MIP_AUTH_ISSUER` (pozycja 2.7a).
- [ ] **Token git (1.9):** jaki to token (najlepiej GitHub App, tylko odczyt) i kto go odnawia.
- [ ] **Środowiska** (D6): czy MIP jest potrzebny w `qa` i `perf`.
- [ ] Pytania z sekcji 6 (konwencja nazw, definicja zadania serwisu wzorcowego, wyjście do internetu z podsieci prywatnych, dostęp użytkowników do wewnętrznego ALB, limity RDS).

#### Do zrobienia w `evnm-infrastructure` i `arp-github` (osobne PR-y)

- [ ] Wszystko z fazy 2: baza (2.1), sekrety w Vault (2.2), pliki serwisu (2.3), reguła RDS (2.4), metryki (2.5), logowanie (2.6), Okta na ALB (2.7a).
- [ ] **Repozytorium ECR** `evnm-<env>-migration-intelligence`, **rola budująca** dla workflow z tego repozytorium i **środowiska GitHub** `<env>-build`, `<env>-deploy` (3.3).
- [ ] **Krok wdrożenia na ECS (3.2):** nie ma go nawet w szkicu; trzeba ustalić współdzielony workflow platformy.
- [ ] `build-image-test.yml` to szkic niesprawdzony uruchomieniem (wejścia współdzielonego workflow, obraz budowany z korzenia repozytorium).
- [ ] Warianty `qa` i `prod` workflow budowania (dziś tylko `test`), wyzwalane tagiem wydania (3.1).
- [ ] Zamknięcie zadania #29 i powiązanie #30 z D5 (sekcja 7).

#### Faza 4 i 5

- [ ] Wdrożenie na `test`, test funkcjonalny na prawdziwych repozytoriach w trybie `heuristic` (4.2), potem `prod`; alarmy, kopie zapasowe i runbook (faza 5).