# ImpFamiliar — lista zmian

*[English version](../CHANGELOG.md)*

Ważne zmiany ImpFamiliar, od najnowszych. Każdy nagłówek to dokładnie tag git wydania, `vX.Y.Z`;
`Unreleased` to to, co jest zrobione dla następnego.
`v0.0.1` to ten sam kod co `familiar/v0.0.1` w repo Imp Lab, gdzie jest historia jego zmian.

Kategorie: Dodane, Zmienione, Poprawione, Usunięte, Bezpieczeństwo, Zgodność, Znane ograniczenia.

## v0.0.3 — 2026-12-10

Własne role, z tym, co znaczą, i role dodatkowe płytki, w wierszu poleceń i w TUI; Twister w przykładzie.
Opisane w [pierwszych krokach](getting-started.pl.md).

| Co | Wersja |
|---|---|
| ImpFamiliar | 0.0.3 |
| Format konfiguracji | `v1` (`[familiar] format = "v1"`) |
| Python | 3.12 lub nowszy |
| System | Linux |
| TUI | Textual 8.2 lub nowszy, poniżej 9 (dodatek `[tui]`) |
| Sprawdzone płytki | [lista](tested-boards.pl.md) |

### Dodane

- Role dodatkowe płytki: `familiar board role NAZWA --add-extra ROLA` / `--remove-extra ROLA`, `[extra_roles]` w
  profilu. Płytkę wybiera się po jej roli; `--role ROLA --extra` (w `run` i `board monitor`) bierze też płytkę,
  która ma ją jako rolę dodatkową. Bez ostrzeżenia, gdy build jest dla roli dodatkowej płytki.
- Twoje własne role w profilu, z tym, co znaczą: `familiar role list`, `role add NAZWA ["OPIS"]`,
  `role help NAZWA ["OPIS"]`, `role remove NAZWA` (`[defined_roles]`). Role, które może mieć płytka: role
  projektu i role profilu.
- `familiar doctor` ostrzega o roli płytki, która nie jest zdefiniowana.
- W TUI: menu Roles (Show the roles, Add a role, What a role means, Remove a role); Extra roles w szczegółach
  płytki; `+ new role` w Set role i Add board.
- Przykład `examples/zephyr-samples`: polecenie `twister` (na native_sim): jeden scenariusz, kilka albo znowu te,
  które nie przeszły (`-- --only-failed`); rola `spare`.
- W poradniku: tabela „Wiersz poleceń i TUI”: co robi każdy z nich.

### Zmienione

- Teksty mówią „role” i „extra roles”, tak jak klucze `role` i `extra_roles`.
- Rola niezdefiniowana: `no role 'x' (roles: ...); add it: familiar role add x` (było
  `no role 'x' in familiar.toml`).
- `familiar board list` pokazuje role dodatkowe: `role node +nexus`; jego wiersze JSON mają `extra_roles`, tak samo
  wynik `board role`.
- W TUI: szczegóły płytki pokazują `role:` i `extra roles:`, bez opisu (ten jest w menu Roles); Set role i Add
  board wybierają tylko z listy (dowolna nazwa: w wierszu poleceń, gdy żadna rola nie jest zdefiniowana).

### Poprawione

- TUI nie wywraca się już, gdy zamyka się w trakcie ponownego czytania płytek.

### Zgodność

- familiar 0.0.2 odrzuca profil z `[extra_roles]` albo `[defined_roles]`: to dla niego nieznane tabele. Profil bez
  nich działa z obiema wersjami.

### Znane ograniczenia

