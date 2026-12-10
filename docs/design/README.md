# Design system of the interface

Similar sections, elements and actions look and behave the same on every screen. This page says how, and what to do
when a screen seems to need something new. The code is the source of truth: `frontend/src/labels.ts` (words and
states), `frontend/src/components/ui.tsx` (components) and `frontend/src/styles.css` (tokens and styles).

## Principles

1. **A page composes, it does not style.** A page in `src/pages` builds itself from the components below. It brings no
   colours, no tone maps and no CSS values of its own.
2. **A state is a word, a tone and an icon, always together.** Every state the interface shows is in `STATES` in
   `labels.ts`. A page asks `stateOf(kind, value)` or renders `<Pill kind=… value=…>`; it never decides a colour.
3. **One name for one thing.** Words that mean the same everywhere are in `TERMS` in `labels.ts` (for example
   *No counterpart in A*, *By design*, *Area*). A page title is the label of its menu entry (`pageTitle()` in
   `ProjectLayout.tsx`). Don't write a synonym. Words are for a person who does not read code: *Covered*, *Partial*,
   *Differs*, *Missing in A*, *By design*; the technical name of a feature stays on the Evidence tab.
4. **Sizes come from tokens.** Spacing, type size and radius use the `--s-*`, `--t-*` and `--r-*` tokens in `:root`.
5. **One pattern per job.** A list is a `DataList`, its filters a `FilterBar`, the detail of a row opens in a `Drawer`,
   and a decision is taken from the drawer footer. A feature of B opens in one place everywhere: the `FeaturePanel`
   (Summary · Exit plan · Evidence, and *Your decision* in its footer, with what each choice does).
6. **A feature of B and what A has for it are one row.** `PairRow`: B on the left, A on the right (or a dashed box
   saying why there is none), joined by a line in the colour of the state with the state's word on it.
7. **One next step.** A page that can say what to do next says it once, in the ink band of `NextStep`, and lists the
   rest in order with `StepList`.

## Navigation

The sidebar asks the questions of a migration, in order: *What is in A?* (Features, Architecture, Reference list),
*What is left?* (Gaps, Migration backlog, Verification), *Can B be switched off?* (Readiness), and *Record* (History),
under Overview and Decisions. Pages that answer one question are one menu entry with views, shown as tabs under the
title (`HUBS` and `HubLayout` in `ProjectLayout.tsx`): Features (Side by side · List · By layer), Readiness (Criteria ·
Exit plan · How it was analysed) and History (Timeline · Analysis runs). Old addresses redirect to the new ones.
The pages outside a project (Projects, New project, Activity) have a sidebar of their own with Projects and Activity
(`WorkspaceLayout`); both sidebars end with the person (`SidebarUser`).

## Tones and tokens

| Tone | Means | Used for |
|---|---|---|
| `ok` | done | covered (tested: filled; not tested: outlined), accepted, met |
| `pr` | A differs from B | differs, running, in progress |
| `wa` | part, or needs a person | partial, to confirm, unknown |
| `bad` | wrong or missing | missing in A, failed, critical |
| `neu` | neutral | not compared yet, low, by design |
| `ai` | made by AI, and a person's decision on the timeline | shown in the accent colour |

Compare and Architecture show where a feature works now with `Presence` (`on`, `off`, `partial`, `plain`) and the
`PresenceLegend`.

| Token | Steps |
|---|---|
| Spacing `--s-*` | 4, 8, 12, 16, 20, 24, 32, 40, 48 px |
| Type `--t-*` | meta 12, label 13, body 14, title 16, card 20, kpi 24, page 28, hero 44 px |
| Radius `--r-*` | s 8, m 12, card 20, l 20, pop 20, pill 999 px |

The type is Inter (`@fontsource-variable/inter`, bundled). The ground is warm grey (`--canvas`), cards are white and
borderless; the accent is ink (`--accent`), so colour is left to the states. The order of the states, wherever they
are listed or counted, is `STATUS_ORDER` in `labels.ts`.

