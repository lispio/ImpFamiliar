# ImpFamiliar — lista zmian

*[English version](../CHANGELOG.md)*

Ważne zmiany ImpFamiliar, od najnowszych. Każdy nagłówek to dokładnie tag git wydania, `vX.Y.Z`;
`Unreleased` to to, co jest zrobione dla następnego.
`v0.0.1` to ten sam kod co `familiar/v0.0.1` w repo Imp Lab, gdzie jest historia jego zmian.

Kategorie: Dodane, Zmienione, Poprawione, Usunięte, Bezpieczeństwo, Zgodność, Znane ograniczenia.

## v0.1.0 — 2026-12-31

Archiwum buildów, z tagami, wgrywaniem zachowanego buildu i uruchomieniami pipeline'ów; zmiana i usunięcie polecenia
albo pipeline'u, w wierszu poleceń i w TUI; rola i narzędzia polecenia, programator wariantu; panel i okno Builds w TUI
i zapamiętany schemat kolorów. Opisane w [pierwszych krokach](getting-started.pl.md).

### Dodane

- **Zmiana i usunięcie polecenia albo pipeline'u:** `familiar command edit NAZWA` (`--group`, `--about`,
  `--interrupts`, `--role`, `-- POLECENIE`; `""` usuwa wartość), `command remove`, `pipeline edit NAZWA --step ...`,
  `pipeline remove`. Zmieniają się tylko jego linie, komentarze pozostałych zostają; najpierw linie, które się
  zmienią, potem pytanie (`--yes`, `--dry-run`). Pipeline, który uruchamia to, co znika, to ostrzeżenie. W TUI:
  `e` i `Delete` w panelach Commands i Pipelines, Edit i Remove w ich szczegółach i w menu Project.
- **Rola polecenia:** `role = "nrf5340"` w poleceniu, `familiar command create --role ROLA`, pole Role w New
  command w TUI: na płytce z inną rolą jest ostrzeżenie i pytanie, tak jak przy roli wariantu, która ma
  pierwszeństwo. Biorą ją też krok pipeline'u bez `role` i build w archiwum.
- **Narzędzia płytki i polecenia, programator wariantu:** `tools = ["west", "jlink"]` w poleceniu z `board = true`,
  `programmer = "stlink"` w wariancie, `familiar board tools NAZWA NARZĘDZIE...` i `board add --tools`. Płytka bez
  narzędzi polecenia albo wariant wgrywany żadnym z nich to ostrzeżenie i pytanie, nigdy odmowa; mówią o tym też
  `run --list` i `pipeline run --dry-run`. W TUI to, co nie pasuje do podświetlonej płytki, jest wyszarzone z powodem,
  nigdy ukryte; Tools w szczegółach płytki i w dodawaniu płytki.
- **TUI zapamiętuje schemat kolorów:** ten wybrany przez Theme w palecie (`Ctrl+P`) jest tym, z którym startuje
  następnym razem, `[tui] theme`. Paleta i schematy pochodzą z Textual.
- **Archiwum buildów:** polecenie z `archive_flash` (pliki do wgrania) albo `archive_info` (pliki, które mówią, jak
  build powstał) zachowuje każdy build, bez względu na wynik: kopie, `build.log` i `build.json`, w
  `~/.local/share/familiar/archive/`; w `current` ostatnie 25 z każdej roli i wariantu. `familiar archive info`
  (katalogi i ich rozmiar), `familiar archive list` (buildy); `familiar config path archive KATALOG` / `--clear`.
  Polecenie `build` w `examples/zephyr-boards` zachowuje swoje buildy.
