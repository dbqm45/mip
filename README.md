# MIP — Migration Intelligence Platform

Narzędzie, które pokazuje, co z aplikacji **B** (źródłowej) zostało już przeniesione do aplikacji **A** (docelowej), co działa, czego brakuje i co trzeba zrobić, żeby migracja była kompletna.

Implementacja opiera się na pakiecie projektowym w [`docs/architektura-C4-ERD-API.md`](docs/architektura-C4-ERD-API.md) (C4, ERD, backlog API). Najważniejsze zasady:

- Jednostką analizy jest **funkcjonalność biznesowa**, a nie repozytorium czy serwis. Obsługujemy mapowania 1:1, 1:N, N:1, N:M i „brak odpowiednika”.
- Każde ustalenie ma **dowód**: repozytorium, ścieżkę, symbol, linię i commit. Ustalenie bez dowodu jest odrzucane.
- AI/agenci **proponują**. Niejednoznaczne mapowania czekają na **decyzję człowieka** (`ACCEPT`, `REJECT`, `DIFFERENT_BY_DESIGN`, `NEEDS_REVIEW`). Decyzje są audytowane i zachowywane przy kolejnych analizach.
- Status `FUNCTIONALLY_VERIFIED` nadaje **wyłącznie pozytywny wynik testów** uruchomionych na snapshotcie A, który był analizowany (zgodny commit SHA).
- Repozytoria są czytane tylko w trybie **read-only**. Każda analiza zapisuje commity, wersje promptów i konfigurację, więc da się ją odtworzyć.

## Struktura

```
backend/    FastAPI + SQLAlchemy (SQLite dev / PostgreSQL+pgvector), pipeline analizy, testy
  mip/agents/     architecture → feature discovery → semantic mapping → gap analysis → recommendation
  mip/services/   scanner (code intelligence), orchestrator, status, verification, jobs
  mip/api/        REST /api/v1 zgodnie z backlogiem P0–P2 (+ dashboard, eksport)
frontend/   React + TypeScript + Vite — UI
samples/    przykładowe aplikacje B i A (mikroserwisy Java/Spring, Python/FastAPI, Express, React)
docs/       dokumenty projektowe
```

## Szybki podgląd na danych demonstracyjnych

Nie musisz podawać własnych repozytoriów. MIP ma wbudowany projekt demonstracyjny na przykładowych repozytoriach z `samples/`: 6 serwisów aplikacji B (Java/Spring, Python, Node, React) i 5 serwisów aplikacji A.

Demo przechodzi przez prawdziwy pipeline (skan i analiza), a do tego zawiera:
- decyzje recenzenta (akceptacja, „świadoma różnica”);
- zadania w backlogu z osobami;
- dwa prawdziwie uruchomione testy: zaliczony (account-service) i niezaliczony (profile-service);
- drugą analizę w trybie „symulacja LLM”, która pokazuje ekrany oceny modelu bez klucza API i bez kosztów (wyniki oznaczone `[DEMO]`, model `demo-mock`).

Sposoby uruchomienia (wystarczy jeden):

```bash
./scripts/demo.sh
```

```bash
docker compose up --build
```

`scripts/demo.sh` używa własnego środowiska Pythona (`backend/.venv`) i własnej bazy (`backend/mip-demo.db`), więc nie instaluje pakietów globalnie i nie rusza bazy deweloperskiej `backend/mip.db`. Opcja `--reset` tworzy bazę demo od nowa.

W Dockerze demo ładuje się samo przy pierwszym starcie (`MIP_SEED_DEMO=true`). Na pustej liście projektów jest też przycisk **„Załaduj dane demonstracyjne”** (`POST /api/v1/demo`), a z terminala działa `cd backend && python -m mip.seed` (`--reset` tworzy demo od nowa).

## Uruchomienie lokalne

Backend (Python ≥ 3.11):

```bash
cd backend && pip install -r requirements-dev.txt
```

```bash
cd backend && python -m mip.seed
```

```bash
cd backend && MIP_ALLOW_LOCAL_VERIFICATION=true uvicorn mip.main:app --reload --port 8000
```

`mip.seed` tworzy projekt demonstracyjny na repozytoriach z `samples/` i uruchamia na nich analizę.

Frontend (Node ≥ 20), w drugim terminalu:

```bash
cd frontend && npm install && npm run dev
```

UI działa pod adresem http://localhost:5173, a dokumentacja API (OpenAPI) pod http://localhost:8000/docs.