## Components

All in `frontend/src/components/ui.tsx`.

| Job | Component |
|---|---|
| Top of every page: back link, title, subtitle, analysis context, actions | `PageHeader`, `AnalysisContext`, `AppsContext` |
| A state | `Pill` (icon + word from `STATES`), `StateDot` beside a word, `StateKey` (feature states: counts or meanings), `CountKey` (counts of any other kind, under its `StatusBar`) |
| Lines that each start with the icon of a state (what the tool reads, what closing removes) | `StateList` |
| A feature of B and its counterpart in A | `PairRow` (`bNone` when B has nothing, e.g. new in A); opened in `FeaturePanel` (`components/FeaturePanel.tsx`) |
| The top of the three views of Features: search, *Add a feature by hand*, tabs by state, meanings | `FeaturesHeader`, `AddFeatureDrawer` (`components/FeaturesChrome.tsx`) |
| Views of one page, or a choice between a few | the hub tabs of `PageHeader`; `Segmented` |
| What to do next, and in what order | `NextStep`, `StepList` |
| A label that is not a state | `Tag` |
| Key numbers, optionally a link to the filtered list | `StatCard` in a `StatGroup` (`state` for a tinted tile) |
| A titled block of a page or a card | `Section`, `CardTitle` |
| A list of rows, groups, selection, paging, empty state | `DataList`, `RowMain`, `Pager` |
| Filters: search first, then switches, then lists in the order Status · Area · Severity/Priority · Category | `FilterBar`, `SearchField`, `Select`; over a table, a `.toolbar` of `Segmented` tabs with counts |
| Detail of a row and the decision on it | `Drawer`, `DrawerSection`, `DrawerFooter` |
| A sequence of events | `TimelineCards` |
| Icon in a coloured tile, legend, notice | `IconTile`, `Legend` (`CoverageLegend`, `PresenceLegend`), `Banner` |
| Nothing to show, an error, loading | `Empty`, `ErrorNote`, `Loading` |
| Coverage and distribution | `CoverageStrip`, `StatusBar`, `Confidence` |
| Evidence of a mapping | `EvidenceList`, `EvidenceItem`, `EvidencePairs` |
| Export | `ExportButton` (in the page header) |

`styles.css` is in layers: TOKENS · BASE · SHELL · COMPONENTS · PAGES · MEDIA. A rule for one page goes in PAGES and
stays small; anything a second page needs moves to COMPONENTS.

## When a new variant is allowed

Before adding anything, look for the existing component and use it as it is. A new variant (a prop, a tone, a class)
is allowed when all of these hold:

- **The meaning is new**, not the look. A state the registry doesn't know is added to `STATES` with its word, tone
  and icon. It never becomes a new colour on one page.
- **It goes in the shared place:** the component in `ui.tsx` and its style in the COMPONENTS layer of `styles.css`,
  so the next screen gets it too.
- **It uses the tokens.** A value off the scale needs a reason written next to it
  (`/* stylelint-disable-line … -- <reason> */`).
- **The screens test is updated** in the same pull request, so the change is visible in review.

A new tone, token step or pattern changes every screen. Agree on it first, then add it to this page.

## Guards

CI blocks a pull request that breaks these rules:

- `npm run lint:css`: stylelint; `border-radius`, `font-size`, `gap` and `padding` take only tokens.
- `npm run lint:design` (`frontend/scripts/check-design.mjs`): no page in `src/pages` defines its own tone type, tone
  map, tone written into an object or colour.
- `npx playwright test` (`frontend/e2e/screens.spec.ts`): screenshots of the 19 screens of the demo project. After a
  deliberate visual change, run it with `--update-snapshots` and commit the new screenshots. CI on Linux writes the
  screenshots it does not have (`--update-snapshots=missing`).