- **Wgranie zachowanego buildu:** `familiar archive flash ID|latest POLECENIE [WARIANT]`, z płytką, `--save`,
  `--dry-run` i `--yes` jak w `familiar run`. `{file}` w krokach polecenia z `needs`: plik z `needs`, a przy
  `archive flash` jego kopia w archiwum. Build, który nie skończył się ok, albo kopia, której SHA-256 nie jest tym
  zachowanym, to ostrzeżenie, a decydujesz ty. Każdy build ma ID, które się nie zmienia,
  `nrf52840-2026-12-28T14-02-11`: nazwę swojego katalogu, pokazywaną przez `archive list` razem z jego tagiem; historia
  płytki ma ID wgranego buildu. `archive info` pokazuje polecenia, które wgrywają z archiwum, i miejsce, w którym
  zapisane jest każde polecenie i katalog (`familiar.toml:94`). `examples/zephyr-boards`: `flash-esp-file`,
  `flash-jlink-file`, `flash-stlink-file`, które wgrywają bez west, z kluczem `device` w każdym wariancie
  i `[paths] openocd`.
- **Build zachowany na stałe:** `familiar archive add ID...` kopiuje buildy z current do archiwum, a każdy plik jest
  sprawdzany, zanim kopia dostanie swoją nazwę; `familiar archive remove ID... [--archived]` usuwa z current albo
  z archiwum, po pytaniu, z ostrzeżeniem przy buildzie, który znika na zawsze. `familiar archive list --archived`;
  listy mówią, czy druga część ma kopię. `archive info` pokazuje też archiwum; `archive flash ID` bierze build
  z archiwum, gdy w current go nie ma; przy buildzie, który wypada z current ponad limit, familiar mówi, że jest
  w archiwum, gdy jest.
- **Tagi:** build ma tag tylko wtedy, gdy mu go nadasz: `familiar run … --tag v0.1.0` albo później
  `familiar archive tag ID TAG` (`""` usuwa tag), w każdej kopii buildu. Tag, którego git by nie przyjął, to
  ostrzeżenie; znak sterujący jest odrzucany. `--tag` w `archive list`, `archive add` i `archive flash latest`
  (najnowszy z tym tagiem, w current albo w archiwum). `[archive] keep = ["v?.?.?"]` w konfiguracji projektu:
  udane buildy z tymi tagami trafiają do archiwum same; `archive info` pokazuje wzorce.
- **Uruchomienia pipeline'ów w archiwum:** każde uruchomienie jest zachowywane z `run.json` (kroki i jak skończył się
  każdy z nich), buildami z jego kroków i logiem każdego innego kroku, w `pipelines/<pipeline>/run.NAZWA-CZAS/` obok
  `builds/`; current trzyma ostatnie 25 uruchomień każdego pipeline'u. `familiar pipeline run --tag TAG`
  (uruchomienie i jego buildy) i `--auto-archive` (kopia do archiwum na końcu, bez względu na wynik).
  `familiar archive list --runs`; `archive add`, `remove` i `info` przyjmują uruchomienia; `archive list`, `flash`
  i `tag` znajdują buildy z uruchomień; `pipeline history` pokazuje ID uruchomienia.
- **Miejsce archiwum:** `familiar archive info` podaje wolne miejsce na dysku archiwum (`free` w JSON); kopia do
  archiwum większa niż ono to ostrzeżenie, a decydujesz ty.
- **Build zachowany dla płytki:** `familiar run POLECENIE WARIANT --for PŁYTKA` zachowuje build polecenia, które nie
  działa na żadnej płytce, dla płytki z twojej kolekcji; rola buildu, której płytka nie ma, to ostrzeżenie, a
  `--dry-run` podaje płytkę (`for`). Historia płytki ma buildy zachowane dla niej (`built`) i te zachowane przez
  uruchomienie na niej (`kept`); `familiar board history` je pokazuje: `build xiao for the board, kept ID`.

W TUI:

