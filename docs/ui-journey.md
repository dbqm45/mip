# UI Journey Analysis: co użytkownik może osiągnąć w interfejsie

Etap 4 silnika (`docs/engine.md`). Nie porównuje ekranów, komponentów ani wyglądu. Porównuje to, **do czego użytkownik może dojść** w interfejsie B i w interfejsie A i **ile kliknięć** to zajmuje.

## Pomysł

- **Ekran** to trasa frontendu z komponentem (to skaner już znał).
- **Wywołanie** to to, co komponent robi z API: `fetch('/api/customers')`, `axios.put(...)`, `this.http.get(...)`. Wywołanie jest operacją funkcji (`customer.list`, `customer.update`), tak samo jak endpoint po stronie serwera, więc łączy ekran z funkcją.
- **Link** to przejście do innego ekranu: `<Link to>`, `href`, `routerLink`, `navigate(...)`, `router.push(...)`.
- **Wejście** to miejsce, od którego użytkownik zaczyna: ekran, do którego nic nie prowadzi, oraz strona najwyższego poziomu (`/customers`), bo do niej prowadzi menu, a menu nie jest w komponentach.
- **Ścieżka do operacji** to najkrótsza droga linków od wejścia do ekranu, który ją wywołuje. Liczba kliknięć to jej długość.
- **Porównanie:** dla operacji, do której użytkownik dochodzi w B, mapowanie mówi, co robi to samo w A. Jeśli ekran A prowadzi do tej funkcji: `REACHED`, z liczbą kliknięć po obu stronach. Jeśli A ma funkcję, a żaden ekran do niej nie prowadzi: `NOT_REACHED` (to jest luka interfejsu). Jeśli nic w A tego nie robi: `NO_COUNTERPART` (to nie sprawa interfejsu, jest w lukach funkcjonalnych).

Wszystko jest wyliczane z tego, co skan znalazł w repozytoriach frontendu, nic nie jest zapisywane (`services/ui_journey.py`, `GET /projects/{id}/ui-journeys`). Krok „UI Journey Analysis” workflow bierze z tego fakty i problemy, a panel kroku pokazuje tabelę „co użytkownik osiąga w B, a co w A”.

## Co mówi, gdy nie umie

Frontend, którego narzędzie nie przeczytało, nie udaje frontendu bez ścieżek:

- brak repozytorium frontendu albo tras, których skaner nie rozumie: „No screens were found…”;
- ekrany są, ale żaden nie woła API (komponentów nie ma w repozytorium albo woła je w formie, której skaner nie czyta): „The journeys cannot be followed.” Krok zostaje „Not started”, nie „Completed”;
- ekrany, do których żaden link nie prowadzi z wejścia: wymienione.

## Co czyta skaner

| Co | Rozpoznawane |
|----|--------------|
| Komponenty | deklaracja `function`, `class` albo `const` z nazwą pisaną wielką literą; plik `.vue` (nazwa pliku) |
| Wywołania | `fetch(url, {method})` oraz `axios`, `http`, `api`, `client`, `httpClient`, `ky` lub `$http` z `.get`, `.post`, `.put`, `.patch`, `.delete` (także `this.http.get<T>(url)` z Angulara); część wyliczana w szablonie `${id}` to parametr; `'/api/x/' + id` to jeden element, nie lista |
| Linki | `to=`, `href=`, `routerLink=`, `navigate(`, `navigateByUrl(`, `push(`, `replace(` ze ścieżką zaczynającą się od `/`; link do `/api/...` nie jest ekranem |
| Trasy | jak dotąd, plus `element: <X />` (obiekt trasy React Routera); w Angularze trasy zagnieżdżone (`children`) z całą ścieżką i moduły ładowane leniwie (`loadChildren`), których trasy wchodzą pod trasę, która je ładuje |
| Angular: klasy | `@Component`, `@Injectable`, `@NgModule`; `templateUrl` łączy komponent z plikiem `.html` |
| Angular: szablony | `routerLink="/x"`, `[routerLink]="['/x', id, 'edit']"`, `routerLink="edit"` i `".."` (względem ekranu), `href`, `{{ }}` jako parametr |
| Angular: serwisy | to, co klasa dostaje w konstruktorze (`private x: XService`) lub przez `inject(XService)`, i wywołania `this.x.metoda(`; wywołanie HTTP z tej metody serwisu jest wywołaniem ekranu |