Wszystko w Dockerze (PostgreSQL z pgvector, backend, UI pod http://localhost:8080):

```bash
docker compose up --build
```

## UI

| Widok | Co pokazuje |
|---|---|
| Przegląd | ile funkcjonalności B ma odpowiednik w A, rozkład statusów, kolejka decyzji, luki według wagi, postęp według obszarów biznesowych, pokrycie wymiarów, commity analizy |
| Mapowanie B → A | każda funkcjonalność B, jej odpowiedniki w A, pasek pokrycia (API, backend, frontend, dane, integracje, bezpieczeństwo, testy), panel decyzji z dowodami z obu stron |
| Katalog funkcjonalności | funkcjonalności B i A z endpointami, widokami, encjami, integracjami, testami i dowodami; ręczne dodawanie; uruchamianie testów |
| Luki | braki i rozbieżności z wagą, wpływem i rekomendacjami |
| Backlog migracji | zadania z kryteriami akceptacji, testami i zależnościami; priorytet, status, osoba; eksport CSV/JSON |
| Weryfikacja | historia uruchomień testów (wynik, commit, log) |
| Historia analiz | snapshoty i commity, ślad pracy agentów (model, wersja promptu, odrzucone odpowiedzi), decyzje recenzentów |
| Aplikacje i repozytoria | repozytoria B i A, skanowanie, snapshoty, wykryte serwisy i frameworki |

## Pipeline analizy

1. **Repository discovery**: checkout read-only (klon `--depth 1` dla URL lub ścieżka lokalna) i niezmienny snapshot.
2. **Code intelligence** (`services/scanner.py`): endpointy (Spring, FastAPI/Flask, Express), routing frontendu (React Router, konfiguracje obiektowe), encje (JPA, SQLAlchemy/Django, `CREATE TABLE`), integracje (Kafka/Rabbit/JMS, `@Scheduled`, cron, kolejki), reguły autoryzacji, testy.
3. **Feature discovery**: grupuje artefakty w funkcjonalności biznesowe (zasób + operacja, np. „Customer — eksport”).
4. **Semantic mapping**: szuka odpowiedników mimo innych nazw i granic serwisów (np. `customer-service` w B ↔ `account-service` + `profile-service` w A), liczy pokrycie w każdym wymiarze, ocenia pewność i oznacza przypadki do przeglądu.
5. **Gap analysis**: zamienia brak pokrycia na luki z kategorią, wagą i wpływem.
6. **Recommendations**: tworzy zadania z kryteriami akceptacji, testami i zależnościami, bez duplikatów.
7. **Verification** (osobno, dla wybranej funkcjonalności): rzeczywiste uruchomienie testów.
8. **Status update**: statusy wyliczane z mapowań, decyzji i wyników testów.

Każdy wynik agenta jest walidowany schematem Pydantic (`agents/contracts.py`) przed zapisem. Odpowiedzi niepoprawne są odrzucane i liczone w `agent_run.rejected_outputs`.

### Mapowanie: heurystyka albo Claude (LLM)

Sposób mapowania wybierasz przy każdej analizie (lista obok przycisku „Uruchom analizę” albo pole `mapping_provider` w `POST /projects/{id}/analyses`). Domyślną wartość ustawia `MIP_AI_PROVIDER`.

- **`demo`**: symulacja oceny LLM bez wywołania API, do oglądania ekranów (wyniki oznaczone `[DEMO]`, koszt 0).
- **`heuristic`** (domyślnie): deterministyczne dopasowanie po zasobach, operacjach i słowniku synonimów (do nadpisania w `project.config.synonyms`). Nie wymaga klucza ani nic nie kosztuje.
- **`anthropic`**: heurystyka wybiera kandydatów z A, w tym funkcjonalności o tej samej operacji, ale zupełnie innych nazwach. Następnie Claude (`agents/llm.py`) czyta wycinki kodu obu stron i dla każdej funkcjonalności B ocenia każdego kandydata (`EQUIVALENT` / `PARTIAL` / `NOT_EQUIVALENT`), pokrycie wymiarów oraz konkretne różnice w zachowaniu (np. brak filtra, walidacji, autoryzacji), każdą z odwołaniem do pliku i linii.

Zabezpieczenia w trybie LLM:
- Odpowiedź modelu jest wymuszona schematem (structured outputs) i walidowana Pydantic.
- Różnice cytujące pliki, których model nie dostał, oraz kandydaci spoza listy są odrzucani (`rejected_outputs` w śladzie agenta).
- Model może **obniżyć** pokrycie wymiaru, ale nigdy nie podniesie go ponad to, co pokazuje struktura kodu. Status „Zweryfikowane” nadal dają tylko testy.
- Wyniki niepewne albo sprzeczne z dopasowaniem po nazwach trafiają do przeglądu przez człowieka.
- Kod repozytorium jest traktowany jako dane: sekrety są redagowane już przy skanowaniu, a prompt nakazuje ignorować instrukcje zawarte w kodzie.
- Gdy wywołanie się nie powiedzie (brak klucza, odmowa, limit), dana funkcjonalność dostaje wynik heurystyczny oznaczony „bez LLM” i wymaga przeglądu. Po błędzie uwierzytelnienia kolejne wywołania są wstrzymywane.

Koszt: jedno wywołanie modelu na funkcjonalność B, która ma kandydatów (domyślnie `claude-opus-5-5`, effort `high`), z limitem `MIP_LLM_MAX_CALLS`. Prompt systemowy jest cache'owany.

Zużycie tokenów (wejście, odczyt i zapis cache, wyjście) i szacowany koszt w USD są zapisywane:
- przy każdym mapowaniu (panel mapowania),
- przy każdej analizie (Historia analiz, z podziałem na modele, gdy zadziałał fallback),
- jako suma dla projektu (Przegląd).

Koszt liczony jest z cennika API Anthropic (`agents/pricing.py`), bez rabatów i podatków. Wywołania zakończone odmową też są liczone, bo są rozliczane. Ceny można nadpisać zmienną `MIP_LLM_PRICING` (JSON).

Dane uwierzytelniające: `ANTHROPIC_API_KEY` w środowisku backendu albo profil z `ant auth login`. W trybie LLM wycinki kodu (do 30 linii na endpoint i encję, po redakcji sekretów) są wysyłane do API Anthropic.

## Konfiguracja (zmienne środowiskowe)

| Zmienna | Domyślnie | Opis |
|---|---|---|
| `MIP_DATABASE_URL` | `sqlite:///backend/mip.db` | np. `postgresql+psycopg://user:pass@host/mip` |
| `MIP_WORKDIR` | `backend/.mip-work` | katalog klonów repozytoriów |
| `MIP_ALLOW_LOCAL_VERIFICATION` | `false` | pozwala uruchamiać polecenia testowe lokalnie (tylko dev; produkcyjnie: izolowany runner) |
| `MIP_VERIFICATION_TIMEOUT` | `300` | limit czasu testu w sekundach |
| `MIP_SYNC_JOBS` | `false` | zadania synchronicznie (testy) |
| `MIP_AI_PROVIDER` | `heuristic` | domyślny sposób mapowania: `heuristic` lub `anthropic` |
| `MIP_LLM_MODEL` | `claude-opus-5-5` | model oceniający równoważność |
| `MIP_LLM_EFFORT` | `high` | `low` / `medium` / `high` / `xhigh` / `max` |
| `MIP_LLM_MAX_CALLS` | `200` | limit wywołań modelu na jedną analizę |
| `MIP_LLM_MAX_CANDIDATES` | `5` | ilu kandydatów z A model ocenia dla jednej funkcjonalności B |
| `MIP_LLM_PRICING` | — | nadpisanie cennika, np. `{"claude-opus-5-5": {"input": 4, "output": 20, "cache_read": 0.2, "cache_write": 5}}` (USD / 1 mln tokenów) |
| `MIP_LLM_CONCURRENCY` | `4` | równoległe wywołania |
| `MIP_SEED_DEMO` | `false` | przy pierwszym starcie (pusta baza) tworzy projekt demonstracyjny z `samples/` |
| `MIP_CORS_ORIGINS` | `http://localhost:5173` | dozwolone originy UI |

Tożsamość recenzenta w MVP pochodzi z nagłówka `X-User` (pole „Recenzent” w UI). SSO i RBAC na poziomie projektu są w planach.

## Testy

```bash
cd backend && python -m pytest
```

```bash
cd frontend && npm run typecheck
```

## Ograniczenia MVP

- Jakość mapowania LLM nie była jeszcze mierzona na prawdziwych repozytoriach: testy używają zamockowanego API. Przed szerszym użyciem warto porównać oba tryby na pilocie (sekcja 9 dokumentu).
- Ekstrakcja kodu opiera się na wzorcach (regex), a nie na pełnym AST (Tree-sitter jest w planach). Nietypowe frameworki mogą wymagać rozszerzenia `scanner.py`.
- Weryfikacja uruchamia polecenie lokalnie bez powłoki, z minimalnym środowiskiem i timeoutem, ale bez izolacji kontenerowej. W produkcji należy podmienić `services/verification._execute` na runner kontenerowy.
- Prywatne repozytoria: URL nie może zawierać poświadczeń (walidacja odrzuca taki adres). Dostęp należy skonfigurować po stronie serwera (credential helper / secrets manager).
- Zadania w tle działają w puli wątków procesu API. Interfejs `services/jobs.submit` pozwala zastąpić ją Celery/Temporal.