- Panel Builds pod Boards, z buildami z current: All, Single (poza pipeline'ami) i Pipelines (z ich uruchomień),
  `B` albo kliknięcie w tytuł; Single i Pipelines pokazują te dla zaznaczonej płytki z twojej kolekcji.
- Okno Builds (`b`, menu Project): buildy i uruchomienia z current i z archiwum, każde w swojej karcie, z
  wyszukiwaniem i samymi nieudanymi; Enter pokazuje, co zawiera, i koniec jego logu. Linia pod wyszukiwaniem mówi,
  ile zajmują current i archiwum, ile każde ma buildów i uruchomień, i ile wolnego miejsca jest na dysku.
- W panelu i w oknie: Spacja zaznacza, `a` kopiuje do archiwum, `Delete` usuwa (w current najpierw Copy to the
  archive, gdy kopii tam nie ma), `t` zmienia tag buildu, `f` wgrywa go na zaznaczoną płytkę.
- `r` na poleceniu, które zachowuje swój build, przy zaznaczonej płytce z twojej kolekcji, zachowuje go dla tej
  płytki, jak `--for`.
- `R` na poleceniu, które zachowuje swój build, ma pole tag; `R` na pipeline'ie: tag uruchomienia i auto-archive.
- Menu View, Outputs in tabs, or in Main: nowe wyjście w karcie dla każdego polecenia i wariantu, a ty zostajesz
  tam, gdzie jesteś (`[tui] outputs`).
- Builds, historia i biblioteka we własnej karcie: pole tab (zawsze otwieraj w nowej karcie) na górze ich okna
  (`[tui] views_in_tab`); `x` albo Esc zamyka kartę.

### Zmienione

- Kroki pipeline'u piszą przez potok, do logu uruchomienia: niektóre programy tracą kolory, a program, który o coś
  pyta, nie dostaje odpowiedzi.
- `q` w TUI pyta też, gdy otwarty jest kafel albo widok w karcie: to, co pokazują, znika po zamknięciu familiar.
- `R` na pipeline'ie w TUI otwiera jego opcje, a nie tylko komunikat.
- JSON, nowe pola: `role` (`run --list`), `kept` (`pipeline history`), `tag` i `auto_archive`
  (`pipeline run --dry-run`), `for` (`run --dry-run`), `kept` i zdarzenie `built` (`board history`). Dotychczasowe
  pola zostają bez zmian.

### Poprawione

- Pole tego, co robi polecenie, znów jest widoczne w oknach New command i Edit the command w TUI, a Tab do niego
  dochodzi. Od v0.0.4 było ukryte, więc nie dało się tam wpisać, co robi polecenie.
- Build dla roli na płytce bez roli: familiar mówi o tym przed pytaniem („The build hello_world is for sample, this
  board has no role.”). Wcześniej pytał tylko o to, co robi polecenie, bez tej linii.

### Zgodność

- familiar 0.0.4 odrzuca polecenie z `archive_flash`, `archive_info`, `role` albo `tools` lub z `{file}`,
  `familiar.toml` z `[archive]`, konfigurację użytkownika z `[archive]` albo z `theme`, `outputs` lub `views_in_tab`
  w `[tui]` oraz `boards.toml` z narzędziami płytki. Pliki z 0.0.4 działają bez zmian, z jednym wyjątkiem: ścieżka
  w `[paths]` nie może się już nazywać `file`.
- familiar 0.0.4 bierze `programmer` w wariancie za jeszcze jedną jego wartość i nic nie mówi o narzędziach.

### Znane ograniczenia

- Tylko w wierszu poleceń: `board identify` płytki, która jest już w kolekcji, `--baud`, `--json` i `--yes`.
- We własnej karcie tylko Builds, historia i biblioteka; pozostałe okna otwierają się nad panelami.
- Nowa nazwa polecenia albo pipeline'u oraz polecenie z kilkoma krokami albo z powłoką: w pliku, ręcznie.
- Niesprawdzone na prawdziwym sprzęcie: przejściówka USB-UART połączona z płytką i płytka z układem USB-UART bez numeru
  seryjnego (np. CH340).

## v0.0.4 — 2026-12-21

Pipeline'y, karta projektu, biblioteka, historie i monitor, który czeka na swoją płytkę; płytki innych producentów, z
kilkoma portami albo bez portu; polecenia dodawane bez pisania w pliku; TUI robi teraz prawie wszystko, co wiersz
poleceń. Opisane w [pierwszych krokach](getting-started.pl.md).

### Dodane

- **Płytki z kilkoma portami, z dwoma kablami albo bez portu szeregowego:** każda to jedna płytka.
  `familiar board port` (port monitora, twoje nazwy portów), `board link` i `board unlink` (drugi kabel, przejściówka
  USB-UART), `--port 04` albo `--port logs`; `monitor_port` i `serial_port` w typie płytki.
- **`{probe}` w poleceniu:** numer seryjny USB płytki, dzięki któremu J-Link i ST-LINK trafiają we właściwą z kilku.
  familiar pokazuje `{probe}`, a nie numer.
- **`familiar command create NAZWA -- POLECENIE`:** nowe polecenie na końcu `familiar.toml`; reszta zostaje bez zmian.
- Przykład `examples/zephyr-boards`: pięć płytek trzech producentów w jednym projekcie ([sprawdzone
  płytki](tested-boards.pl.md)).
- Ostrzeżenie przed poleceniem, które nie mówi, na której płytce działa, gdy podłączona jest też inna płytka tego samego
  producenta USB.
- **Pipeline'y:** polecenia, skrypty i monitor jedno po drugim, pod jedną nazwą, w osobnym pliku (`pipelines.toml`,
  wskazany w `[project]`). `familiar pipeline list`, `pipeline run NAZWA` (pyta raz, przed pierwszym krokiem),
  `pipeline create NAZWA --step KROK`, `pipeline history`. Krok działa na każdej podłączonej płytce ze swoją rolą;
  `parallel`, `delay`, `duration`, `{saved}` i pipeline uruchamiany przez inny.