## Angular w różnych wersjach (package.json)

Frontendy eBO i EVA są w Angularze, ale w różnych wersjach, a Angular nie jest pisany jedną formą. Skaner czyta `package.json` najbliższy plikowi (`@angular/core`) i na tej podstawie wie, jakich form szukać; wersja jest zakresem z `package.json`, nie zainstalowaną (liczy się wersja główna).

| Forma | Angular |
|-------|---------|
| `loadChildren: './x/x.module#XModule'` | do 8 (od 9 nie istnieje) |
| `loadChildren: () => import('./x/x.module')` | od 8 |
| komponent samodzielny (`standalone`), `loadComponent`, `inject()` | od 14 |
| moduły, `RouterModule.forChild`, wstrzykiwanie w konstruktorze | wszystkie |

Karta repozytorium i panel kroku mówią wprost: „Angular 12 (from package.json, ~12.2.0): NgModule routing, constructor injection, lazy modules with import(), no standalone components or inject() (they are from Angular 14).” Bez `package.json` albo z wersją nie do odczytania (`latest`) czytane są wszystkie formy, i to jest powiedziane. AngularJS (pakiet `angular`, 1.x) jest rozpoznany i mówi, że jego tras i szablonów nie czyta. W repozytorium z kilkoma `package.json` rządzi najbliższy.

Przy okazji poprawiony został błąd skanera: plik kończący się na „it” (`CustomerEdit.jsx`, `Submit.tsx`) był uznawany za test integracyjny i pomijany.

## Czego jeszcze nie ma

1. **Formularze i pola.** Nie wiemy, co użytkownik wpisuje, tylko dokąd woła API.
2. **Przyciski i menu.** Wywołanie z `onClick` jest widoczne jako wywołanie komponentu, nie jako osobny krok; menu nie jest w ścieżkach.
3. **Wspólne komponenty.** Wywołanie z komponentu, który ekran tylko osadza (komponent-dziecko w szablonie), nie jest przypisane do ekranu. W Angularze wywołania przez serwis wstrzyknięty do komponentu są obsłużone (komponent → serwis → HTTP); serwis, który woła inny serwis, jeszcze nie (jeden poziom). To pierwsza rzecz do sprawdzenia na prawdziwym eBO.
4. **Wywołania pod adresami z konfiguracji i generowane klienty API** (np. z OpenAPI): wymagają łączenia ze specyfikacją.
5. **Ścieżki jako luki.** `NOT_REACHED` jest w kroku i w tabeli, ale nie jest jeszcze luką w liście luk ani zadaniem w backlogu.
6. **Trzy poziomy z planu** (ścieżka biznesowa, możliwości interfejsu, implementacja jako kontekst): pierwszy i trzeci są tu w postaci ścieżki i wywołań; „możliwości interfejsu” (co ekran pozwala zrobić, nazwane po biznesowemu) zostaje.

## Pytania do Ciebie

1. **Jakie frameworki mają frontendy eBO i EVA?** Odpowiedź: oba Angular, w różnych wersjach; wersja jest brana z `package.json` (sekcja wyżej). Zostaje sprawdzenie na prawdziwych repozytoriach: wskaż jeden ekran z każdej strony, dla którego wiesz, jak użytkownik dochodzi do zapisu, a sprawdzę, czy narzędzie to widzi.
2. **Czy `NOT_REACHED` ma tworzyć lukę** (kategoria FRONTEND, waga średnia) i zadanie w backlogu? Rekomendacja: tak, jak luka „Missing UI view”, z dowodem w pliku i linii wywołania.
