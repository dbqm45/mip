# Kanoniczny model możliwości: projekt do decyzji

Propozycja przed kodem. Plan (`docs/plan.md`, blok 3) chce możliwości biznesowych niezależnych od nazw, np. `Customer Search` w B i `Party Lookup` w A, z relacjami N:M, pewnością, dowodami i korektą człowieka. Dokument mówi, co już jest, co proponuję zbudować i o co pytam, zanim powstanie migracja.

## Co jest dziś

- **`BusinessCapability`** (tabela `business_capability`): nazwa i opis, unikalna w projekcie. Używa jej wymaganie (`capability_id`), plan wyjścia (obszary), kolejka, eksporty i gotowość obszaru do zobowiązania. W kodzie jest około 80 odwołań, więc zmiana jej znaczenia dotyka wielu ekranów.
- **`Feature.capability_id`** i **`Feature.business_capability`** (tekst). Tekst wylicza skan z nazwy zasobu (`capability_name(resource)`), więc **możliwość zależy od nazwy**: `customer` w B i `party` w A to dwie różne możliwości, mimo że ten sam człowiek mówi o jednym.
- Możliwości są przypisywane głównie funkcjom strony B (wymagania powstają dla B). Funkcje A mają tekst, ale nie wchodzą do żadnej wspólnej grupy.
- **Mapowanie** (`FeatureMapping` i jego cele) już łączy funkcję B z funkcjami A, z pewnością, dowodami i decyzją człowieka. To najlepsze, co mamy, jako sygnał, że dwie funkcje są „o tym samym”.

## Co proponuję

Kanoniczna możliwość to **grupa funkcji obu stron, którą ktoś uznał za tę samą odpowiedzialność**, a nie nazwa. Buduję ją z tego, co już wiadomo, w trzech krokach; każdy daje coś użytecznego sam.

### Krok 1: możliwość z decyzji, nie z nazwy (bez nowej tabeli)

- Gdy mapowanie jest **zaakceptowane**, funkcje A z jego celów dołączają do możliwości funkcji B (`capability_id`). Możliwość ma wtedy po obu stronach to samo `capability_id`, mimo różnych nazw zasobu.
- Człowiek może **scalić dwie możliwości** (np. „Party” do „Customer”: wszystkie funkcje i wymagania przechodzą, stara nazwa zostaje jako alias, żeby import tabeli z nazwą „Party” trafił we właściwe miejsce) oraz **zmienić nazwę** możliwości. Decyzja w historii, rola eksperta.
- Skutek: plan wyjścia i luki można liczyć na możliwościach „po znaczeniu”, a nie po nazwach zasobów.
- Zmiana schematu: tabela aliasów (`capability_alias`: możliwość, nazwa) i, jeśli zdecydujemy, pole pewności na powiązaniu. Migracja addytywna.

### Krok 2: pewność i dowód członkostwa

- Każde przypisanie funkcji do możliwości ma **skąd wiadomo**: z nazwy (skan), z zaakceptowanego mapowania, z decyzji człowieka. Zapisywane jako powód, jak notatka przy decyzji.
- Człowiek zawsze wygrywa: przypisanie ręczne nie jest nadpisywane przez następny skan (jak nazwa i grupa funkcji w `feature_edit`).
- Skutek: widać, które możliwości są pewne (zatwierdzone), a które to tylko zgadnięcie z nazwy.

### Krok 3: relacje N:M i dopasowanie po znaczeniu

- Funkcja bywa w kilku możliwościach (np. „Eksport klientów” w „Klienci” i „Raporty”). Wymaga tabeli powiązań (`capability_feature`) zamiast jednej kolumny.
- Propozycje nowych powiązań z sygnałów, które już liczy mapowanie: znaczenie (model językowy), zachowanie (parametry, treści), dane (encje), integracje i testy. Człowiek zatwierdza, nic nie scala się samo.
- Ten krok zmienia najwięcej (każdy ekran, który dziś czyta `capability_id` jednej wartości), więc robimy go **dopiero po kroku 1 i 2**, gdy wiadomo, czy jest potrzebny.

## Czego świadomie nie robię

- **Nie wprowadzam embeddingów** do dopasowania w tym projekcie (osobna pozycja planu, T19).
- **Nie scalam możliwości automatycznie.** Scalenie zmienia plan wyjścia, więc zawsze decyduje człowiek.
- **Nie ruszam wartości tekstowej `Feature.business_capability`.** Zostaje jako ślad ze skanu; ekrany czytają `capability_id`.

## Pytania do Ciebie

1. **Czy funkcja ma być w jednej możliwości (kroki 1–2), czy w wielu (krok 3)?** Rekomenduję zacząć od jednej: to pokrywa przypadek z eBO (widok albo proces należy do jednego obszaru) i nie ryzykuje zmiany każdego ekranu.
2. **Kto scala i zmienia nazwę?** Rekomenduję rolę eksperta (jak poprawka nazwy funkcji), z wpisem w historii.
3. **Czy plan wyjścia ma grupować po kanonicznych możliwościach?** Rekomenduję tak, a nazwa możliwości jest nazwą obszaru (jest to dziś w praktyce to samo, tylko po scaleniu bez rozdwojenia „Customer” i „Party”).
4. **Alias przy imporcie tabeli:** czy nazwa z tabeli, której nie znamy, ma trafić do istniejącej możliwości po aliasie, czy zawsze tworzyć nową? Rekomenduję alias, a w razie braku nowa możliwość, jak dziś.

## Kryterium sukcesu kroku 1

Na dwóch aplikacjach, w których ta sama odpowiedzialność nazywa się inaczej (przykład: `customer` w B, `party` w A), po zaakceptowaniu mapowań plan wyjścia pokazuje **jeden** obszar z funkcjami obu stron, a nie dwa. Test: demo plus para funkcji o różnych nazwach, scalenie i sprawdzenie, że wymagania, plan i eksport widzą jedną możliwość.