- **`familiar config init [KATALOG]`:** nowy `familiar.toml` z jednym działającym poleceniem i przykładami reszty. Plik,
  który już jest, nigdy nie jest zmieniany.
- **Karta projektu:** `familiar project [URZĄDZENIE]`, `--notes`; `name`, `help` i `notes` w `[project]`, `[[docs]]`,
  `[[devices]]` z częściami i rysunkami połączeń.
- **Biblioteka:** `familiar library [NAZWA]`: twoje płytki i moduły ze wszystkich twoich projektów i to, gdzie są
  używane.
- **Historia płytek:** `familiar board history [NAZWA]`; `familiar board list` pokazuje ostatnie uruchomienie na każdej
  płytce.
- **Monitor czeka na swoją płytkę:** `familiar board monitor --reconnect [CZAS]`; `[monitor] reconnect` w konfiguracji
  użytkownika to najdłuższe czekanie. Przerwa jest oznaczona w zapisanym pliku.
- Kilka katalogów skryptów: każda ścieżka o nazwie zaczynającej się od `scripts_`; `familiar script run KATALOG/NAZWA`.
- Własne katalogi na zapisane wyjścia i historie: `[save] folder` i `[history] folder` w konfiguracji użytkownika;
  `familiar config path save|history KATALOG` / `--clear`.
- Dokumentacja jako strona, z opisem kodu (dodatek `[docs]`), po angielsku.
- Przykład `examples/zephyr-samples`: karta projektu, notatki i pipeline.

W TUI:

- Nowy pasek na górze: jedno menu (`F2`), karty i stan: profil, projekt, liczba podłączonych płytek i działających
  akcji.
- Panele Scripts i Pipelines (`c`), obok Commands; New pipeline w menu Project.
- Uruchomienia i monitory z opcjami (`R`, `o`): argumenty po `--`, `--save`, `--duration`, restart na początku.
- Kafle w kartach: `0` do `9` pokazują kartę, `t` przenosi kafel, `z` go powiększa, `X` zamyka zakończone. Pipeline ma
  swoją kartę.
- Projekt, biblioteka, historie (`h`), usuwanie wyników, ścieżki, sprawdzenie konfiguracji, doctor; Create a
  configuration, Create a profile; Rename w szczegółach płytki.
- New command: polecenie wklejone tak, jak działa w terminalu, w menu Project i w szczegółach płytki.
- Porty płytki jako wiersze (`▸`, strzałki w prawo i w lewo); Ports i Link with a board w szczegółach płytki.
- Dodanie płytki, która się nie przedstawia, z jej identyfikatorem; Read id odczytuje go po twoim „tak”.