- TUI nie robi wszystkiego, co wiersz poleceń: zobacz tabelę „Wiersz poleceń i TUI” w
  [poradniku](getting-started.pl.md#wiersz-poleceń-i-tui).
- Płytki innych producentów (np. Nordic, STM32) nie są sprawdzone: płytka z kilkoma portami szeregowymi
  albo bez żadnego nie jest traktowana jak jedna płytka.

## v0.0.2 — 2026-12-09

Pierwsze TUI, nad tym samym rdzeniem co wiersz poleceń, i drobne dodatki, których potrzebowało: grupy poleceń,
notatki o płytkach, katalogi profilu. Opisane w [pierwszych krokach](getting-started.pl.md).

| Co | Wersja |
|---|---|
| ImpFamiliar | 0.0.2 |
| Format konfiguracji | `v1` (`[familiar] format = "v1"`) |
| Python | 3.12 lub nowszy |
| System | Linux |
| TUI | Textual 8.2 lub nowszy, poniżej 9 (dodatek `[tui]`) |
| Sprawdzone płytki | [lista](tested-boards.pl.md) |

### Dodane

- TUI (`familiar tui`, dodatek `[tui]` z Textual): płytki w sekcjach (connected, busy, unknown, not connected),
  polecenia w ich grupach i ich warianty z tym, co jest zbudowane, w jednym oknie, myszą albo klawiaturą.
  Uruchomienia, próby i monitory w zakładkach albo w kaflach w dwóch kolumnach; kilka naraz, ale nie to samo dwa
  razy. Te same pytania i ostrzeżenia co w wierszu poleceń, jako okna dialogowe, po kolei, każde z akcją, która
  pyta. Przed akcją na płytce, której monitor działa w TUI: ostrzeżenie, a po „tak” monitor jest zatrzymywany.
- W TUI: szczegóły płytki (identyfikator ukryty do Show id), Add board z rolą, Set role, Edit note, Remove;
  szczegóły polecenia (jego kroki i gdzie są jego ścieżki); Switch profile tylko dla tego okna; Set a folder w
  `[paths]` profilu; Trust the configuration.
- `[familiar] mode = "tui"`: samo `familiar` otwiera TUI; `familiar cli` pokazuje pomoc wiersza poleceń.
- `[tui] boards_refresh` (domyślnie `2s`): jak często TUI czyta płytki od nowa.
- `familiar board note NAZWA "NOTATKA"` / `--clear`: twoja notatka o płytce, w `boards.toml`, nigdy w logu.
- `familiar board list` mówi, które programy używają portu (`in use by picocom`), i pokazuje notatkę.
- `group` polecenia: `familiar run` i TUI pokazują polecenia w ich grupach.
- `familiar profile path NAZWA KATALOG` / `--clear`: katalog w `[paths]` profilu; `familiar profile show` je
  wypisuje.
- Przykład `examples/zephyr-samples`: polecenia `talk` i `long` (bez płytki, bez builda) i grupy.

### Zmienione

- JSON: wiersze `familiar run --list` mają `group`, `board` i `paths` (gdzie jest każda ścieżka, które miejsce ją
  podaje, czy istnieje); wiersze `familiar board list` mają `in_use` i `note`; `familiar profile show` ma `paths`.
  Pola, które były, zostają bez zmian.

### Zgodność

- familiar 0.0.1 odrzuca `boards.toml` z notatką i konfigurację projektu z `group`: to dla niego nieznane klucze.
  Profil z `[paths]` działa w obu.

### Znane ograniczenia

- TUI jeszcze nie robi, w wierszu poleceń: `board rename`, `board identify`, dodanie płytki, która się nie
  przedstawia, `output`, `script`, `config check`, `doctor` oraz `--save`, `--duration`, `--yes` i argumenty po
  `--` przy uruchomieniu.
- TUI jest częściowo sprawdzone na prawdziwych płytkach: dwie XIAO ESP32-C6 naraz ([sprawdzone płytki](tested-boards.pl.md)).

## v0.0.1 — 2026-12-09

Pierwsze wydanie: interfejs wiersza poleceń (CLI) ze wszystkimi podstawowymi funkcjami. Wydane razem z Imp Nexus
`nexus/v0.1.1`.

| Co | Wersja |
|---|---|
| ImpFamiliar | 0.0.1 |
| Format konfiguracji | `v1` (`[familiar] format = "v1"`) |
| Python | 3.12 lub nowszy |
| System | Linux |
| Sprawdzone płytki | [lista](tested-boards.pl.md) |

### Dodane

- Profile: jeden zestaw konfiguracji na projekt, wybierany przez `--profile`, `FAMILIAR_PROFILE`, katalog projektu
  albo domyślnie; log każdego profilu, bez sekretów i, bez `--debug`, bez identyfikatorów.
- Pliki konfiguracji w TOML z numerem formatu, sprawdzane z plikiem i linią; `familiar config check`.
- Zaufanie do konfiguracji projektu (SHA-256 dla profilu): jej polecenia ruszają dopiero po „tak” albo z `--yes`.
- `familiar run`: polecenia projektu z wariantami, krokami, wartościami w argumentach, bez powłoki, chyba że o nią
  poprosisz, z argumentami po `--`, `--dry-run`, `--save` (każda linia z czasem), `--duration`.
- Ścieżki (`[paths]`): buildy, skrypty, logi i każdy inny katalog, z projektu, profilu albo `--path`.
- Buildy: `output` i `needs`, `familiar run POLECENIE --list` / `--built`, `familiar output list` i
  `familiar output remove`, które usuwa tylko katalogi wewnątrz workdir albo katalogu buildów.
- `familiar script list` i `familiar script run`: skrypty projektu.
- Płytki: typy płytek, twoja kolekcja (po numerze seryjnym USB albo z pytaniem), role w profilu,
  `familiar board list`, `add`, `rename`, `remove`, `role`, `types`, `identify`; wybór płytki po nazwie, roli albo
  porcie.
- Polecenia na płytce: `{port}`, `{board}`, `{role}`; akcja przerywająca pracę płytki mówi, co się stanie, pyta i
  trafia do logu jako akcja użytkownika; port zajęty przez inny program jest odrzucany.
- `familiar board monitor`: dowolna płytka, tylko odczyt, bez restartu; `--reset` restartuje ją celowo, po „tak”.
- `familiar doctor`: Python, konfiguracja, zaufanie, programy, ścieżki, dostęp do portów i płytki; niczego nie
  zmienia i nie uruchamia żadnego programu.
- Kody wyjścia, które się nie zmieniają, i `--json` dla wyników (listy, sprawdzenia, próby `--dry-run`).

### Znane ograniczenia

- Tylko Linux.
- Python 3.11 nie jest jeszcze sprawdzony: dopóki nie będzie, minimum to 3.12 (w Imp Lab `familiar/v0.0.1`
  podawał 3.11).
- Tylko CLI; TUI przyjdzie w kolejnej wersji.
- Płytki sprawdzone na prawdziwym sprzęcie: [lista sprawdzonych płytek](tested-boards.pl.md). XIAO ESP32-C6 jest
  częściowo sprawdzona: rzadkie ścieżki (`flash-erase`, `board identify`, port zajęty przez inny program, płytka
  odłączona w trakcie monitora, `doctor` bez dostępu do portu) nie są jeszcze sprawdzone na płytce.