### Zmienione

- **Nie ma już klawisza `v` w TUI:** wyjście jest zawsze w kaflach.
- Inna akcja na płytce nie zatrzymuje już jej monitora w TUI: monitor oddaje port i po niej działa dalej. Monitor w
  innym terminalu jest nadal zatrzymywany, po twoim „tak”.
- Programy uruchamiane przez TUI nie dostają wejścia: skrypt, który o coś pyta, uruchom w terminalu.
- Po starcie TUI aktywny jest panel Commands.
- `familiar config check` pokazuje plik pipeline'ów oraz katalogi `save` i `history`; `familiar config trust` pyta też o
  plik pipeline'ów.
- Płytka z kilkoma portami to jeden wpis w `board list` (także z `--json`), a nie osobny dla każdego portu. Gdy żaden z
  nich nie jest ustawiony dla monitora, familiar pyta który.
- Panel Boards ma inne kolumny: nazwa, rola, port, ostatnie uruchomienie, notatka, typ.
- JSON, nowe pola: `ports`, `links`, `main_connected`, `last_run` i `last_used` (`board list`), `monitor_port` i
  `serial_port` (`board types`), `args` (`run --list`), `folder` i `path` (`script list`),
  `pipelines_config`, `pipelines_trusted` i `user_paths` (`config check`), `pipelines_file` (`config trust`).
  Dotychczasowe pola zostają bez zmian.

### Poprawione

- Zatrzymanie (`s`, Ctrl+C, `--duration`) kończy też programy uruchomione przez program (`west` uruchamia `esptool`).
  Wcześniej działały dalej i trzymały port płytki.
- Program, którego nie da się uruchomić (brak prawa wykonania, skrypt bez `#!`), daje komunikat, a nie traceback.
- Przy uszkodzonym pliku zaufania familiar pyta od nowa, zamiast pokazać traceback.
- `board rename` i `board remove` niczego nie zmieniają, gdy plik któregoś profilu jest uszkodzony. Wcześniej płytka
  miała nową nazwę, a część jej ról starą.
- Emoji w opisie roli albo w ścieżce nie psuje już pliku profilu.
- Dwa zapisy tego samego polecenia w jednej sekundzie: drugi dostaje `-2` na końcu nazwy zamiast błędu.
- W TUI: uszkodzony plik profilu już go nie kończy; podwójne kliknięcie w oknie nie robi już niczego dwa razy ani nie
  kończy TUI błędem; tekst w `[ ]` (notatka, argument) jest pokazywany tak, jak jest; rzadki błąd przy zamykaniu.

### Zgodność

- familiar 0.0.3 odrzuca `familiar.toml` z nowymi kluczami `[project]` (`name`, `help`, `notes`, `pipelines`), z
  `[[docs]]` albo `[[devices]]` oraz konfigurację użytkownika z `[save] folder`, `[history]` albo `[monitor]`. Pliki z
  0.0.3 działają bez zmian, z jednym wyjątkiem: ścieżka w `[paths]` nie może się już nazywać `probe`.
- familiar 0.0.3 odrzuca też polecenie z `{probe}`, typ płytki z `monitor_port` albo `serial_port` oraz `boards.toml`, w
  którym ustawiono port albo połączono urządzenie.

### Znane ograniczenia

- Tylko w wierszu poleceń: `board identify` płytki, która jest już w kolekcji, `--baud`, `--json` i `--yes`.
- `familiar command create` i `familiar pipeline create` tylko dodają; to, co już jest w pliku, zmienia się ręcznie.
- Niesprawdzone na prawdziwym sprzęcie: przejściówka USB-UART połączona z płytką i płytka z układem USB-UART bez numeru
  seryjnego (np. CH340).
- `familiar --version` tego wydania wypisuje `familiar 0.0.3`.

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
- TUI jest częściowo sprawdzone na prawdziwych płytkach: dwie XIAO ESP32-C6 naraz ([sprawdzone
  płytki](tested-boards.pl.md)).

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
