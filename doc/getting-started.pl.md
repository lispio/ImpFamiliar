# ImpFamiliar — pierwsze kroki

*[English version](getting-started.md)*

Ten przewodnik opisuje ImpFamiliar w obecnym stanie: wiersz poleceń (CLI) i TUI, okno nad tymi samymi
funkcjami; profile, pliki konfiguracji, polecenia i skrypty projektu, płytki i log każdego profilu. Rośnie z
każdym nowym poleceniem.

## Spis treści

1. [Szybki start](#1-szybki-start)
2. [Instalacja](#2-instalacja)
3. [Jak działa jedno uruchomienie](#3-jak-działa-jedno-uruchomienie)
4. [Opcje globalne](#4-opcje-globalne)
5. [Polecenia](#5-polecenia)
6. [Profile](#6-profile)
7. [Pliki konfiguracji](#7-pliki-konfiguracji)
8. [Uruchamianie poleceń](#8-uruchamianie-poleceń)
9. [Płytki](#9-płytki)
10. [TUI](#10-tui)
11. [Log profilu](#11-log-profilu)
12. [Kody wyjścia i wynik w JSON](#12-kody-wyjścia-i-wynik-w-json)
13. [Typowe problemy](#13-typowe-problemy)
14. [Testy](#14-testy)
15. [Strona z dokumentacją](#15-strona-z-dokumentacją)

## 1. Szybki start

Linux, Python 3.12+, w środowisku wirtualnym:

```sh
git clone https://github.com/lispio/ImpFamiliar
pip install -e "ImpFamiliar[tui]"
familiar config check
```

Pierwsze uruchomienie tworzy profil `default` i pokazuje, których plików używa:

```text
profile:        default (chosen by default)
profile file:   /home/ty/.config/familiar/profiles/default.toml
user config:    none, defaults used
mode:           cli (a bare familiar opens it)
project config: none found (familiar.toml here or above, or --config FILE)
save folder:    /home/ty/.local/share/familiar (from default)
history folder: /home/ty/.local/share/familiar (from default)
configuration OK
```

**1. Profil dla projektu**, wybierany sam, gdy pracujesz w jego katalogu:

```sh
familiar profile create lab --project ~/src/moj-projekt
cd ~/src/moj-projekt
```

**2. Konfiguracja projektu**, plik `familiar.toml` w jego katalogu. Gdy projekt już ją ma, pomiń ten krok: familiar
nigdy jej nie nadpisuje.

```sh
familiar config init
#  created: /home/ty/src/moj-projekt/familiar.toml
#  it has one command: familiar run hello
#  the rest are examples: open the file and read on
```

**3. Pierwsze polecenie:**

```sh
familiar run                 # lista poleceń
familiar run hello --dry-run # co zostałoby uruchomione
familiar run hello           # za pierwszym razem: pokazuje polecenia i pyta, czy ufasz plikowi
```

**4. Twoje własne polecenia.** W `familiar.toml` usuń `#` przed przykładem albo napisz własne polecenie:

```toml
[[commands]]
name = "test"
help = "run the tests"
run = ["make", "test"]
```

Po każdej zmianie pliku familiar znowu pyta, czy mu ufasz. Wszystkie klucze:
[uruchamianie poleceń](#8-uruchamianie-poleceń).

**5. To samo w oknie**, myszą albo klawiaturą ([TUI](#10-tui)):

```sh
familiar tui
```

## 2. Instalacja

- **Python 3.12+** (konfigurację czyta `tomllib`, część Pythona od 3.11).
- **Jeden pakiet:** `pyserial` (porty szeregowe; instaluje się razem z familiar).
- **Tylko dla TUI:** dodatek `[tui]`, który instaluje [Textual](https://textual.textualize.io/) (MIT) i to, czego
  potrzebuje: `rich`, `Pygments`, `markdown-it-py`, `mdit-py-plugins`, `linkify-it-py`, `mdurl`, `platformdirs`,
  `typing_extensions`. Wiersz poleceń działa bez niego.
- **Środowisko wirtualne.** Na Ubuntu 24.04 system odrzuca `pip` poza środowiskiem wirtualnym. W workspace'ie Zephyra
  użyj jego środowiska (np. `~/src/.venv`), w którym jest też `west`.

```sh
git clone https://github.com/lispio/ImpFamiliar
pip install -e "ImpFamiliar[dev]"        # [dev]: także pytest i pytest-cov do testów
pip install -e "ImpFamiliar[dev,tui]"    # [tui]: także TUI
```

`-e` (tryb edycji): zmiany w kodzie działają od razu, bez ponownej instalacji. Polecenie `familiar` jest dostępne,
gdy środowisko jest aktywne (`source ~/src/.venv/bin/activate`), albo jako `~/src/.venv/bin/familiar`. Działa też
`python -m familiar`.

Tylko do używania familiar, bez pracy nad jego kodem: `pipx install git+https://github.com/lispio/ImpFamiliar@v0.1.0`
(pipx tworzy własne środowisko); dla TUI potem `pipx inject imp-familiar "textual>=8.2,<9"`.

## 3. Jak działa jedno uruchomienie

Każde uruchomienie `familiar`:

1. czyta konfigurację użytkownika `~/.config/familiar/config.toml`, jeśli istnieje;
2. tworzy profil `default`, jeśli go jeszcze nie ma;
3. wybiera profil ([profile](#6-profile));
4. znajduje i sprawdza konfigurację projektu ([pliki konfiguracji](#7-pliki-konfiguracji));
5. otwiera log profilu ([log](#11-log-profilu)) i wykonuje polecenie.

Samo `familiar`, bez polecenia, pokazuje pomoc albo otwiera TUI, gdy konfiguracja użytkownika mówi
`[familiar] mode = "tui"` ([pliki konfiguracji](#7-pliki-konfiguracji)).

Każdy plik konfiguracji, którego używa uruchomienie, jest sprawdzany przed wykonaniem polecenia. Błąd w którymkolwiek
zatrzymuje uruchomienie z kodem 3 ([kody wyjścia](#12-kody-wyjścia-i-wynik-w-json)).

## 4. Opcje globalne

Podaje się je **przed** poleceniem: `familiar --profile lab config check`, a nie
`familiar config check --profile lab`.

| Opcja | Co robi |
|---|---|
| `--help`, `-h` | Pomoc. Także po poleceniu albo grupie: `familiar profile --help`, `familiar profile create -h`. |
| `--version` | Wypisuje `familiar 0.1.0`. |
| `--profile NAZWA` | Używa tego profilu tylko w tym uruchomieniu. Profil musi istnieć. |
| `--config PLIK` | Plik konfiguracji projektu w tym uruchomieniu, o dowolnej nazwie. Musi istnieć i być poprawną konfiguracją. |
| `--path NAZWA=KATALOG` | Ścieżka tylko w tym uruchomieniu, ważniejsza od projektu i profilu, np. `--path logs=/media/card` ([ścieżki](#ścieżki)). `KATALOG` względem bieżącego katalogu. Można podać kilka razy. |
| `--json` | Wypisuje wynik jako JSON zamiast tekstu ([JSON](#12-kody-wyjścia-i-wynik-w-json)). |
| `--debug` | Zapisuje do logu także identyfikatory: ścieżki, numery seryjne i adresy MAC. Wypisuje ostrzeżenie. Takiego logu nie udostępniaj publicznie bez przejrzenia. |

## 5. Polecenia

### `familiar tui`, `familiar cli`

`familiar tui` otwiera TUI ([TUI](#10-tui)); wymaga dodatku `[tui]`. Z `[familiar] mode = "tui"` otwiera je też
samo `familiar`, a `familiar cli` pokazuje pomoc wiersza poleceń. Podane polecenie, np. `familiar board list`,
zawsze działa w wierszu poleceń.

### `familiar profile list`

Wypisuje profile. `*` oznacza profil tego uruchomienia; przy profilu z katalogiem projektu widać ten katalog.

```text
* default
  lab  (project: /home/ty/src/moj-projekt)
```

### `familiar profile create NAZWA [--project KATALOG] [--project-config PLIK]`

Tworzy profil.

| Parametr | Znaczenie |
|---|---|
| `NAZWA` | Nazwa: tylko litery, cyfry, `-` i `_`. Nie może już istnieć. |
| `--project KATALOG` | Katalog projektu. W nim i w każdym katalogu poniżej ten profil wybiera się sam. Katalog musi istnieć. |
| `--project-config PLIK` | Plik konfiguracji projektu, używany w każdym uruchomieniu z tym profilem, niezależnie od bieżącego katalogu. Bez tej opcji familiar szuka `familiar.toml` w bieżącym katalogu i w katalogach wyżej ([który plik](#konfiguracja-projektu)). Jest sprawdzany przy tworzeniu profilu. |

Ścieżki są zapisywane jako bezwzględne. Plik profilu może czytać tylko jego właściciel.

### `familiar profile show [NAZWA]`

Pokazuje jeden profil: jego plik, katalog projektu i plik konfiguracji oraz katalogi z jego `[paths]`. Bez
`NAZWA`: profil tego uruchomienia.

### `familiar profile path NAZWA [KATALOG] [--clear]`

Wpisuje katalog do `[paths]` profilu tego uruchomienia, ważniejszy od katalogu z projektu ([ścieżki](#ścieżki)),
np. twoje własne skrypty:

```sh
familiar profile path scripts ~/dev/skrypty
#  profile default: scripts = /home/ty/dev/skrypty
familiar profile path scripts --clear
#  profile default has no path scripts
```

Katalog musi istnieć; jest zapisywany jako ścieżka bezwzględna. Nazwa podlega zasadom [ścieżek](#ścieżki). Log
dostaje nazwę (`profile path set: scripts`), katalog tylko z `--debug`. W TUI: Settings → Paths.

### `familiar config check`

Sprawdza każdy plik konfiguracji, którego używa uruchomienie, i pokazuje, które to pliki, czy ufasz plikom projektu
([zaufanie](#zaufanie)), i każdy katalog razem z tym, skąd się wziął ([ścieżki](#ścieżki)):

```text
profile:        lab (chosen by project folder)
profile file:   /home/ty/.config/familiar/profiles/lab.toml
user config:    none, defaults used
mode:           cli (a bare familiar opens it)
project config: /home/ty/src/moj-projekt/familiar.toml
trusted:        yes
path builds:   /home/ty/src/moj-projekt/build (from default)
path scripts:  /home/ty/src/moj-projekt/scripts (from project)
path logs:     /media/card (from --path)
save folder:    /home/ty/.local/share/familiar (from default)
history folder: /home/ty/.local/share/familiar (from default)
configuration OK
```

Kod 0: wszystkie poprawne. W TUI: Settings → Check the configuration.

### `familiar config path save|history|archive [KATALOG] [--clear]`

Gdzie trafiają wyjścia zapisane bez nazwy pliku (`save`), gdzie są historie płytek i pipeline'ów (`history`) albo
gdzie są zachowane buildy (`archive`, [archiwum](#zachowane-buildy-archiwum)). Dotyczy każdego profilu, więc jest
trzymane w konfiguracji użytkownika
([config.toml](#konfiguracja-użytkownika-configfamiliarconfigtoml)):

```sh
familiar config path save ~/logs/familiar
#  save folder: /home/ty/logs/familiar (from user config), for every profile
familiar config path save --clear
#  save folder: /home/ty/.local/share/familiar (from default), for every profile
```

- Katalog musi istnieć. Zmiana działa od następnego uruchomienia.
- Zmienia się tylko jedna linia `config.toml`; reszta, także twoje komentarze, zostaje. Linia zapisana w nietypowy
  sposób zostaje bez zmian: familiar mówi, co wpisać tam ręcznie.
- Żaden plik nie jest przenoszony. Po zmianie `history` dotychczasowa historia zostaje w starym katalogu i nie jest już
  pokazywana; familiar mówi, które to pliki. Żeby ją kontynuować, przenieś je do nowego katalogu.

W TUI: Settings → Paths; TUI używa nowego katalogu od razu.

### `familiar config init [KATALOG]`

Tworzy nowy `familiar.toml` w `KATALOG` (bez niego: w bieżącym katalogu). Ma jedno działające polecenie, `hello`, i
zakomentowane przykłady reszty: polecenia z wariantami, płytki, urządzenia, pipeline'y.

- Plik, który już jest, nigdy nie jest zmieniany: `... is there already: nothing was changed` (kod 2).
- Gdy profil ma własny `config`, dalej używa tamtego pliku, a nie nowego. familiar ostrzega i pokazuje polecenie, które
  tworzy profil dla nowego ([który plik](#konfiguracja-projektu)).

W TUI: Project → Create a configuration.

### `familiar config trust [--yes]`

Pokazuje każde polecenie konfiguracji projektu i pyta, czy ufasz plikowi ([zaufanie](#zaufanie)); potem to samo dla
pliku [pipeline'ów](#pipeliney), jeśli jest. `--yes`: ufa bez pytania, dla skryptów.

### `familiar doctor`

Sprawdza, czy środowisko profilu jest gotowe do pracy, i mówi, czego brakuje i jak to naprawić. Tylko czyta:
niczego nie instaluje, niczego nie zmienia i nie uruchamia żadnego programu, więc nie wymaga zaufania.

| Sprawdzenie | Co |
|---|---|
| Python | Wersja Pythona i to, czy jest zainstalowany `pyserial`. |
| Konfiguracja | Pliki tego uruchomienia (jak `familiar config check`) i to, czy ufasz konfiguracji projektu ([zaufanie](#zaufanie)). |
| Programy | Pierwszy argument każdego kroku poleceń oraz `read_id` i `reset` typów płytek: w `PATH` albo, dla ścieżki, plik wykonywalny. Polecenia z `shell = true` nie są sprawdzane: z napisu powłoki nie da się uczciwie wyciągnąć programów. |
| Ścieżki | Każda ścieżka projektu ([ścieżki](#ścieżki)) istnieje i jest katalogiem. |
| Porty | Podłączone porty szeregowe dają się czytać i zapisywać; jeśli nie, do której grupy dołączyć (np. `dialout`). |
| Płytki | Podłączone porty bez typu płytki, płytki z kolekcji z nieznanym typem i, gdy projekt wymienia role, podłączone płytki bez roli. |

```text
ok       python 3.12.3, pyserial 3.5
warning  familiar.toml is not trusted: its commands ask first; read its commands and trust it: familiar config trust
problem  program not found in PATH: codechecker (used by command 'analyze'); install it, or activate the virtual environment it is in
info     path builds: /home/ty/src/build does not exist yet (the first build makes it)
warning  path scripts: /home/ty/src/moj-projekt/scripts does not exist: familiar script does not work; make it, or give another folder for scripts (the profile, or --path)
ok       serial ports: 1 accessible
3 to look at: 1 problem(s), 2 warning(s)
```

- **ok**: w porządku; **info**: nic do zrobienia; **warning**: warto poprawić, praca idzie dalej (np. brak
  katalogu skryptów: skrypty są opcjonalne); **problem**: coś na pewno nie zadziała.
- Kod 1, gdy jest choć jeden problem; same ostrzeżenia dają 0.
- Błędny plik konfiguracji zatrzymuje uruchomienie przed doctorem, jak przy każdym poleceniu (kod 3, z plikiem i
  linią); błędny plik typów płytek albo kolekcji to problem na liście.
- Do logu trafia tylko podsumowanie (`doctor: 1 problem(s), 2 warning(s)`); z `--debug` także każdy komunikat.

### `familiar project [URZĄDZENIE]`, `familiar project --notes`

Karta projektu: czym jest, jego urządzenia i części, dokumenty i notatki ([karta](#karta-projektu)). Tylko czyta.

| Polecenie | Co pokazuje |
|---|---|
| `project` | Całą kartę: nazwę, katalogi, liczbę poleceń i wariantów, urządzenia w grupach, części i urządzenia, w których są, dokumenty. |
| `project URZĄDZENIE` | Jedno urządzenie: jego płytkę, części, dokument i rysunek połączeń. |
| `project --notes` | Notatki projektu, pierwsze 100 linii. |

W TUI: Project → Show the project.

### `familiar library [NAZWA]`

Twoje płytki i moduły ze wszystkich twoich projektów oraz to, gdzie każde z nich jest używane
([biblioteka](#biblioteka)). `NAZWA`: jedna płytka albo jeden moduł. Tylko czyta. W TUI: menu Library.

### `familiar run [POLECENIE] [WARIANT] [opcje]`

Uruchamia polecenie z konfiguracji projektu ([uruchamianie poleceń](#8-uruchamianie-poleceń)). Bez `POLECENIE`:
lista poleceń, w ich grupach, jeśli je mają ([grupy](#grupy)).

| Parametr | Znaczenie |
|---|---|
| `POLECENIE` | Polecenie, po jego `name` w konfiguracji projektu. |
| `WARIANT` | Wariant, dla polecenia, które go wymaga, np. `familiar run build nexus-web`. Przy poleceniu z `needs` można go pominąć, gdy gotowy jest jeden wariant; gdy kilka, familiar pyta ([buildy](#buildy-i-inne-wyniki)). |
| `--list` | Lista poleceń; z `POLECENIE`: lista jego wariantów, a dla polecenia z `output` także to, które są zbudowane (czas, rozmiar). Wariant, którego buildu polecenie nie wgrywa, mówi dlaczego: `(stlink: not with west, jlink)` ([narzędzia](#które-polecenia-pasują-do-płytki-narzędzia)). W JSON: `tools` polecenia, `programmer` i `fits` wariantu. |
| `--built` | Tylko zbudowane warianty `POLECENIE`, np. `familiar run build --built`. |
| `--dry-run` | Pokazuje kroki z wstawionymi wartościami i katalog, w którym ruszą; nic nie uruchamia. |
| `--tag TAG` | Tag buildu, dla polecenia, które go zachowuje ([tagi](#tagi)), np. `--tag v0.1.0`; bez niego build nie ma tagu. |
| `--for PŁYTKA` | Dla polecenia, które zachowuje swój build i nie działa na żadnej płytce: płytka z twojej kolekcji, dla której jest build. Trafia do historii płytki i do panelu Builds w TUI; rola buildu, której płytka nie ma, to ostrzeżenie. |
| `--save [PLIK]` | Zapisuje też wyjście, każdą linię z czasem komputera ([zapisywanie](#zapisywanie-wyjścia)). |
| `--duration CZAS` | Zatrzymuje polecenie po tym czasie: `30s`, `15m`, `2h`, `2d`. |
| `--board NAZWA`, `--role ROLA [--extra]`, `--port PORT` | Dla polecenia, które działa na płytce: która płytka ([wybór płytki](#wybór-płytki)). |
| `--yes` | Odpowiada „tak” bez pytania, dla skryptów: ufa nowej albo zmienionej konfiguracji i akceptuje to, co polecenie zrobi z płytką. |
| `-- ARGUMENTY` | Na samym końcu: argumenty dla polecenia z `args = true`, np. `familiar run check-card -- /media/card` ([argumenty](#argumenty-po---)). |

Opcje z wartością podaje się po `POLECENIE` i `WARIANT`: `familiar run monitor --save`, a nie
`familiar run --save monitor` (tam `monitor` byłby nazwą pliku).

### `familiar command create NAZWA [opcje] -- POLECENIE`

Dodaje polecenie na końcu konfiguracji projektu; to, co już w niej jest, zostaje bez zmian
([dodawanie polecenia](#dodawanie-polecenia)).

| Opcja | Co robi |
|---|---|
| `--group GRUPA` | Grupa, w której polecenie jest na liście. |
| `--about OPIS` | Jedna linia do listy poleceń. |
| `--interrupts TEKST` | Dla polecenia, które zatrzymuje to, co działa na płytce, np. wgrywania: co się z nią stanie; pokazywane, z pytaniem, przed każdym uruchomieniem. |
| `--role ROLA` | Rola płytki, dla której jest polecenie: na płytce z inną rolą przed uruchomieniem jest ostrzeżenie i pytanie ([inna rola](#polecenia-na-płytce)). Projekt z `[[roles]]` przyjmuje tylko jedną z nich. |
| `--dry-run` | Sprawdza i pokazuje, co zostałoby zapisane; niczego nie zapisuje. |

### `familiar command edit NAZWA [opcje] [-- POLECENIE]`, `familiar command remove NAZWA`

Zmienia polecenie w konfiguracji projektu albo je z niej usuwa ([zmiana polecenia](#zmiana-albo-usunięcie-polecenia)).

| Opcja | Co robi |
|---|---|
| `--group GRUPA`, `--about OPIS`, `--interrupts TEKST`, `--role ROLA` | Tak jak w `command create`: zastępuje to, co jest zapisane; `""` to usuwa. |
| `-- POLECENIE` | To, co polecenie uruchamia, tak jak w terminalu; tylko dla polecenia z jednym `run`, bez powłoki. |
| `--dry-run` | Sprawdza i pokazuje linie, które by się zmieniły; niczego nie zapisuje. |
| `--yes` | Zapisuje bez pytania (dla skryptów). |

`command remove` też przyjmuje `--dry-run` i `--yes`.

### `familiar script list`, `familiar script run NAZWA [opcje] [-- ARGUMENTY]`

Skrypty projektu, w katalogach ścieżek `scripts` i `scripts_...` ([skrypty](#skrypty)).

| Polecenie | Co robi |
|---|---|
| `script list` | Skrypty, każdy z pierwszą linią swojego opisu; przy kilku katalogach pod nazwą każdego. |
| `script run NAZWA [-- ARGUMENTY]` | Uruchamia jeden skrypt z tymi argumentami, np. `familiar script run check-card -- /media/card`. `NAZWA`: nazwa pliku albo nazwa bez rozszerzenia (`check-card` dla `check-card.py`); `KATALOG/NAZWA`, gdy mają ją dwa katalogi. |

`script run` przyjmuje `--dry-run`, `--save [PLIK]` i `--duration CZAS`, jak `familiar run`.

### `familiar pipeline ...`

Pipeline'y projektu: jego polecenia, skrypty i monitor, jedno po drugim, pod jedną nazwą
([pipeline'y](#pipeliney)).

| Polecenie | Co robi |
|---|---|
| `pipeline list` | Pipeline'y: co robi każdy, jego kroki i jak się ostatnio skończył. |
| `pipeline run NAZWA [--tag TAG] [--auto-archive] [--dry-run] [--yes]` | Uruchamia kroki jeden po drugim, do pierwszego, który się nie uda. Pyta raz, przed pierwszym krokiem. Każde uruchomienie jest zachowywane w archiwum ([uruchomienia pipeline'ów](#uruchomienia-pipelineów-w-archiwum)); `--tag`: tag uruchomienia i jego buildów; `--auto-archive`: uruchomienie jest kopiowane do archiwum na jego końcu. `--dry-run`: pokazuje, co ruszy i na których płytkach, nic nie uruchamia; kod 1, gdy pipeline by nie ruszył. |
| `pipeline create NAZWA --step KROK ... [--about OPIS] [--dry-run] [--yes]` | Dopisuje pipeline do pliku pipeline'ów. `--step`, raz na każdy krok: krok zapisany tak jak w pliku, w pojedynczych cudzysłowach. `--dry-run`: sprawdza go i pokazuje, co zostałoby zapisane. |
| `pipeline edit NAZWA [--step KROK ...] [--about OPIS] [--dry-run] [--yes]` | Zmienia pipeline: `--step`, raz na każdy krok, zastępuje wszystkie jego kroki; `--about ""` usuwa to, co robi. Pokazuje linie, które się zmienią, i pyta; reszta pliku zostaje bez zmian. |
| `pipeline remove NAZWA [--dry-run] [--yes]` | Usuwa pipeline z pliku, po pytaniu; inny pipeline, który go uruchamia, to ostrzeżenie. Jego historia i uruchomienia w archiwum zostają. |
| `pipeline history [NAZWA] [--last N] [--all]` | Kiedy działały pipeline'y tego projektu i jak się skończyły, od najnowszych. `--last N`: ile wpisów (domyślnie 20). `--all`: ze wszystkich projektów. |

### `familiar output list [POLECENIE]`, `familiar output remove ...`

Katalogi tworzone przez polecenia projektu, np. buildy ([buildy](#buildy-i-inne-wyniki)).

| Polecenie | Co robi |
|---|---|
| `output list [POLECENIE]` | Istniejące wyniki: polecenie, wariant, katalog, rozmiar, czas ostatniej zmiany. |
| `output remove POLECENIE WARIANT...` | Usuwa wyniki tych wariantów, np. `familiar output remove build nexus-web il-th1`. |
| `output remove POLECENIE [--all]` | Wszystkie wyniki polecenia (`--all` jest potrzebne, gdy ma warianty). |
| `output remove --all` | Wyniki wszystkich poleceń. |

`output remove` pokazuje, co zostanie usunięte, i najpierw pyta; `--yes` dla skryptów, `--dry-run` pokazuje i nic
nie usuwa.

### `familiar archive info`, `list`, `add`, `remove`, `tag`, `flash`

Buildy zachowane przez polecenia z `archive_flash` albo `archive_info` oraz uruchomienia pipeline'ów
([archiwum](#zachowane-buildy-archiwum), [uruchomienia pipeline'ów](#uruchomienia-pipelineów-w-archiwum)).

| Polecenie | Co robi |
|---|---|
| `archive info` | Katalog archiwum i skąd się wziął, wolne miejsce na jego dysku (w GiB; w JSON `free`, w bajtach), katalogi projektu, current i archiwum z ich rozmiarem, limit current, polecenia, które zachowują swoje buildy, z ich plikami, polecenia, które wgrywają z archiwum, wzorce `[archive] keep`; każde polecenie, wzorce, a katalog ustawiony przez ciebie też, z plikiem i linią, w której jest zapisany (`familiar.toml:94`); buildy w current i w archiwum według roli i wariantu oraz uruchomienia każdego pipeline'u. |
| `archive list [--archived] [--tag TAG] [--runs]` | Buildy w current albo w archiwum według roli i wariantu, od najnowszego: ID, polecenie, wynik, tag, rozmiar, to, czy druga część ma kopię, i uruchomienie przy buildzie z uruchomienia; `--tag`: tylko buildy z tym tagiem; `--runs`: uruchomienia pipeline'ów, według pipeline'u. |
| `archive add ID...\|--tag TAG [--dry-run] [--yes]` | Kopiuje buildy albo uruchomienia z current do archiwum, gdzie zostają, dopóki ich nie usuniesz ([build zachowany na stałe](#build-zachowany-na-stałe)); `--tag`: każdy build i każde uruchomienie z current z tym tagiem; `--dry-run`: pokazuje, co by skopiował, niczego nie kopiuje; `--yes`: „tak” na ostrzeżenie o kopii w current, która nie jest zachowanym plikiem. |
| `archive remove ID... [--archived] [--dry-run] [--yes]` | Usuwa buildy albo uruchomienia z current albo z archiwum; kopia w drugiej części zostaje. Najpierw pyta; `--yes`: bez pytania, ostrzeżenia i tak są pokazywane; `--dry-run`: pokazuje, co by usunął, niczego nie usuwa. |
| `archive tag ID TAG [--dry-run]` | Nadaje buildowi tag albo z `""` go usuwa; dostaje go każda kopia buildu ([tagi](#tagi)). `--dry-run`: pokazuje zmianę, niczego nie zmienia. |
| `archive flash ID\|latest POLECENIE [WARIANT] [--tag TAG] [opcje]` | Wgrywa build z current albo z archiwum poleceniem, które ma `needs` i `{file}` ([wgranie zachowanego buildu](#wgranie-zachowanego-buildu)); `WARIANT`: tylko build tego wariantu, potrzebny, gdy pasuje kilka; `latest --tag`: najnowszy z tym tagiem, w current albo w archiwum. Opcje jak w `familiar run`: płytka (`--board`, `--role`, `--extra`, `--port`), `--save`, `--duration`, `--dry-run` (także build i jego plik), `--yes` (także na ostrzeżenia buildu). |

### `familiar board ...`

Płytki: podłączone porty, twoja kolekcja, typy płytek i role ([płytki](#9-płytki)).

| Polecenie | Co robi |
|---|---|
| `board list [--all]` | Podłączone płytki: nazwa, typ, rola i narzędzia albo podpowiedź, jak dodać nieznaną; programy, które używają portu (`in use by picocom`), ostatnie polecenie na płytce (`last run: ...`) i twoja notatka. Płytka z kilkoma portami ma linię dla każdego z nich. `--all`: także płytki z kolekcji, które nie są podłączone. |
| `board types` | Typy płytek, skąd pochodzi każdy (`user` albo `project`) i jak odczytać identyfikator. |
| `board add NAZWA [--port PORT] [--type TYP] [--id ID] [--tools NARZĘDZIE]...` | Dodaje płytkę do kolekcji. Bez `--port`: jedyna nieznana płytka, która się przedstawia. Bez `--type`: typ pasujący do jej identyfikatorów USB. `--id`: dla płytki, która się nie przedstawia. Dla płytki bez portu szeregowego `PORT` to jej miejsce z listy, np. `usb:3-6.2`. `--tools`: narzędzie, którym płytkę się wgrywa i debuguje, osobno dla każdego ([narzędzia](#które-polecenia-pasują-do-płytki-narzędzia)). |
| `board rename NAZWA NOWA` | Nowa nazwa; role płytki we wszystkich profilach idą za nią. |
| `board remove NAZWA [--yes]` | Usuwa płytkę z kolekcji razem z jej rolami we wszystkich profilach. Najpierw pyta. |
| `board role NAZWA ROLA`, `board role NAZWA --clear` | Ustawia albo usuwa rolę płytki w profilu tego uruchomienia. Płytka z rolami dodatkowymi zachowuje rolę: najpierw trzeba usunąć dodatkowe. |
| `board role NAZWA --add-extra ROLA`, `board role NAZWA --remove-extra ROLA` | Nadaje płytce rolę dodatkową albo ją zabiera ([role](#role)). Płytka musi najpierw mieć rolę. |
| `board note NAZWA "NOTATKA"`, `board note NAZWA --clear` | Zapisuje albo usuwa twoją krótką notatkę o płytce z kolekcji ([notatki](#notatki)). |
| `board tools NAZWA NARZĘDZIE...`, `board tools NAZWA --clear` | Narzędzia, którymi wgrywa się i debuguje płytkę z kolekcji, np. `west jlink`; zastępują te, które ma. `--clear`: żadnych, więc pasuje do niej każde polecenie ([narzędzia](#które-polecenia-pasują-do-płytki-narzędzia)). |
| `board port PŁYTKA PORT [--monitor] [--name NAZWA]`, `board port PŁYTKA PORT --clear` | Dla płytki z kilkoma portami: który otwiera monitor i twoja nazwa portu; `PORT` to jego numer, np. `04` albo `usb/00` ([kilka portów](#kilka-portów-dwa-kable-brak-portu)). |
| `board link PŁYTKA PORT --name NAZWA` | Łączy z płytką inne urządzenie USB: jej drugi kabel albo przejściówkę USB-UART. Jego porty stają się portami płytki. |
| `board unlink PŁYTKA NAZWA` | Odłącza takie urządzenie od płytki, razem z tym, co było ustawione dla jego portów. |
| `board history [NAZWA] [--last N] [--this-project]` | Co robiono z płytką albo ze wszystkimi, od najnowszych ([historia](#historia-płytek)). `--last N`: ile wpisów (domyślnie 20). `--this-project`: tylko to, co robiono w projekcie tego uruchomienia. |
| `board monitor [--board NAZWA \| --role ROLA [--extra] \| --port PORT] [--baud N] [--save [PLIK]] [--duration CZAS] [--reconnect [CZAS]] [--reset] [--yes]` | Pokazuje, co płytka wypisuje na swój port szeregowy ([monitor](#monitor)). `--reconnect`: gdy płytka zniknie, czeka na nią i działa dalej. Nigdy nie restartuje płytki, chyba że podasz `--reset`: **z `--reset` płytka się restartuje** (po twoim „tak”). |
| `board identify PORT [--type TYP] [--yes]` | Uruchamia `read_id` typu płytki, żeby odczytać identyfikator. **Przerywa pracę płytki:** najpierw mówi, co się stanie, i pyta. |

### `familiar role ...`

Role, które może mieć płytka: role projektu i twoje własne, w profilu ([role](#role)).

| Polecenie | Co robi |
|---|---|
| `role list` | Każda rola: co znaczy, gdzie jest zdefiniowana (projekt albo profil) i płytki, które mają ją jako swoją rolę albo jako rolę dodatkową. Rola, którą ma płytka, ale nikt jej nie zdefiniował, dostaje ostrzeżenie. |
| `role add NAZWA ["OPIS"]` | Definiuje rolę w profilu tego uruchomienia, z tym, co znaczy (opcjonalnie, jedna linia, najwyżej 200 znaków). |
| `role help NAZWA ["OPIS"]` | Zmienia, co znaczy rola profilu; bez `OPIS`: bez opisu. |
| `role remove NAZWA` | Usuwa rolę profilu; nie wtedy, gdy ma ją jakaś płytka. |

Role projektu zmienia się w jego pliku, nie tymi poleceniami.

## 6. Profile

Profil to jeden zestaw konfiguracji dla jednego projektu: np. `implab` dla projektu publicznego i `prywatny-x` dla
prywatnego, każdy z własnymi ustawieniami i własnym logiem. Profile to pliki `~/.config/familiar/profiles/<nazwa>.toml`:

```toml
[familiar]
format = "v1"

[profile]
project = "/home/ty/src/moj-projekt"           # opcjonalnie
config = "/home/ty/konf/moj-projekt.toml"      # opcjonalnie

[paths]                                        # opcjonalnie: twoje ścieżki, ważniejsze od projektu
builds = "/mnt/ssd/moj-projekt-buildy"
logs = "/home/ty/kopie-karty"

[defined_roles]                                # twoje własne role, z tym, co znaczą: familiar role add
node = "a weaker board, for tests"

[roles]                                        # rola każdej płytki: familiar board role
nexus-desk = "nexus"
xiao-2 = "node"

[extra_roles]                                  # role dodatkowe: familiar board role NAZWA --add-extra ROLA
xiao-2 = ["nexus"]
```

familiar sam zapisuje ten plik (`profile create`, `profile path`, `board role`, `board rename`, `board remove`,
`role add`, `role help`, `role remove` i TUI): zmiany wprowadzone ręcznie zostają, komentarze nie.

**Którego profilu używa uruchomienie**, w tej kolejności:

1. `--profile NAZWA`;
2. zmienna środowiskowa `FAMILIAR_PROFILE` (dla jednego terminala: `export FAMILIAR_PROFILE=lab`);
3. profil, którego katalog `project` zawiera bieżący katalog; jeśli kilka, to najgłębszy;
4. `default_profile` w `~/.config/familiar/config.toml`;
5. `default`.

Profil jest wybierany przy każdym uruchomieniu, nigdy przełączany dla całego systemu, więc kilka profili może
działać naraz, np. po jednym w każdym terminalu. Switch profile w TUI zmienia profil tylko tego okna
([TUI](#10-tui)).

**Nazwy:** tylko litery, cyfry, `-` i `_`. Nazwa jest częścią nazw plików (profilu, jego logu), więc inne znaki są
odrzucane.

## 7. Pliki konfiguracji

### Który plik jest do czego

Trzy pliki, między którymi wybierasz, i jedno pytanie: **dla kogo to jest?**

| Plik | Co mówi | Dla kogo |
|---|---|---|
| `~/.config/familiar/config.toml` | Jak familiar działa na tym komputerze, w każdym projekcie: np. katalog zapisanych wyjść, domyślne TUI. | Dla ciebie |
| `~/.config/familiar/profiles/<nazwa>.toml`, czyli profil | Jak pracujesz z jednym projektem na tym komputerze: role twoich płytek, twoje własne katalogi. | Dla ciebie, w jednym projekcie |
| `familiar.toml` w projekcie | Co projekt potrafi: polecenia, warianty, typy płytek, role, jakie są. Taki sam dla każdego, trzymany w repozytorium. | Dla wszystkich w projekcie |

Obok nich:

| Plik | Co w nim jest | Kto go pisze |
|---|---|---|
| `pipelines.toml` w projekcie | Pipeline'y: polecenia jedno po drugim. Wskazuje go `familiar.toml`: `pipelines = "pipelines.toml"` w `[project]`. | Projekt |
| `~/.config/familiar/boards.toml` | Twoje płytki: nazwa, typ, identyfikator, notatka, narzędzia. Jedna lista dla wszystkich projektów. | familiar |
| `~/.config/familiar/board-types.toml` | Po czym rozpoznać twoje płytki ([typy płytek](#typy-płytek)). | Ty |
| `~/.config/familiar/trust/<profil>.json` | Którym plikom pozwalasz uruchamiać ich polecenia ([zaufanie](#zaufanie)). | familiar, po twoim „tak” |

Jak się łączą, przy dwóch projektach:

```text
~/.config/familiar/  (twoje)                     projekty  (w swoich repozytoriach)

config.toml         jeden dla wszystkich projektów
boards.toml         jeden dla wszystkich projektów
board-types.toml    jeden dla wszystkich projektów

profiles/weather.toml  ----------------------->  ~/src/weather/familiar.toml
profiles/garden.toml   ----------------------->  ~/src/garden/familiar.toml
```

### Przykład: jedna osoba, dwa projekty

Ta sama płytka, `desk`, jest stacją w jednym projekcie, a pompą w drugim. Wszystkie pliki:

`~/.config/familiar/config.toml`, pisany ręcznie:

```toml
[familiar]
format = "v1"
default_profile = "weather"     # używany poza katalogami obu projektów

[save]
folder = "~/logs/familiar"      # zapisane wyjścia każdego projektu, każdy profil we własnym katalogu
```

`~/.config/familiar/boards.toml`, zapisany przez `familiar board add desk`:

```toml
[familiar]
format = "v1"

[[boards]]
name = "desk"
type = "esp32c6-usb"
id = "AA:BB:CC:00:00:01"
```

`~/.config/familiar/board-types.toml`, pisany ręcznie:

```toml
[familiar]
format = "v1"

[[types]]
name = "esp32c6-usb"
vid = "303a"
pid = "1001"
id = "usb-serial"
reset = "rts"
```

`~/src/weather/familiar.toml`, w repozytorium pierwszego projektu:

```toml
[familiar]
format = "v1"

[project]
name = "Weather"

[paths]
builds = "build"

[[roles]]
name = "station"
help = "measures outside"

[[commands]]
name = "build"
run = ["make", "OUT={builds}"]
```

`~/src/garden/familiar.toml`, w repozytorium drugiego:

```toml
[familiar]
format = "v1"

[project]
name = "Garden"

[[roles]]
name = "pump"
help = "waters the plants"

[[commands]]
name = "build"
run = ["make", "OUT={builds}"]
```

`~/.config/familiar/profiles/weather.toml`, zapisany przez `familiar profile create weather --project ~/src/weather`, a
potem `familiar profile path builds /mnt/ssd/weather-builds` i `familiar board role desk station`:

```toml
[familiar]
format = "v1"

[profile]
project = "/home/ty/src/weather"

[paths]
builds = "/mnt/ssd/weather-builds"

[roles]
desk = "station"
```

`~/.config/familiar/profiles/garden.toml`, zrobiony tak samo, bez własnej ścieżki:

```toml
[familiar]
format = "v1"

[profile]
project = "/home/ty/src/garden"

[roles]
desk = "pump"
```

Co z tego wynika:

| Gdzie jesteś | Profil | Rola `desk` | `{builds}` |
|---|---|---|---|
| `~/src/weather` | `weather` | `station` | `/mnt/ssd/weather-builds`, z profilu |
| `~/src/garden` | `garden` | `pump` | `/home/ty/src/garden/build`, domyślnie |
| twój katalog domowy | `weather`, przez `default_profile` | `station` | brak: nie ma tam konfiguracji projektu ([dlaczego](#konfiguracja-projektu)) |

### Chcę zmienić…

| Co | Gdzie | Jak |
|---|---|---|
| Samo `familiar` ma otwierać TUI | `config.toml`, `[familiar] mode` | ręcznie |
| Katalog zapisanych wyjść, historii albo archiwum | `config.toml`, `[save] folder`, `[history] folder`, `[archive] folder` | `familiar config path save KATALOG`, `config path history KATALOG`, `config path archive KATALOG`; w TUI Settings, Paths |
| Rolę płytki | profil, `[roles]` | `familiar board role NAZWA ROLA`; w TUI Set role |
| Mój własny katalog na buildy, skrypty, … | profil, `[paths]` | `familiar profile path builds KATALOG`; w TUI Settings, Paths |
| Katalog tylko na to uruchomienie | nic nie jest zapisywane | `familiar --path builds=KATALOG run ...` |
| Rolę, której używam tylko ja | profil, `[defined_roles]` | `familiar role add NAZWA`; w TUI Roles, Add a role |
| Dodać polecenie dla wszystkich | `familiar.toml` projektu | `familiar command create NAZWA -- POLECENIE`; w TUI Project, New command; ręcznie |
| Rolę albo katalog dla wszystkich, polecenie, które już jest | `familiar.toml` projektu | ręcznie |
| Nowy typ płytki | `board-types.toml`; `familiar.toml`, gdy takie płytki mają wszyscy w projekcie | ręcznie |
| Nazwę albo notatkę płytki, port jej monitora, połączone z nią urządzenia | `boards.toml` | `familiar board rename`, `board note`, `board port`, `board link`; w TUI szczegóły płytki |
| Narzędzia płytki | `boards.toml` | `familiar board tools`; w TUI Tools w szczegółach płytki |

Po ręcznej zmianie: `familiar config check`.

### Czego nie zmieniać ręcznie

| Plik | Zostaw | Dlaczego |
|---|---|---|
| `trust/<profil>.json` | cały | Wpis tutaj omija pytanie przed uruchomieniem poleceń. Użyj `familiar config trust`. |
| `boards.toml` | `name` | Role w profilach i historia znają płytkę po nazwie. Użyj `familiar board rename`. |
| `boards.toml` | `id` | Płytka przestałaby być rozpoznawana. |
| profil | nic nie jest zabronione, ale znikną twoje komentarze | familiar przy następnej zmianie zapisuje cały plik od nowa. Polecenia są bezpieczniejsze. |
| `familiar.toml` wspólnego projektu | twoje własne katalogi, role twoich płytek | Byłyby tam dla wszystkich. Wpisz je w swoim profilu. |
| każdy plik | `format` | Mówi, w jakiej wersji formatu jest plik; nie zmienia samego pliku. |

Często mylone:

- Rola płytki jest w **profilu**, a nie w `boards.toml`: tam byłaby taka sama w każdym projekcie.
- Katalog zapisanych wyjść jest w **`config.toml`**, a nie w profilu.
- `project` w profilu mówi, w którym katalogu ten profil jest wybierany. Nie wskazuje pliku konfiguracji: od tego jest
  `config` ([niżej](#konfiguracja-projektu)).

### Konfiguracja projektu

To, co definiuje projekt: jego polecenia i ich warianty ([uruchamianie poleceń](#8-uruchamianie-poleceń)), typy płytek
i role jego płytek ([płytki](#9-płytki)). familiar bierze pierwsze z tych:

1. `--config PLIK`;
2. `config` w profilu;
3. najbliższy `familiar.toml` w bieżącym katalogu albo w katalogu wyżej (tak jak git szuka `.git`).

Bez żadnego z nich uruchomienie działa bez konfiguracji projektu. `familiar config check` pokazuje, który plik jest
używany.

**Gdy profil ma `config`, bieżący katalog nie ma znaczenia.** Profil daje wszędzie ten sam projekt, także w `/tmp`
i także w katalogu innego projektu z własnym `familiar.toml`:

```sh
familiar profile create samples --project-config ~/src/samples/familiar.toml
cd ~/src/garden
familiar --profile samples config check
#  project config: /home/ty/src/samples/familiar.toml
```

Profil z `config` jest więc dla projektu, który ma być pod ręką wszędzie. Do pracy w katalogu projektu wystarczy samo
`--project`: tam profil jest wybierany i tam jest znajdowany plik.

### Karta projektu

Czym jest projekt, dla kogoś, kto otwiera go pierwszy raz albo po roku: `familiar project`, w TUI Project → Show the
project. Wszystko jest opcjonalne i trzymane w `familiar.toml`:

```toml
[project]
name = "Weather"                        # domyślnie: nazwa katalogu
help = "a hub and the sensors that report to it"
notes = "doc/notes.txt"                 # krótki plik tekstowy

[paths]
wiring = "{project}/doc/wiring"         # gdzie są rysunki połączeń

[[docs]]
name = "Hardware"
link = "doc/hardware.md"                # plik projektu albo adres: https://...

[[devices]]
name = "hub"
help = "collects what the sensors send"
group = "indoor"                        # sekcja, w której jest pokazywane
board = "Seeed XIAO ESP32-C6"           # model, jako tekst
parts = ["SD card reader", "AHT10 sensor"]
docs = "doc/hardware.md#hub"            # jak link w [[docs]]
wiring = "hub.txt"                      # rysunek, plik tekstowy w katalogu wiring
```

```sh
familiar project hub
#  device  hub
#  help    collects what the sensors send
#  group   indoor
#  board   Seeed XIAO ESP32-C6
#  docs    doc/hardware.md#hub
#
#  parts:
#    SD card reader
#    AHT10 sensor
#
#  wiring (hub.txt):
#
#  XIAO D4 ---- SDA  AHT10
#       D5 ---- SCL
```

- **Urządzenie to rodzaj urządzenia**, a nie każda jego sztuka: sztuki to twoje płytki, w twojej kolekcji
  ([płytki](#9-płytki)). `board` to tekst do przeczytania, a nie typ płytki.
- **Lista części** powstaje z urządzeń sama: każda część i urządzenia, w których jest. `AHT10` i `aht10` to jedna część.
- **Notatki** są na to, czego często się szuka: jak wgrać program, który przycisk przytrzymać. Pokazywane jest pierwsze
  100 linii, więc reszta należy do dokumentacji.
- **To wszystko trafia do repozytorium**, więc bez haseł, PIN-ów i nazw sieci: w notatkach też.
- Pliki są w katalogu projektu. familiar tylko je pokazuje: nie otwiera żadnego linku i niczego z nich nie uruchamia,
  więc zmiana w nich nie powoduje ponownego pytania o zaufanie. Brakujący plik to ostrzeżenie.
- Katalog `wiring` projektu musi być wewnątrz projektu. Gdzie indziej możesz go mieć tylko ty: w `[paths]` swojego
  profilu albo przez `--path`.

### Od czego zaczyna się każdy plik

Każdy plik konfiguracji to TOML i zaczyna się od:

```toml
[familiar]
format = "v1"
```

- `format` to `v` i liczba całkowita, teraz `"v1"`; numer zmienia się tylko wtedy, gdy stare pliki przestają
  działać.
- Plik bez tego jest odrzucany: `not a familiar configuration`. Dzięki temu inny plik TOML, np. `pyproject.toml`,
  nigdy nie zostanie przez pomyłkę wzięty za konfigurację.
- Format nowszy, niż zna ta wersja familiar, jest odrzucany: plik zostaje bez zmian, trzeba zaktualizować familiar.
- Nieznana tabela albo klucz albo wartość złego typu to błąd z plikiem i linią, np.
  `config.toml:4: unknown key 'max_kb' in [log] (allowed: backups, max_kib)`.

### Konfiguracja użytkownika: `~/.config/familiar/config.toml`

Opcjonalna; bez niej używane są wartości domyślne.

| Klucz | Domyślnie | Znaczenie |
|---|---|---|
| `[familiar] default_profile` | — | Profil używany, gdy nic innego go nie wybiera ([profile](#6-profile)). |
| `[familiar] mode` | `"cli"` | Co otwiera samo `familiar`: `"cli"` (pomoc wiersza poleceń) albo `"tui"` ([TUI](#10-tui)). |
| `[log] max_kib` | `1024` | Rozmiar logu profilu w KiB, po którym następuje rotacja. Co najmniej 1. |
| `[log] backups` | `3` | Ile logów po rotacji jest przechowywanych (`.1`, `.2`, …). |
| `[save] folder` | `~/.local/share/familiar` | Gdzie trafiają zapisane wyjścia, w katalogu dla każdego profilu ([zapisywanie](#zapisywanie-wyjścia)). Pełna ścieżka albo zaczynająca się od `~`. |
| `[save] warn_after` | `"24h"` | Zapis (`--save`), który może trwać dłużej, dostaje ostrzeżenie ([zapisywanie](#zapisywanie-wyjścia)). Czas, np. `12h` albo `2d`, albo `"off"`. |
| `[history] folder` | `~/.local/share/familiar` | Gdzie są historie płytek i pipeline'ów. Pełna ścieżka albo zaczynająca się od `~`. |
| `[archive] folder` | `~/.local/share/familiar/archive` | Gdzie są zachowane buildy ([archiwum](#zachowane-buildy-archiwum)). Pełna ścieżka albo zaczynająca się od `~`; katalog musi istnieć. |
| `[monitor] reconnect` | bez limitu | Jak długo monitor czeka na płytkę, która zniknęła: czas, np. `10s` albo `5m`. W TUI czeka każdy monitor; w wierszu poleceń tylko z `--reconnect`. |
| `[tui] boards_refresh` | `"2s"` | Jak często TUI samo czyta płytki od nowa: czas co najmniej `1s`, np. `5s` albo `1m`. |
| `[tui] outputs` | `"main"` | Gdzie otwiera się nowe wyjście: `"main"`, kafel w Main, albo `"tabs"`, karta dla każdego polecenia i wariantu. Ustawia je TUI: View → Outputs in tabs, or in Main. |
| `[tui] views_in_tab` | `[]` | Widoki, które otwierają się we własnej karcie: `"builds"`, `"history"`, `"library"`. Ustawia je TUI: pole tab, czyli zawsze otwieraj w nowej karcie ([buildy w TUI](#buildy-w-tui)). |
| `[tui] theme` | domyślny schemat Textual | Schemat kolorów, z którym startuje TUI, np. `"nord"`. Schematy pochodzą z Textual, biblioteki, z której zrobione jest TUI; TUI ustawia klucz przy zamknięciu, gdy wybierzesz schemat poleceniem Theme w palecie (`Ctrl+P`, [klawisze](#klawisze)). Domyślny schemat usuwa klucz; nazwa, której ten Textual nie ma, daje powiadomienie i używany jest domyślny. |

### Gdzie są pliki

| Co | Gdzie |
|---|---|
| Konfiguracja użytkownika, profile | `$XDG_CONFIG_HOME/familiar/` (domyślnie `~/.config/familiar/`) |
| Typy płytek, kolekcja płytek | `$XDG_CONFIG_HOME/familiar/board-types.toml`, `boards.toml` |
| Zaufanie | `$XDG_CONFIG_HOME/familiar/trust/<profil>.json` |
| Logi, lista ostatnio używanych skryptów | `$XDG_STATE_HOME/familiar/` (domyślnie `~/.local/state/familiar/`) |
| Zapisane wyjście | `<profil>/` w `[save] folder` albo w `$XDG_DATA_HOME/familiar/` (domyślnie `~/.local/share/familiar/`) |
| Historie płytek i pipeline'ów | `board-history.jsonl`, `pipeline-history.jsonl` w `[history] folder` albo w `$XDG_DATA_HOME/familiar/` |
| Archiwum buildów | `[archive] folder` albo `$XDG_DATA_HOME/familiar/archive/` |

Katalogi tworzone przez familiar są dostępne tylko dla właściciela (`700`); pliki profili, kolekcja płytek, pliki
zaufania, logi, historie, zapisane wyjście i archiwum także (`600`).

### Kilka osób, inny komputer

**Kilka osób w jednym projekcie** ma wspólne tylko to, co jest w jego repozytorium: `familiar.toml` i `pipelines.toml`,
gdy projekt go ma. Dlatego w tych plikach ścieżki pisze się względem projektu i tam trafiają typy płytek i role, których
potrzebują wszyscy. Typ o tej samej nazwie w twoim `board-types.toml` to błąd: usuń jeden z nich.

Każda osoba robi potem raz:

```sh
git clone <adres projektu> ~/src/weather
familiar profile create weather --project ~/src/weather
cd ~/src/weather
familiar config check                 # które pliki są używane
familiar board add moja-plytka        # podłączona płytka trafia do kolekcji
familiar board role moja-plytka station   # jej rola w tym projekcie
familiar run build                    # pokazuje polecenia pliku i pyta, czy mu ufasz
```

**Ta sama osoba, inny komputer.** Projekty są w swoich repozytoriach. Z `~/.config/familiar/` skopiuj `config.toml`,
`boards.toml`, `board-types.toml` i katalog `profiles/`, te, które są, do tego samego katalogu na nowym komputerze.
Potem:

1. Popraw pełne ścieżki, jeśli katalogi są gdzie indziej: `project`, `config` i `[paths]` w każdym profilu,
   `[save] folder` i `[history] folder` w `config.toml`.
2. `familiar config check` w każdym projekcie, potem `familiar doctor`: czego brakuje na tym komputerze.

Co pominąć i na co uważać:

- **Nie kopiuj `trust/`.** Na nowym komputerze familiar pyta od nowa, raz o każdy plik.
- `boards.toml` zawiera identyfikatory twoich płytek: kopiuj go prywatnie, nigdy nie wkładaj do repozytorium.
- Logi, zapisane wyjścia i historie tylko wtedy, gdy ich potrzebujesz ([gdzie są](#gdzie-są-pliki)).

## 8. Uruchamianie poleceń

Polecenia projektu to wpisy `[[commands]]` w jego konfiguracji:

```toml
[familiar]
format = "v1"

[project]
workdir = ".."        # gdzie ruszają polecenia, względem tego pliku; domyślnie: katalog tego pliku

[paths]               # katalogi, których używają polecenia, względem workdir
builds = "build"      # gdzie trafiają buildy; domyślnie: "build"
scripts = "{project}/scripts"

[[variants.app]]      # zestaw wariantów o nazwie app
name = "small"        # nazwa, którą podajesz familiar run
help = "the small application"
path = "app/small"    # dowolne inne klucze: napisy dla poleceń, tu {app.path}

[[variants.app]]
name = "big"
path = "app/big"

[[commands]]
name = "build"
help = "build an application"
variant = "app"       # polecenie wymaga wariantu z zestawu app
output = "{builds}/{app.name}"    # katalog, który tworzy
run = ["west", "build", "-d", "{builds}/{app.name}", "{project}/{app.path}"]

[[commands]]
name = "test"
help = "all the tests"
low_priority = true   # najniższy priorytet CPU (nice 19): komputer zostaje używalny
steps = [
    ["west", "twister", "-j", "{cpus_half}", "-T", "{project}/tests"],
    ["python3", "{scripts}/check.py"],
]

[[commands]]
name = "lines"
help = "count the lines of the logs"
shell = true
run = "cat {workdir}/logs/*.log | wc -l"
```

`familiar run build big` uruchamia `west build -d /home/ty/src/build/big /home/ty/src/lab/app/big` w katalogu
`workdir` (`/home/ty/src`).

| Klucz polecenia | Znaczenie |
|---|---|
| `name` | Nazwa dla `familiar run`: litery, cyfry, `-` i `_`. Wymagana. |
| `help` | Jedna linia do listy poleceń. |
| `group` | Grupa, w której polecenie jest na liście, np. `"build"`, `"board"`, `"checks"`: litery, cyfry, `-` i `_` ([grupy](#grupy)). |
| `run` | Jeden krok: lista argumentów, najpierw program. |
| `steps` | Kilka kroków, uruchamianych po kolei; pierwszy nieudany kończy polecenie. Podaj `run` albo `steps`. |
| `variant` | Zestaw wariantów, którego wymaga polecenie; `familiar run POLECENIE WARIANT`. |
| `output` | Katalog, który tworzy polecenie, np. `"{builds}/{app.name}"` ([buildy](#buildy-i-inne-wyniki)). |
| `needs` | Plik, który musi istnieć, zanim polecenie ruszy, np. obraz do wgrania. |
| `archive_flash` | Pliki do wgrania, zachowywane z każdym buildem ([archiwum](#zachowane-buildy-archiwum)). |
| `archive_info` | Pliki, które mówią, jak build powstał, np. `.config`; zachowywane z każdym buildem. |
| `board` | `true`: polecenie działa na płytce ([polecenia na płytce](#polecenia-na-płytce)). |
| `interrupts` | Z `board`: co stanie się z płytką, np. `"The board restarts with the new firmware."`; pokazywane, z pytaniem, zanim polecenie ruszy. |
| `role` | Rola płytki, dla której jest polecenie, np. `"nrf5340"`: na płytce z inną rolą jest ostrzeżenie i pytanie ([inna rola](#polecenia-na-płytce)). `role` wariantu ma pierwszeństwo. Gdy projekt ma `[[roles]]`, jedna z nich. |
| `tools` | Z `board`: narzędzia, których polecenie potrzebuje na płytce, np. `["west", "jlink"]`; na płytce bez któregoś z nich jest ostrzeżenie i pytanie ([narzędzia](#które-polecenia-pasują-do-płytki-narzędzia)). |
| `low_priority` | `true`: uruchamia z najniższym priorytetem CPU. |
| `endless` | `true`: polecenie samo się nie kończy (monitor, `tail -f`); dla ostrzeżenia przy zapisie. |
| `args` | `true`: polecenie przyjmuje argumenty po `--` ([argumenty](#argumenty-po---)). |
| `default_args` | Z `args`: argumenty, gdy nie podasz żadnych, np. `["{logs}"]`. |
| `shell` | `true`: `run` to napis (`steps` lista napisów) dla `/bin/sh`, dla tego, co wymaga powłoki: potoków, `*`, `$(...)`. |

**Domyślnie bez powłoki.** Każdy argument trafia do programu taki, jaki jest: wartość ze spacjami, `;` albo `$`
zostaje jednym argumentem i nigdy nie jest uruchamiana jako polecenie. `shell = true` używaj tylko tam, gdzie to
potrzebne, i ręcznie ujmuj tam wartości w cudzysłowy.

**Wartości w argumentach:**

| Wartość | Co to jest |
|---|---|
| `{project}` | Katalog pliku konfiguracji. |
| `{workdir}` | Katalog, w którym ruszają polecenia. |
| `{builds}`, `{scripts}`, `{NAZWA}` | Ścieżka: katalog na buildy i każda inna ścieżka z `[paths]` ([ścieżki](#ścieżki)). |
| `{port}`, `{board}`, `{role}` | W poleceniu z `board = true`: port płytki, jej nazwa i rola (obie puste dla płytki spoza kolekcji). |
| `{probe}` | W poleceniu z `board = true`: numer seryjny USB płytki, dla narzędzia, które po nim wybiera programator ([inni producenci](#płytki-innych-producentów-z-zephyrem)). familiar pokazuje `{probe}`, a nie numer. |
| `{file}` | W krokach (i `default_args`) polecenia z `needs`: plik z `needs`; przy `familiar archive flash` jego kopia w archiwum ([wgranie zachowanego buildu](#wgranie-zachowanego-buildu)). |
| `{cpus}`, `{cpus_half}` | Liczba rdzeni CPU i jej połowa (co najmniej 1). |
| `{ZESTAW.KLUCZ}` | Klucz wybranego wariantu, np. `{app.path}`, `{app.name}`. |
| `{{`, `}}` | Same nawiasy klamrowe. |

Każda wartość jest sprawdzana przy czytaniu pliku: nieznana wartość albo klucz, którego brakuje w którymś
wariancie, to błąd od razu (kod 3), a nie w połowie długiego uruchomienia. Wariant może mieć też `programmer`,
czyli to, czym wgrywa się jego build ([narzędzia](#które-polecenia-pasują-do-płytki-narzędzia)): klucz dla familiar,
nie wartość dla kroków.

### Dodawanie polecenia

Polecenie możesz wpisać w pliku albo podać po `--` tak, jak uruchamiasz je w terminalu:

```sh
familiar command create nrf-build --group nordic -- west build -b nrf5340dk/nrf5340/cpuapp -d build/nrf app
familiar command create nrf-flash --group nordic --role nrf5340 --interrupts "The board restarts." \
    -- west flash -d build/nrf --runner jlink --dev-id {probe}
familiar run nrf-flash
```

- Polecenie trafia na koniec `familiar.toml`; reszta pliku, razem z komentarzami, zostaje bez zmian. Z `--dry-run`
  familiar tylko pokazuje, co by zapisał.
- Rusza w `workdir`, a nie w katalogu, w którym teraz jesteś.
- `board = true` dopisuje się samo, gdy polecenie używa `{port}`, `{probe}`, `{board}` albo `{role}` lub ma
  `--interrupts`.
- `--role` zapisuje `role`: uruchomienie na płytce z inną rolą to ostrzeżenie i pytanie
  ([inna rola](#polecenia-na-płytce)).
- Plik się zmienił, więc przed następnym uruchomieniem familiar pyta o [zaufanie](#zaufanie).
- **Ostrzeżenia**, a polecenie i tak zostaje zapisane: port wpisany na stałe (`/dev/ttyACM3` może następnym razem być
  inną płytką); `--dev-id {port}` zamiast `{probe}`; polecenie na płytce bez `--interrupts`, czyli bez pytania przed
  uruchomieniem.

Warianty, kilka kroków, `needs`, `output` i `shell = true` wpisuje się w pliku ręcznie. W TUI:
[New command](#nowe-polecenie-w-tui).

### Zmiana albo usunięcie polecenia

```sh
familiar command edit nrf-flash --about "flash the nRF5340 DK" --role nrf5340
familiar command edit nrf-flash -- west flash -d build/nrf --runner jlink --dev-id {probe}
familiar command remove nrf-flash
```

- **Zmieniają się tylko linie tego polecenia**; reszta pliku zostaje bez zmian. To, co podajesz, zastępuje to, co jest
  zapisane, a `""` to usuwa (`--group ""`); reszta polecenia, np. jego warianty, `needs` albo `archive_flash`, zostaje
  w swoich liniach, z komentarzami.
- **Najpierw linie, które się zmienią, potem pytanie** (`-` znika, `+` dochodzi); `--yes` na nie odpowiada, `--dry-run`
  tylko je pokazuje. Komentarz w zmienianej linii znika razem z nią: familiar mówi o tym wcześniej.
- `-- POLECENIE` tylko dla polecenia z jednym `run`, bez powłoki; takie ze `steps` albo `shell = true` zmienia się w
  pliku. Polecenie, które dostaje `{port}`, `{probe}` albo `--interrupts`, dostaje też `board = true`.
- **Usunięcie** najpierw pyta. Pipeline z krokiem na tym poleceniu to ostrzeżenie: dopóki ten krok się nie zmieni,
  familiar odrzuca projekt (błąd wskazuje krok). Historia zostaje.
- Polecenie zapisane nietypowo (np. `commands = [{ ... }]` w jednej linii) nie jest zmieniane: familiar to mówi i
  niczego nie zapisuje. Nowa nazwa: w pliku, ręcznie.
- Plik się zmienił, więc przed następnym uruchomieniem familiar pyta o [zaufanie](#zaufanie).

W TUI: `e` i `Delete` w panelu Commands ([nowe polecenie w TUI](#nowe-polecenie-w-tui)).

### Grupy

Przy wielu poleceniach `group` dzieli je na grupy, np. według tego, co robią:

```toml
[[commands]]
name = "flash"
group = "board"
```

```sh
familiar run
#  build:
#    build        build a sample into build/<sample>
#  board:
#    flash        flash a built sample to a board
#    flash-erase  erase the whole flash of a board, then flash a built sample
#  other:
#    analyze      run the static analysis
```

Grupy są w kolejności, w jakiej pierwszy raz pojawiają się w pliku; polecenia bez grupy są na końcu, w `other`.
Bez żadnej grupy lista jest jedną listą, jak dotąd. TUI pokazuje te same grupy jako sekcje panelu Commands.
Polecenie, którego kroki uruchamiają skrypty z innego miejsca (np. `{scripts}/analyze.sh`), grupuje się według
tego, co robi; gdzie są jego skrypty, pokazuje `familiar config check`, a w TUI szczegóły polecenia.

### Ścieżki

Ścieżka to katalog, którego używają polecenia, pod swoją nazwą: `{builds}` na buildy, `{scripts}` na skrypty,
`{logs}` na logi do sprawdzenia, dowolna nazwa, jakiej potrzebujesz. Dzięki temu polecenia jej nie powtarzają, a
każde miejsce zmienia się w jednym miejscu:

```toml
[paths]
builds = "build"                # względem workdir
scripts = "{project}/scripts"   # można użyć {project} i {workdir}
logs = "card"
```

Każda ścieżka pochodzi z ostatniego miejsca, które ją podaje:

1. domyślnie: `builds` to `build` w `workdir` (jedyna ścieżka z wartością domyślną);
2. `[paths]` konfiguracji projektu, względem `workdir`;
3. `[paths]` profilu: twoje własne miejsca, np. buildy na innym dysku, twoje własne skrypty albo logi
   skopiowane z karty na komputer (bezwzględnie albo względem `workdir`); zapisuje je `familiar profile path` albo
   Settings → Paths w TUI;
4. `--path NAZWA=KATALOG` dla jednego uruchomienia, względem bieżącego katalogu, np. `familiar --path
   logs=/media/card run check-card`.

Nazwy: małe litery, cyfry i `_`, nie nazwa innej wartości (`project`, `workdir`, `cpus`, `cpus_half`, `port`,
`board`, `role`, `probe`). Polecenie może używać tylko ścieżek, które podaje projekt (albo profil).
`familiar config check` pokazuje każdą ścieżkę i to, skąd się wzięła. Katalog buildów, który jest `/` albo zawiera twój
katalog domowy, jest odrzucany.

### Argumenty po `--`

Polecenie z `args = true` przyjmuje argumenty po `--`; trafiają na koniec ostatniego kroku:

```toml
[[commands]]
name = "check-card"
help = "check the logs of a card"
args = true
default_args = ["{logs}"]      # bez --: te
run = ["python3", "{scripts}/check-card.py"]
```

```sh
familiar run check-card                          # python3 .../check-card.py /home/ty/src/card
familiar run check-card -- /media/card --all     # python3 .../check-card.py /media/card --all
familiar run check-card --                       # python3 .../check-card.py
```

Argumenty zastępują `default_args`, nie są do nich dokładane; `--` bez niczego za nim uruchamia bez argumentów.
Każdy argument zostaje jednym argumentem; przy `shell = true` są ujmowane w cudzysłowy dla powłoki. Polecenie bez
`args = true` odrzuca argumenty po `--`.

**Twister: jeden scenariusz, kilka albo znowu te, które nie przeszły.** Polecenie z `args = true` przekazuje
Twisterowi to, co wybierzesz na jedno uruchomienie. Przykładowa konfiguracja
([examples/zephyr-samples](../examples/zephyr-samples/familiar.toml)) ma takie polecenie, na `native_sim` (bez
płytki):

```toml
[[commands]]
name = "twister"
group = "test"
args = true
output = "{builds}/twister"
run = ["west", "twister", "-p", "native_sim/native/64", "-O", "{builds}/twister",
       "-T", "{zephyr}/samples/hello_world", "-T", "{zephyr}/samples/basic/blinky"]
```

```sh
familiar run twister                                 # każdy scenariusz obu sampli
familiar run twister -- -s sample.basic.helloworld   # jeden scenariusz
familiar run twister -- -s A -s B                    # kilka
familiar run twister -- --only-failed                # tylko te, które nie przeszły w ostatnim uruchomieniu
```

`--only-failed` czyta wynik ostatniego uruchomienia (`twister.json` w katalogu z `-O`), więc ten katalog jest
zawsze ten sam; `output` robi z niego jeden z wyników (`familiar output list`, `output remove`).

### Skrypty

Skrypty projektu to pliki w katalogu ścieżki `scripts` (`[paths]` projektu albo profilu, albo
`--path scripts=KATALOG`, także bez konfiguracji projektu):

```sh
familiar script list
#  check-card.py  Check the logs of an SD card.
#  clean.sh       Remove the old logs.
familiar script run check-card -- /media/card
familiar --path scripts=~/dev/moje-skrypty script run nowe-narzedzie
```

- `NAZWA` to nazwa pliku albo nazwa bez rozszerzenia, gdy ma ją tylko jeden plik. Uruchamiają się tylko pliki z tych
  katalogów. Pliki ukryte i pliki `.pyc` są pomijane.
- Plik wykonywalny uruchamia się taki, jaki jest; plik `.py` Pythonem familiar, plik `.sh` przez `bash`.
- Rusza w `workdir` (bez projektu: w bieżącym katalogu). Argumenty po `--` trafiają do skryptu takie, jakie są.
- Skrypty nie wymagają zaufania: katalog i skrypt wybierasz samodzielnie.

**Kilka katalogów.** Każda ścieżka o nazwie zaczynającej się od `scripts_` to jeszcze jeden katalog skryptów, np. twój
własny obok katalogu projektu:

```sh
familiar profile path scripts_card ~/dev/card
familiar script list
#  tools:
#    check-card.py  Check the logs of an SD card.
#    clean.sh       Remove the old logs.
#  card:
#    clean.sh       Remove the old logs.
familiar script run card/clean -- -n
```

Katalog nazywa się tak, jak on sam (`card`), a nie jak ścieżka. Gdy dwa katalogi mają skrypt o tej samej nazwie,
powiedz, który: `several scripts are named 'clean': tools/clean.sh, card/clean.sh; give the whole name`.

**Jak opisać skrypt.** familiar bierze opis z samego skryptu, z jego początku. W skrypcie powłoki to pierwszy blok
komentarzy, w Pythonie docstring:

```sh
#!/bin/bash
# SPDX-License-Identifier: Apache-2.0
# Remove the old logs.
#
# Options:
#     -n   only show what would go

# tego komentarza nie ma już w opisie
rm ...
```

```python
#!/usr/bin/env python3
"""Check the logs of an SD card.

Options:
    --all    every log, not only the last one
"""
```

- **Pierwsza linia** jest na liście, więc niech mówi, co skrypt robi.
- Resztę, np. opcje, TUI pokazuje pod listą skryptów, razem z wcięciami.
- `#!` i linia licencji (`SPDX-License-Identifier`) są pomijane.
- Pusta linia kończy opis. Odstęp w środku to linia z samym `#`.
- Czytane jest tylko pierwsze 200 linii pliku.
- Skrypt bez opisu też działa; lista pokazuje wtedy samą nazwę.

### Buildy i inne wyniki

**Wyniki.** `output` mówi, jaki katalog tworzy polecenie, dla każdego wariantu osobno. Gdy każdy wariant ma własny
katalog builda, wszystkie mogą być gotowe naraz:

```sh
familiar run build big
familiar run build small
familiar output list
#  build small  build/small  412.3 MiB  modified 2026-12-07 10:42
#  build big    build/big    298.0 MiB  modified 2026-12-07 10:51
familiar output remove build small     # jeden wariant; kilka: build small big; wszystkie z build: build --all
```

Sama lista buildów: `familiar run build --list` pokazuje każdy wariant ze stanem, `familiar run build --built`
tylko zbudowane.
`familiar output list` służy do wszystkich wyników wszystkich poleceń, np. przy sprzątaniu.

familiar usuwa tylko katalogi opisane w `output` i tylko po odpowiedzi `y`. Wynik musi leżeć wewnątrz `workdir`
albo katalogu buildów, nigdy nie może być jednym z nich, i nie może zawierać katalogu projektu ani twojego
katalogu domowego: inaczej konfiguracja jest odrzucana już przy czytaniu. Dowiązanie jest usuwane, ale nie to, na
co wskazuje; dowiązanie po drodze, które wyprowadza poza te katalogi, jest odrzucane. Sam katalog buildów może być
dowiązaniem, np. do innego dysku.

**Wymagany plik.** `needs` wskazuje plik, którego polecenie potrzebuje, np. obraz z builda:

```toml
[[commands]]
name = "flash"
variant = "app"
needs = "{builds}/{app.name}/zephyr/zephyr.bin"
run = ["west", "flash", "-d", "{builds}/{app.name}"]
```

- `familiar run flash --list` pokazuje tylko warianty, których plik istnieje, z jego czasem: buildy gotowe do
  wgrania.
- `familiar run flash` bez wariantu bierze jedyny gotowy (i mówi który) albo pyta, który, gdy gotowych jest kilka.
  Bez terminala podaj wariant.
- Brak pliku zatrzymuje uruchomienie, zanim cokolwiek ruszy, z podpowiedzią: `build/small/zephyr/zephyr.bin does
  not exist; make it with: familiar run build small`.

### Zachowane buildy: archiwum

Polecenie z `archive_flash` albo `archive_info` zachowuje każdy build, który robi, bez względu na wynik: kopię plików
do wgrania, pliki, które mówią, jak build powstał, jego wyjście i to, z czego powstał. Build, który działał wczoraj,
jest nadal dostępny po nowym, nawet gdy katalog buildu powstał od nowa.

```toml
[[commands]]
name = "build"
variant = "board"
output = "{builds}/{board.name}"
run = ["west", "build", "-p", "auto", "-b", "{board.west_board}", "-d", "{builds}/{board.name}",
       "{zephyr}/{board.path}"]
archive_flash = ["{builds}/{board.name}/zephyr/zephyr.hex", "{builds}/{board.name}/zephyr/zephyr.bin"]
archive_info = ["{builds}/{board.name}/zephyr/.config", "{builds}/{board.name}/build_info.yml"]
```

```sh
familiar run build nrf52840
#  ...
#  familiar: build nrf52840: kept in the archive: /home/you/.local/share/familiar/archive/Zephyr-boards/current/builds/nrf52840/nrf52840/nrf52840-2026-12-28T14-02-11
```

- `archive_flash`: pliki do wgrania, kopiowane do `files/`. `archive_info`: pliki, które mówią, jak build powstał
  (`.config`, `build_info.yml`, …), kopiowane do `config/`. Oba są listami plików i przyjmują te same wartości co
  `run`. Pliku, którego nie ma, `build.json` zapisuje jako brakujący; build i tak jest zachowany.
- Co jest w jednym buildzie:

  | Plik | Co zawiera |
  |---|---|
  | `build.json` | ID, tag (brak, dopóki go nie nadasz, [tagi](#tagi)), polecenie, wariant i jego rolę, wynik i kod wyjścia, kiedy build się zaczął i ile trwał, kroki tak, jak się wykonały (z argumentami po `--`), SHA-256 konfiguracji projektu oraz nazwę, rozmiar i SHA-256 każdego zachowanego pliku. |
  | `build.log` | Wyjście buildu, każda linia z czasem, jak przy `--save`. |
  | `files/` | Kopie plików z `archive_flash`. |
  | `config/` | Kopie plików z `archive_info`. |

- Gdzie: `<archiwum>/<projekt>/<część>/builds/<rola>/<wariant>/<ID>/`. `<część>` to `current`, ostatnie buildy, albo
  `archive`, buildy zachowane na stałe ([build zachowany na stałe](#build-zachowany-na-stałe)). `<projekt>` to nazwa
  z [karty](#karta-projektu), a bez niej nazwa katalogu projektu; znak, który nie jest literą, cyfrą, `.`, `-`
  ani `_`, zamienia się w `-`. Rola to rola wariantu, a gdy jej nie ma, rola polecenia; build bez roli trafia do
  `no-role/`, polecenie bez wariantu do `no-variant/`.
- **ID buildu**: jego wariant i to, kiedy się zaczął, `nrf52840-2026-12-28T14-02-11`; `-2`, `-3` dla kolejnego buildu
  w tej samej sekundzie; `no-variant-…` dla polecenia bez wariantu; `ZESTAW.WARIANT-…`, gdy nazwa wariantu jest
  w kilku zestawach. To nazwa jego katalogu i nigdy się nie zmienia.
- **Build dla płytki:** polecenie, które nie działa na żadnej płytce, jak `build` wyżej, zachowuje build bez niej.
  `--for PŁYTKA` podaje płytkę z twojej kolekcji, dla której jest: `familiar run build nrf52840 --for nrf-1`. Wtedy
  ma go historia tej płytki ([historia](#historia-płytek)), a panel Builds w TUI pokazuje go przy tej płytce. Gdy
  rola płytki nie jest rolą buildu, familiar ostrzega; build i tak jest zachowany. `--for` z poleceniem, które
  działa na płytce albo nie zachowuje buildu, to błąd.
- **current** trzyma ostatnie 25 buildów każdej roli i wariantu; gdy dochodzi kolejny, najstarszy znika, a familiar
  mówi który; ich kopie w archiwum zostają. Samo archiwum nie ma limitu.
- Build zapisuje się w ukrytym katalogu i dostaje swoją nazwę dopiero, gdy jest cały: build przerwany w połowie nigdy
  nie wygląda na skończony.
- Archiwum jest dostępne tylko dla ciebie: katalogi `700`, pliki `600`. Plik `.config` może zawierać nazwę i hasło
  sieci, dlatego treść plików nigdy nie trafia do logu.
- Katalog archiwum: `~/.local/share/familiar/archive/` (`$XDG_DATA_HOME/familiar/archive/`), tworzony przy pierwszym
  buildzie. Własny: `familiar config path archive KATALOG`; ten katalog musi istnieć.
- Gdy katalogu nie da się użyć, familiar mówi dlaczego w jednej linii i pyta, czy zbudować bez zachowania buildu:

  ```
  familiar: the archive folder /home/you/arch does not exist (set with familiar config path archive; --clear: the default)
  Run build nrf52840 without keeping its build in the archive? [y/N]
  ```

  `--yes` odpowiada „tak”; bez terminala i bez `--yes` nic się nie uruchamia.

Co jest zachowywane, gdzie i ile zajmuje miejsca:

```sh
familiar archive info
#  archive folder: /home/you/.local/share/familiar/archive (from default), 48.2 MiB; free on its disk: 117.2 GiB
#  this project:   /home/you/.local/share/familiar/archive/Zephyr-boards, 16.5 MiB
#  current:        /home/you/.local/share/familiar/archive/Zephyr-boards/current, 12.4 MiB
#    the last 25 builds of each role and variant; the oldest go
#  archive:        /home/you/.local/share/familiar/archive/Zephyr-boards/archive, 4.1 MiB
#    the builds you keep for good: copies of builds of current (familiar archive add); no limit
#    none by themselves: [archive] keep = ["v*.*.*"] in the project configuration does it
#  command build (familiar.toml:94):
#    files/  {builds}/{board.name}/zephyr/zephyr.hex
#    files/  {builds}/{board.name}/zephyr/zephyr.bin
#    config/ {builds}/{board.name}/zephyr/.config
#    config/ {builds}/{board.name}/zephyr/zephyr.dts
#    config/ {builds}/{board.name}/build_info.yml
#    config/ {builds}/{board.name}/zephyr/runners.yaml
#  flash from the archive (familiar archive flash ID|latest COMMAND):
#    flash-esp-file (familiar.toml:123): its {file} is the copy of {builds}/{board.name}/zephyr/zephyr.bin
#    flash-jlink-file (familiar.toml:148): its {file} is the copy of {builds}/{board.name}/zephyr/zephyr.hex
#    flash-stlink-file (familiar.toml:179): its {file} is the copy of {builds}/{board.name}/zephyr/zephyr.hex
#  builds in current: 3
#    nrf52840/nrf52840  3  12.4 MiB
#  builds in the archive: 1
#    nrf52840/nrf52840  1  4.1 MiB
#  runs of pipelines in current: 0 (the last 25 of each pipeline, with their builds; the oldest go)
#  runs of pipelines in the archive: 0
```

Plik i linia to miejsce, w którym polecenie jest zapisane; przy katalogu ustawionym przez ciebie linia w `config.toml`:
`archive folder: /home/you/arch (from config.toml:12)`.

Buildy, od najnowszego:

```sh
familiar archive list
#  nrf52840/nrf52840 (3, 12.4 MiB):
#    nrf52840-2026-12-28T14-02-11  build  ok      v0.1.0  4.1 MiB  archived
#    nrf52840-2026-12-28T13-50-03  build  failed  -       4.0 MiB  -
#    nrf52840-2026-12-28T13-12-40  build  ok      -       4.3 MiB  -
```

Każdy build pod swoim ID, potem polecenie, wynik, tag, rozmiar i `archived`, gdy archiwum ma jego kopię
(`--archived`: buildy z archiwum, a `in current`, gdy current ma kopię). Build, którego `build.json` nie da się
odczytać, jest na liście pod swoim ID, z dopiskiem `build.json unreadable`. Rozmiary to rozmiary plików, tak jak
w `familiar output list`.

W TUI uruchomienie też zachowuje build, a katalog jest w Settings → Paths; same buildy są w panelu i w oknie
Builds ([buildy w TUI](#buildy-w-tui)); `archive info` jest w wierszu poleceń.

### Build zachowany na stałe

current trzyma tylko ostatnie 25 buildów każdej roli i wariantu. Build, który chcesz zachować, np. przekazany komuś,
trafia do archiwum: kopia zostaje tam, dopóki jej nie usuniesz.

```sh
familiar archive add nrf52840-2026-12-28T14-02-11
#    nrf52840-2026-12-28T14-02-11  nrf52840/nrf52840  ok  4.1 MiB
#  copied 1 build(s) to the archive, 4.1 MiB
familiar archive list --archived
familiar archive remove nrf52840-2026-12-28T13-50-03
familiar archive remove nrf52840-2026-12-28T14-02-11 --archived
```

- `archive add` kopiuje buildy z current do `<archiwum>/<projekt>/archive/…/<ID>/`, z tym samym ID; current
  zachowuje swój. Każdy plik kopii jest odczytywany ponownie i sprawdzany, zanim kopia dostanie swoją nazwę: kopia
  niecała albo inna nigdy nie zostaje. Build, który już jest w archiwum, jest zgłaszany i pomijany.
  `--dry-run` pokazuje, co by skopiował, i niczego nie kopiuje.
- Kopia w current, która nie jest zachowanym plikiem (jej SHA-256 nie jest tym z `build.json`), to ostrzeżenie,
  a decydujesz ty; `--yes` odpowiada „tak”. Bez ostrzeżenia nic nie jest pytane: kopia niczego nie zabiera.
- Kopia większa niż wolne miejsce na dysku archiwum to też ostrzeżenie (`WARNING: the copy takes … MiB, the disk
  of the archive has … GiB free: it may stop half way`), a decydujesz ty. Kopia przerwana w połowie nigdy nie
  wygląda na całą.
- `archive remove` usuwa z current, a z `--archived` z archiwum; kopia w drugiej części zostaje. Pokazuje buildy
  i ich rozmiar, potem pyta; `--yes` dla skryptów, `--dry-run` pokazuje i nic nie usuwa. Build, który zniknąłby na
  zawsze, to ostrzeżenie, widoczne także z `--yes`:

  ```
  WARNING: nrf52840-2026-12-28T13-50-03 is not in the archive: it goes for good; keep it first with familiar archive add nrf52840-2026-12-28T13-50-03
  WARNING: nrf52840-2026-12-28T14-02-11 is the last copy (it is not in current): it goes for good
  ```

- Build, którego nie da się skopiować albo usunąć, jest zgłaszany na końcu, po pozostałych.
- Usuwany build znika cały albo wcale: jego katalog najpierw dostaje ukrytą nazwę.
- Gdy najstarszy build wypada z current ponad limit, familiar dopisuje `(it is in the archive)` przy tym, który ma
  kopię.

### Tagi

ID nadaje buildowi familiar i ono się nie zmienia. Tag to nazwa nadawana przez ciebie: wersja buildu, np. `v0.1.0`,
`v0.1.0-rc1` albo `v0.1.0-test`. Tag nie jest potrzebny: build bez tagu jest zachowywany, kopiowany i wgrywany jak
każdy inny.

```sh
familiar run build nrf52840 --tag v0.1.0-rc1
#  familiar: build nrf52840: kept in the archive (tag v0.1.0-rc1): /home/you/.local/share/familiar/archive/…
familiar archive tag nrf52840-2026-12-28T14-02-11 v0.1.0
#  tagged nrf52840-2026-12-28T14-02-11 v0.1.0 (was v0.1.0-rc1) in current and the archive
familiar archive list --tag v0.1.0
familiar archive add --tag v0.1.0
familiar archive flash latest flash-jlink-file --tag v0.1.0 --role nrf52840
```

- `--tag` działa tylko z poleceniem, które zachowuje swój build (`archive_flash` albo `archive_info`). Przy każdym
  innym poleceniu to błąd. `--tag ""` znaczy to samo co brak tagu.
- `archive tag ID TAG` zmienia tag w `build.json` każdej kopii buildu, w current i w archiwum. `archive tag ID ""`
  usuwa tag. ID i katalog zostają takie same. `build.json` jest zapisywany cały albo wcale, a `--dry-run` pokazuje
  zmianę bez jej robienia.
- Ten sam tag może mieć wiele buildów: wydanie `v0.1.0` to jeden build każdej płytki.
- `--tag TAG` wybiera tylko buildy z tym tagiem, w trzech poleceniach:
  - `archive list` je pokazuje, także z `--archived`;
  - `archive add` kopiuje każdy build z current z tym tagiem, więc nie podaje się mu ID;
  - `archive flash latest` bierze najnowszy build z tym tagiem w każdej roli i wariancie, w current albo w archiwum.

  Bez `--tag` te polecenia działają na wszystkich buildach. `archive remove` nie ma `--tag`: build usuwa się po jego
  ID.
- Tag, którego git nie przyjąłby jako nazwy tagu, to tylko ostrzeżenie, a familiar zostawia tag tak, jak go
  zapisano. Git nie przyjmuje spacji, `~ ^ : ? * [ \`, `..`, `@{` ani `//`; tagu, który zaczyna się od `-` albo `.`;
  ani tagu, który kończy się na `.`, `/` albo `.lock`. Na przykład:

  ```
  WARNING: the tag 'v0.1 final' is not a name git takes for a tag (a space); it is kept as it is
  ```

- Tag ze znakiem sterującym (nowa linia, ESC, …) jest odrzucany, bo familiar pokazuje tagi w terminalu i zapisuje je
  w logu.

**Do archiwum samo.** Lista `keep` w `[archive]` konfiguracji projektu podaje tagi, których buildy trafiają do
archiwum same:

```toml
[archive]
keep = ["v?.?.?"]   # v0.1.0, nie v0.1.0-rc1
```

- Każdy wpis to wzorzec jak w nazwach plików: `*` to dowolny tekst, a `?` jeden znak. Wielkie i małe litery się
  różnią. `*` pasuje też do myślników, więc `v*.*.*` pasuje również do `v0.1.0-rc1`.
- Gdy build kończy się `ok`, a jego tag pasuje, familiar kopiuje go do archiwum zaraz po zachowaniu, tak jak robi to
  `archive add`, i o tym mówi:

  ```
  familiar: nrf52840-2026-12-28T14-02-11: kept in the archive for good (tag v0.1.0 matches [archive] keep v?.?.?)
  ```

- `archive tag` z pasującym tagiem też kopiuje build, jeśli nie ma go jeszcze w archiwum. Z `--dry-run` familiar
  tylko mówi, że by to zrobił.
- Nieudany build albo build bez tagu nigdy nie trafia do archiwum sam; skopiuj go przez `archive add ID`.
- Bez `[archive] keep` żaden build nie trafia do archiwum sam. `archive info` pokazuje wzorce i linię, w której są
  zapisane.

W TUI: `t` w panelu albo w oknie Builds ([buildy w TUI](#buildy-w-tui)).

### Wgranie zachowanego buildu

Polecenie z `needs`, które przekazuje `{file}` swoim krokom, wgrywa też build z archiwum: `{file}` to wtedy kopia
zachowana z buildem, a nie plik w katalogu buildu.

```toml
[[commands]]
name = "flash-esp-file"
variant = "board"
needs = "{builds}/{board.name}/zephyr/zephyr.bin"
board = true
run = ["esptool", "--chip", "{board.device}", "--port", "{port}", "write-flash", "0x0", "{file}"]
```

```sh
familiar archive list
familiar archive flash esp32s3-2026-12-28T14-02-11 flash-esp-file --role esp32s3
familiar archive flash latest flash-esp-file esp32s3 --dry-run
#  build esp32s3-2026-12-28T14-02-11: /home/you/.local/share/familiar/archive/…/files/zephyr.bin
#  in /home/you/src/familiar-boards (board: esp-1 (role esp32s3)):
#    esptool --chip esp32s3 --port /dev/ttyUSB0 write-flash 0x0 /home/you/…/files/zephyr.bin
```

- `ID` to build z current, a gdy go tam nie ma, z archiwum (`familiar archive list`, `--archived`). `latest` to
  najnowszy build w current wariantu polecenia, który ma jego plik; gdy pasują buildy kilku wariantów, podaj wariant.
  Z `--tag TAG`: najnowszy z tym tagiem, w current albo w archiwum ([tagi](#tagi)).
- Kopia to plik z `archive_flash` o nazwie pliku z `needs` (`zephyr.bin`). Build innego polecenia albo wariantu, albo
  taki bez tego pliku, jest odrzucany z informacją, czym jest.
- Reszta jak w `familiar run`: płytka (`--board`, `--role`, `--port`), `--save`, `--duration`, `--dry-run` (pokazuje
  też build i jego plik), `--yes`.
- Build, który nie skończył się `ok`, albo kopia, której SHA-256 nie jest tym z `build.json`, to ostrzeżenie, zanim
  cokolwiek się uruchomi, a decydujesz ty. `--yes` odpowiada „tak” także na nie; ostrzeżenie i tak jest na ekranie
  i trafia do logu.
- Wgranie z archiwum nie zachowuje nowego buildu. Historia płytki ma jego ID:
  `flash-esp-file esp32s3, build esp32s3-2026-12-28T14-02-11`.
- Bez archiwum, `familiar run flash-esp-file esp32s3`, `{file}` to plik z `needs`.
- `{file}` w poleceniu bez `needs` albo w `output`, `needs`, `archive_flash` lub `archive_info` to błąd pliku.
- `west flash` czyta katalog buildu, więc polecenie, które wgrywa zachowany build, wywołuje narzędzie samo. Polecenia
  `flash-*-file` z [examples/zephyr-boards](../examples/zephyr-boards/familiar.toml) robią to esptoolem, JLinkExe
  i OpenOCD z Zephyr SDK, a to, czego potrzebuje każda płytka, jest w kluczu `device` jej wariantu
  ([bez west](#wgrywanie-bez-west-j-link-i-openocd)).

W TUI: `f` w panelu albo w oknie Builds ([buildy w TUI](#buildy-w-tui)).

### Zaufanie

Konfiguracja projektu mówi, jakie programy uruchamia familiar, więc jest kodem, jak skrypt. Zanim familiar po raz
pierwszy uruchomi polecenie z pliku, pokazuje wszystkie polecenia pliku i pyta:

```text
Trust familiar.toml and let familiar run these commands in profile lab? [y/N]
```

Odpowiedź jest zapisywana dla profilu razem z SHA-256 pliku. Gdy plik się zmieni (np. po `git pull`), familiar
pyta znowu. Bez terminala (skrypt, potok) nigdy nie decyduje za ciebie: uruchomienie wymaga `--yes`, inaczej jest
odrzucane. `--dry-run` nie wymaga zaufania: niczego nie uruchamia.

Plik [pipeline'ów](#pipeliney) ma osobne zaufanie: przed pierwszym uruchomieniem pipeline'u i po każdej zmianie tego
pliku familiar pokazuje jego pipeline'y i pyta także o niego.

familiar nie pilnuje tego, co jest w skryptach i programach uruchamianych przez polecenia: tylko tych dwóch plików.

### Zapisywanie wyjścia

Wyjście programów trafia do terminala na bieżąco. `--save` zapisuje je też do pliku, każdą linię z czasem komputera
na początku:

```text
2026-12-06T18:02:11.348+01:00 west build: making build/xiao
```

Bez `PLIK`: nowy plik `<polecenie>[-<wariant>]-<data>T<czas>.log` w `~/.local/share/familiar/<profil>/` albo w
`<profil>/` twojego własnego katalogu (`[save] folder`, `familiar config path save`). Istniejący plik nigdy nie jest
nadpisywany: drugi z tej samej sekundy dostaje `-2` na końcu nazwy. Z `--save` programy piszą do potoku, nie do
terminala, więc niektóre tracą kolory.

`--duration CZAS` zatrzymuje polecenie po tym czasie, np. żeby zapisać 15 minut monitora bez zapełnienia dysku.
Program dostaje prośbę o zakończenie (SIGTERM), a po 5 sekundach jest zatrzymywany na dobre (SIGKILL). Ctrl+C
zatrzymuje go tak samo, a w TUI `s`.

Nie ma górnego limitu: test 2-dniowy to `--duration 2d`. Zapis, który może urosnąć duży, dostaje jedną linię
ostrzeżenia z wolnym miejscem na dysku i rusza dalej (bez pytania, nic nie jest zatrzymywane):

- `--duration` dłuższy niż `[save] warn_after` w konfiguracji użytkownika (domyślnie `24h`);
- polecenie z `endless = true` bez `--duration`: jego plik rośnie, dopóki go nie zatrzymasz.

`warn_after = "off"` wyłącza ostrzeżenie.

### Pipeline'y

Pipeline to lista kroków pod jedną nazwą, np. testy, build, wgranie, podgląd startu. Pipeline'y są w osobnym pliku, w
katalogu projektu; wskazuje go `familiar.toml`:

```toml
[project]
name = "Lab"
pipelines = "pipelines.toml"
```

`pipelines.toml`:

```toml
[familiar]
format = "v1"

[project]
name = "Lab"          # czyje to pipeline'y: nazwa z familiar.toml; wymagane

[[pipelines]]
name = "check"
help = "test and build, flash the nodes, check their start"
steps = [
    { run = "test" },
    { run = "build", variant = "node" },
    { run = "flash", variant = "node", role = "node" },
    { monitor = true, role = "node", duration = "20s", save = true },
    { script = "check-log.py", args = ["{saved}"] },
]
```

**Uruchamianie.** Najpierw zobacz, co pipeline zrobi i na których płytkach:

```sh
familiar pipeline run check --dry-run
#  pipeline check, 5 steps, in /home/ty/src/lab:
#  1. test
#       west twister -T /home/ty/src/lab/tests
#  2. build node
#       west build -d /home/ty/src/lab/build/node /home/ty/src/lab/app/node
#  3. flash node  on role node
#       th1-balcony  /dev/ttyACM0
#         west flash --no-rebuild -d /home/ty/src/lab/build/node --esp-device /dev/ttyACM0
#       th1-desk  /dev/ttyACM1
#         west flash --no-rebuild -d /home/ty/src/lab/build/node --esp-device /dev/ttyACM1
#       th1-attic  not connected: skipped
#  4. monitor, 20s, saved  on role node
#  ...
familiar pipeline run check
```

- familiar pyta **raz**, przed pierwszym krokiem: pokazuje tę listę i to, co stanie się z płytkami. Pipeline bez kroku
  na płytce o nic nie pyta. Wcześniej jest pytanie o [zaufanie](#zaufanie), gdy plik jest nowy albo zmieniony. W
  skrypcie oba wymagają `--yes`.
- Kroki idą jeden po drugim. Pierwszy, który nie skończy się dobrze, kończy pipeline; następne już nie ruszają.
- Na końcu jest podsumowanie: każdy krok, jego płytka, jak się skończył i ile trwał.
- Co da się sprawdzić, jest sprawdzane przed startem: nazwy, skrypty, płytki. To, czy jest plik z `needs` polecenia,
  familiar sprawdza dopiero przy jego kroku, bo może go zrobić wcześniejszy krok.
- Ctrl+C kończy cały pipeline; w TUI `s`.

**Krok** to jedna z czterech rzeczy:

| Krok | Co robi | Jakie inne klucze przyjmuje |
|---|---|---|
| `run = "NAZWA"` | Polecenie projektu. | `variant`, `args`, `role`, `extra`, `duration`, `save`, `parallel`, `delay` |
| `script = "NAZWA"` | Skrypt, nazwany jak w `familiar script run` ([skrypty](#skrypty)). | `args`, `duration`, `save`, `delay` |
| `monitor = true` | Pokazuje, co wypisuje płytka ([monitor](#monitor)). | `role`, `extra`, `reset`, `duration`, `save`, `parallel`, `delay` |
| `pipeline = "NAZWA"` | Inny pipeline z tego pliku, wszystkie jego kroki. | `delay` |

| Klucz | Znaczenie |
|---|---|
| `variant` | Wariant, dla polecenia, które go wymaga. |
| `args` | Lista argumentów, dla skryptu i dla polecenia z `args = true`. Można w niej użyć [wartości](#8-uruchamianie-poleceń), np. `{project}` i `{builds}`, oraz `"{saved}"` (niżej). |
| `role` | Płytki, na których działa krok. Bez niego: rola wariantu, a gdy jej nie ma, rola polecenia. |
| `extra` | `true`: także płytki, które mają tę rolę jako dodatkową. |
| `reset` | `true`: monitor najpierw restartuje płytkę, jak `--reset`. |
| `duration` | Kończy krok po tym czasie, np. `"20s"`. |
| `save` | `true`: zapisuje wyjście do nowego pliku, jak `--save`. |
| `parallel` | `true`: na wszystkich jego płytkach naraz. |
| `delay` | Czeka tyle przed krokiem, np. `"10s"`. |

**Płytki.** Krok wskazuje rolę, nigdy płytkę, więc ten sam plik działa u każdego w projekcie. Krok wykonuje się na
**każdej** podłączonej płytce, która ma tę rolę jako główną, na jednej po drugiej. Niepodłączona płytka jest pomijana i
lista to mówi; gdy nie ma żadnej, pipeline nie rusza. Po wgraniu płytka może na chwilę zniknąć i wrócić na innym porcie:
następny krok na nią czeka, najwyżej 10 sekund.

**`duration`** ma dwa znaczenia:

- Monitor i polecenie z `endless = true` same się nie kończą: dla nich `duration` mówi, jak długo działają, a po tym
  czasie pipeline idzie dalej. Muszą je mieć, chyba że są ostatnim krokiem: wtedy kończysz je ty. Na kilku
  płytkach po kolei potrzebuje go też ostatni krok.
- Dla każdego innego kroku to limit: krok, który trwa dłużej, jest zatrzymywany, a pipeline na nim się kończy.

**Kilka rzeczy naraz.** `parallel = true` wykonuje jeden krok na wszystkich jego płytkach naraz. `parallel = [...]` to
grupa: jej kroki ruszają razem, a następny krok pipeline'u rusza, gdy skończą się wszystkie:

```toml
steps = [
    { run = "flash", variant = "node", role = "node", parallel = true },
    { parallel = [
        { monitor = true, role = "hub", duration = "60s", save = true },
        { monitor = true, role = "node", duration = "50s", save = true, delay = "10s" },
    ] },
]
```

- Każda linia wyjścia ma z przodu nazwę swojej płytki albo polecenia: `th1-desk | ...`.
- Gdy jeden się nie uda, pozostałe działają do swojego końca; potem pipeline się kończy.
- Płytka może być tylko w jednym kroku grupy, a w grupie nie ma kolejnych grup.
- W tym czasie familiar o nic nie pyta: gdy w trakcie inny program zajmie port, ten krok się nie uda.
- **familiar nie wie, czy polecenie może działać kilka razy naraz; wiesz to ty.** Przykład: `west flash` może przed
  wgraniem budować od nowa, a kilka naraz w jednym katalogu builda może sobie przeszkodzić. Dodaj mu `--no-rebuild`.

**`delay`** to tylko czas: po nim nic nie jest sprawdzane. Liczy się raz dla kroku, a nie dla każdej jego płytki; w
grupie od startu grupy. Obok `parallel = [...]` czeka cała grupa, a `delay` kroku w niej dodaje się do tego czasu. Czas
`duration` zaczyna się po nim.

**`{saved}`** oznacza pliki zapisane przez ostatni wcześniejszy krok z `save = true`, np. dla skryptu, który je
sprawdza. To osobny argument (`"{saved}"`, a nie `"--file={saved}"`) i zamienia się w tyle argumentów, ile jest
plików: po jednym na płytkę; po grupie są to pliki wszystkich jej kroków, w kolejności z pliku.

**Pipeline w pipelinie.** `{ pipeline = "check" }` uruchamia wszystkie kroki innego pipeline'u, także w grupie: wtedy
każdy przechodzi przez swoje kroki sam i nie czeka na pozostałe.

```toml
[[pipelines]]
name = "all"
steps = [
    { parallel = [{ pipeline = "hub" }, { pipeline = "nodes" }] },
    { run = "report" },
]
```

- Kroki mają numery `1.1`, `1.2` i tak dalej.
- Pipeline'u, który uruchamia inne, nie może uruchomić kolejny.
- Pipeline, którego ostatni krok się nie kończy (monitor bez `duration`), może być tylko ostatnim krokiem.
- `{saved}` w środku to tylko jego własne pliki; po nim: pliki z jego ostatniego kroku, który zapisuje.

**Nowy pipeline** można napisać ręcznie albo przez `familiar pipeline create`:

```sh
familiar pipeline create quick --about "test and build the hub" \
    --step '{ run = "test" }' --step '{ run = "build", variant = "hub" }'
#  pipeline 'quick' added to /home/ty/src/lab/pipelines.toml
#  see what it would run: familiar pipeline run quick --dry-run
```

Najpierw jest sprawdzany, a potem dopisywany na końcu pliku; reszta pliku zostaje bez zmian. Projekt bez takiego pliku
dostaje go po twoim „tak”: familiar tworzy `pipelines.toml` i wskazuje go w `familiar.toml`. Plik się zmienił, więc
następne uruchomienie pyta o [zaufanie](#zaufanie).

**Zmiana albo usunięcie pipeline'u:** `familiar pipeline edit NAZWA --step ... [--about OPIS]` (podane kroki
zastępują wszystkie jego kroki) i `familiar pipeline remove NAZWA`, tak jak przy poleceniu
([zmiana polecenia](#zmiana-albo-usunięcie-polecenia)): zmieniają się tylko jego linie, najpierw linie, które się
zmienią, potem pytanie. Inny pipeline, który go uruchamia, to ostrzeżenie. W TUI: `e` i `Delete` w panelu Pipelines.

**Historia.** `familiar pipeline history` pokazuje, jak skończyły się pipeline'y i na którym kroku:

```text
2026-12-15 13:35  check   failed  2m 05s  at step 3, flash node on th1-desk  run.check-2026-12-15T13-33-00
2026-12-15 13:20  builds  ok         41s                                     run.builds-2026-12-15T13-19-49
```

Ostatnia kolumna to ID uruchomienia w archiwum. To jeden plik dla wszystkich profili ([gdzie są
pliki](#gdzie-są-pliki)). Nie ma w nim argumentów, katalogów ani identyfikatorów płytek. Pipeline uruchomiony przez
inny ma swój osobny wpis. To, co pipeline robił z płytką, jest też w [historii płytek](#historia-płytek).

### Uruchomienia pipeline'ów w archiwum

Każde uruchomienie pipeline'u jest zachowywane, bez względu na wynik: co zrobił każdy krok, buildy z jego kroków
i wyjście pozostałych kroków. Uruchomienie nieudane bywa cenniejsze niż udane: pokazuje, gdzie coś poszło nie tak.

```sh
familiar pipeline run check --tag v0.1.0-rc1
#  ...
#  familiar: build node: kept with the run of the pipeline (tag v0.1.0-rc1): build node-2026-12-29T14-02-15
#  ...
#  familiar: pipeline check: kept in the archive (tag v0.1.0-rc1): /home/you/.local/share/familiar/archive/Lab/current/pipelines/check/run.check-2026-12-29T14-02-11
```

- Gdzie: `<archiwum>/<projekt>/<część>/pipelines/<pipeline>/<ID>/`, obok `builds/`, żeby było widać, co zbudowano
  osobno, a co w pipeline'ie. ID to `run.`, nazwa pipeline'u i to, kiedy się zaczął:
  `run.check-2026-12-29T14-02-11`. `run.` odróżnia je od ID buildu.
- Co jest w jednym uruchomieniu:

  | Plik | Co zawiera |
  |---|---|
  | `run.json` | ID, pipeline, wynik, kiedy się zaczął i skończył, ile trwał, profil, projekt, SHA-256 `familiar.toml` i pliku pipeline'ów, wersję familiar, tag oraz każdy krok: jego miejsce (`2`, `2.1`), czym jest, jego wariant i płytkę, jak się skończył, ile trwał, jego log i ID jego buildu. Bez portów i numerów seryjnych. |
  | `builds/<rola>/<wariant>/<ID>/` | Buildy z jego kroków, każdy jak każdy inny build ([archiwum](#zachowane-buildy-archiwum)), ze swoim `build.log`. |
  | `logs/` | Wyjście każdego kroku, który nie zachowuje buildu (monitor, skrypt, polecenie bez `archive_flash`), każda linia z czasem: `02-test.log`, `04-monitor-th1-desk.log`. Zawsze, także bez `save`, i bez limitu rozmiaru. |

- Pipeline uruchomiony przez inny nie ma własnego katalogu: jego kroki są w uruchomieniu tego, który go uruchomił
  (`2.1`, `2.2`).
- Programy z kroków piszą do logu przez potok, nie do terminala, jak przy `--save`: niektóre tracą kolory, a program,
  który o coś pyta, nie dostaje odpowiedzi.
- `--tag TAG` nadaje tag uruchomieniu i każdemu buildowi, który zachowuje ([tagi](#tagi)). `[archive] keep` nie
  dotyczy uruchomień: uruchomienie i jego buildy trafiają do archiwum tylko wtedy, gdy je skopiujesz, albo
  z `--auto-archive`.
- current trzyma ostatnie 25 uruchomień każdego pipeline'u, z ich buildami. Gdy dochodzi kolejne, najstarsze znika,
  a familiar mówi które, z dopiskiem `(it is in the archive)` przy tym, które ma kopię. Buildy z uruchomień nie liczą
  się do 25 buildów roli i wariantu.
- Gdy katalogu archiwum nie da się użyć, familiar pyta raz, przed startem pipeline'u.
- `familiar pipeline history` pokazuje ID uruchomienia na końcu jego linii.

**Do archiwum.** Uruchomienie zostaje w current, dopóki go nie skopiujesz:

```sh
familiar pipeline run check --auto-archive
#  ...
#  familiar: pipeline check: copied to the archive (--auto-archive): /home/you/.local/share/familiar/archive/Lab/archive/pipelines/check/run.check-2026-12-29T14-20-40
familiar archive list --runs
#  check (2, 8.3 MiB):
#    run.check-2026-12-29T14-20-40  ok      5 step(s)  1 build(s)  -  4.2 MiB  archived
#    run.check-2026-12-29T13-40-02  failed  5 step(s)  1 build(s)  -  4.1 MiB  -
familiar archive add run.check-2026-12-29T13-40-02
familiar archive remove run.check-2026-12-29T13-40-02
```

- `--auto-archive` kopiuje uruchomienie do archiwum na jego końcu, bez względu na wynik, sprawdzone jak przy
  `archive add`. Kopia, której nie da się zrobić, to ostrzeżenie z poleceniem, które zrobi ją później; pipeline
  kończy się tak, jak się skończył.
- `archive list --runs` pokazuje uruchomienia według pipeline'u, od najnowszego: ID, wynik, kroki, buildy (oraz
  `N removed` dla buildów, które usunięto), tag, rozmiar i to, czy druga część ma kopię. `--archived` i `--tag` jak
  przy buildach.
- `archive add run.ID` i `archive remove run.ID` kopiują albo usuwają całe uruchomienie, z jego buildami i logami,
  jak przy buildzie. `archive add --tag TAG` kopiuje też uruchomienia z tym tagiem.
- Build z uruchomienia trafia do archiwum tylko razem z nim: `archive add` z jego ID mówi, które uruchomienie
  skopiować. Można go usunąć osobno, z ostrzeżeniem: uruchomienie zachowuje swój wynik i logi, a `archive list
  --runs` liczy ten build jako usunięty.
- `archive list` pokazuje też buildy z uruchomień, z uruchomieniem na końcu linii; `archive flash` (ID albo `latest`)
  i `archive tag` je znajdują. Uruchomienie dostaje tag wtedy, gdy działa: `archive tag` jest dla buildów.
- `archive info` pokazuje uruchomienia każdego pipeline'u, w current i w archiwum.

W TUI uruchomienie pipeline'u jest zachowywane tak samo; `R` na pipeline'ie pyta o jego tag i auto-archive
([buildy w TUI](#buildy-w-tui)).

## 9. Płytki

familiar zna twoje płytki dzięki trzem rzeczom, każda trzymana tam, gdzie pasuje:

| Co | Gdzie | Przykład |
|---|---|---|
| **Typ płytki**: jak familiar rozpoznaje płytkę i skąd bierze się jej identyfikator | `~/.config/familiar/board-types.toml` (piszesz go ty) albo `[[types]]` w konfiguracji projektu | `esp32c6-usb` |
| **Kolekcja**: twoja nazwa płytki, jej typ i identyfikator; jedna dla wszystkich projektów | `~/.config/familiar/boards.toml` (zapisuje go familiar) | `nexus-desk` |
| **Rola**: czym płytka jest w jednym projekcie; role dodatkowe, do zadań od czasu do czasu | `[roles]` i `[extra_roles]` w profilu; role są zdefiniowane w projekcie (`[[roles]]`) albo w profilu (`familiar role add`) | `nexus` |

Dzięki temu jedna płytka może być hubem w jednym projekcie, a węzłem testowym w innym. Płytki, na których
familiar sprawdzono na prawdziwym sprzęcie: [sprawdzone płytki](tested-boards.pl.md).

### Typy płytek

```toml
[familiar]
format = "v1"

[[types]]
name = "esp32c6-usb"
help = "ESP32-C6, built-in USB JTAG/serial"
vid = "303a"                    # identyfikatory producenta i produktu USB, szesnastkowo, jak pokazuje lsusb
pid = "1001"
id = "usb-serial"               # płytka się przedstawia: jej identyfikator to numer seryjny USB
reset = "rts"                   # jak familiar board monitor --reset ją restartuje

[[types]]
name = "ch340"
help = "a board with a CH340 USB-serial chip"
vid = "1a86"
pid = "7523"
id = "ask"                      # nie przedstawia się
id_hint = "esptool.py --port {port} read_mac"               # jak odczytujesz identyfikator
read_id = ["esptool.py", "--port", "{port}", "read_mac"]    # co uruchamia familiar board identify
read_id_resets = true           # odczyt resetuje płytkę (domyślnie: true)
```

| Klucz | Znaczenie |
|---|---|
| `name`, `help` | Nazwa typu (litery, cyfry, `-`, `_`) i jedna linia opisu. |
| `vid`, `pid` | Identyfikatory USB płytki: `lsusb` pokazuje je jako `303a:1001`. Wymagane. |
| `id` | `"usb-serial"`: płytka przedstawia się numerem seryjnym USB (np. wbudowane USB ESP32-C6, gdzie to adres MAC). `"ask"`: nie przedstawia się (np. CH340, CP2102): familiar sam nie odróżni takich płytek. Wymagany. |
| `id_hint` | Jak samodzielnie odczytać identyfikator; `{port}` to port. |
| `read_id`, `read_id_resets` | Polecenie, które uruchamia `familiar board identify`, jako lista argumentów z `{port}`, i to, czy resetuje płytkę. |
| `reset` | Jak `familiar board monitor --reset` restartuje płytkę: `"rts"` (familiar daje impuls na linii RTS portu, tak jak esptool: dla ESP32 i płytek z układem automatycznego resetu) albo polecenie jako lista argumentów z `{port}`, np. `["picotool", "reboot", "-f"]`. Bez tego klucza familiar nie restartuje płytek tego typu. |
| `monitor_port` | Dla płytki z kilkoma portami: numer tego, który otwiera monitor, np. `"04"` ([kilka portów](#kilka-portów-dwa-kable-brak-portu)). |
| `serial_port` | `false`: płytka bez portu szeregowego, np. ST-LINK/V2. Bez tego familiar takiej płytki nie widzi. Domyślnie: `true`. |

Projekt może dostarczyć własne typy (`[[types]]` w swojej konfiguracji), np. płytkę, dla której powstał. Ta sama
nazwa typu w twoim pliku i w projekcie to błąd: zmień nazwę jednego z nich.

### Dodawanie płytek

Płytka, która się przedstawia: podłącz ją i

```sh
familiar board list
#  /dev/ttyACM0: unknown board (Espressif), type esp32c6-usb, id …; add it: familiar board add NAME --port /dev/ttyACM0
familiar board add nexus-desk
familiar board role nexus-desk nexus
familiar board list
#  /dev/ttyACM0: nexus-desk (esp32c6-usb, role nexus)
```

Od tej pory jest rozpoznawana sama, w dowolnym gnieździe USB.

Płytka, która się nie przedstawia: odczytaj jej identyfikator (adres MAC, naklejka, …) ręcznie, jak mówi
`id_hint`, albo przez `familiar board identify PORT`, i podaj go w `--id`:

```sh
familiar board add th1-balcony --port /dev/ttyUSB0 --id 58:e6:c5:00:00:00
```

Gdy taka płytka jest podłączona, `board list` pokazuje, którymi płytkami z kolekcji może być. familiar nigdy sam nie
odczytuje identyfikatora: odczyt resetuje wiele płytek. Płytki nigdy nie są rozpoznawane po gnieździe USB.

**Nazwy.** Nazwa płytki trafia do logów, jej identyfikator nie ([log](#11-log-profilu)). Nie wpisuj więc do nazwy
adresu MAC ani numeru seryjnego: nazwa typu `nexus-desk` czy `th1-balcony` jest bezpieczniejsza. familiar ostrzega,
gdy nazwa wygląda na identyfikator.

### Kilka portów, dwa kable, brak portu

Płytka to jedno urządzenie USB ze wszystkimi swoimi portami, więc płytka z kilkoma portami to jeden wpis, z linią dla
każdego portu:

```sh
familiar board list
#  /dev/ttyACM2 (3 ports): nordic-1 (nrf5340dk, role nrf5340)
#      port 00: /dev/ttyACM0
#      port 02: /dev/ttyACM1
#      port 04: /dev/ttyACM2 (logs, monitor)
#  /dev/ttyACM3 (2 ports): esp-1 (esp32s3-devkitc, role esp32s3)
#      port 00: /dev/ttyACM3 (monitor)
#      port usb/00: /dev/ttyACM4
#  usb:3-6.2: stm-1 (stm32f429i-disc1, role stm32, no serial port)
```

**Port monitora.** Nazwa portu, `/dev/ttyACM2`, może się zmienić; jego numer na płytce, `04`, się nie zmienia:

```sh
familiar board port nordic-1 04 --monitor --name logs    # dla tej płytki
familiar board monitor --board nordic-1                  # otwiera 04
familiar board monitor --board nordic-1 --port 00        # tym razem inny; nazwa też działa: --port logs
```

`monitor_port = "04"` w [typie płytki](#typy-płytek) mówi to dla każdej płytki tego typu; pierwszeństwo ma to, co
jest ustawione dla płytki. Gdy nic nie jest ustawione, familiar pyta, który port. Gdy ustawionego portu nie ma, mówi o
tym i nigdy nie bierze innego. Ten sam port to `{port}` w poleceniu.

**Drugi kabel albo przejściówka USB-UART.** Dla komputera to osobne urządzenie. Wystarczy raz połączyć je z płytką:

```sh
familiar board link esp-1 /dev/ttyACM4 --name usb        # jego port to teraz usb/00 płytki esp-1
familiar board unlink esp-1 usb
```

familiar rozpoznaje to urządzenie w każdym gnieździe. Gdy podłączona jest tylko część płytki, lista pokazuje
`1 of 2 devices`. To, jak przedstawia się USB samego procesora, może zależeć od programu: gdy to samo gniazdo pojawi
się jako nieznane urządzenie, połącz je jeszcze raz pod tą samą nazwą. Przy przejściówce bez własnego numeru seryjnego
familiar ostrzega: każde takie urządzenie zostanie uznane za to.

**Bez portu szeregowego.** familiar widzi taką płytkę tylko wtedy, gdy jej typ ma `serial_port = false`. Jej miejsce na
liście to `usb:...`; można na nią wgrywać, ma rolę i historię, ale nie ma monitora.

### Notatki

Twoja własna krótka notatka o płytce z kolekcji, np. co jest w niej szczególnego:

```sh
familiar board note xiao-2 "luźne gniazdo USB"
familiar board list
#  /dev/ttyACM1: xiao-2 (xiao-esp32c6, role sample); note: luźne gniazdo USB
familiar board note xiao-2 --clear
```

Jedna linia, najwyżej 200 znaków, bez znaków sterujących. Jest zapisana w `boards.toml` razem z płytką, więc jest
taka sama w każdym projekcie. **Notatka nigdy nie trafia do logu**, tylko to, że się zmieniła
(`board note changed: xiao-2`): wpisz w niej, co chcesz. W TUI: Edit note w szczegółach płytki.

### Role

Każda płytka ma w profilu jedną rolę i może mieć role dodatkowe:

```sh
familiar board role xiao-1 nexus                  # jej rola
familiar board role xiao-2 node                   # słabsza płytka ...
familiar board role xiao-2 --add-extra nexus      # ... która od czasu do czasu jest nexusem
familiar board list
#  /dev/ttyACM0: xiao-1 (xiao-esp32c6, role nexus)
#  /dev/ttyACM1: xiao-2 (xiao-esp32c6, role node +nexus)
```

**Płytkę wybiera się po jej roli.** `--role nexus` bierze tylko xiao-1; xiao-2 liczy się dopiero wtedy, gdy o to
poprosisz przez `--extra`:

```sh
familiar run flash hub --role nexus --extra       # xiao-1 albo xiao-2: familiar pyta, która
```

Nie zmieniasz więc roli płytki na jeden test i nie zapominasz potem zmienić jej z powrotem. Rola dodatkowa nigdy
nie jest rolą płytki ani nie występuje na liście dwa razy; żeby zabrać płytce rolę (`--clear`), najpierw zabierz
jej role dodatkowe.

**Jakie są role.** Rolę definiuje projekt, z którym ona przychodzi:

```toml
[[roles]]
name = "nexus"
help = "the hub"
```

albo ty, w profilu:

```sh
familiar role add node "a weaker board, for tests"
familiar role list
#  nexus  the hub
#      from familiar.toml; role of: xiao-1; extra role of: xiao-2
#  node   a weaker board, for tests
#      from profile default; role of: xiao-2
```

Gdy role są zdefiniowane, płytka może mieć tylko je, więc literówka wychodzi od razu (`no role 'nexsu' (roles:
nexus, node); add it: familiar role add nexsu`). Gdy żadna nie jest zdefiniowana, dowolna nazwa. Opis roli to
twój własny tekst, tak jak notatka: nigdy nie trafia do logu.

### Historia płytek

familiar zapisuje, co robił z każdą płytką z kolekcji, więc widać, co i gdzie było na nią ostatnio wgrywane:

```sh
familiar board history
#  2026-12-15 13:20  xiao-2  renamed from spare               profile samples
#  2026-12-15 12:41  xiao-1  flash blinky        failed       Zephyr samples, profile samples
#  2026-12-15 10:05  xiao-1  monitor             interrupted  Weather, profile lab
#  2026-12-15 10:03  xiao-1  flash hub           ok           Weather, profile lab
familiar board history xiao-1 --last 50
familiar board history --this-project
```

- **Jedna historia dla wszystkich profili**, bo płytki są w nich te same. Każda linia podaje projekt i profil, w którym
  to zrobiono.
- **Co w niej jest:** polecenia na płytce, monitor i `board identify`, każde z tym, jak się skończyło; wgranie
  zachowanego buildu z jego ID ([wgranie zachowanego buildu](#wgranie-zachowanego-buildu)); build zachowany przez
  uruchomienie na płytce albo dla niej z `--for` (`build xiao for the board, kept ID`); dodanie, zmiana nazwy
  i usunięcie płytki; zmiana jej roli. Historia idzie za płytką pod nową nazwę.
- **Czego nie ma:** notatek, identyfikatorów, argumentów po `--`, katalogów. Płytka spoza kolekcji nie ma historii.
- familiar wie, co uruchomił, a nie co jest teraz na płytce: od tego czasu mogło ją wgrać inne narzędzie.
- `--this-project` to projekt tego uruchomienia, rozpoznawany po nazwie ([który projekt](#konfiguracja-projektu)).
- To plik na twoim komputerze, `board-history.jsonl` ([gdzie](#gdzie-są-pliki)); `familiar config path history`
  umieszcza go gdzie indziej.

`familiar board list` pokazuje ostatnie polecenie na każdej płytce: `last run: flash blinky (failed), 2026-12-15 12:41`.
W TUI: kolumna Last run, `h` na płytce i menu Boards; historia płytki otwiera się we własnej karcie, gdy zaznaczone
jest pole tab ([buildy w TUI](#buildy-w-tui)).

### Biblioteka

Który projekt ma tę płytkę i gdzie jest użyty tamten czujnik? Biblioteka odpowiada ze wszystkich twoich projektów naraz:

```sh
familiar library
#  boards:
#    xiao-1  xiao-esp32c6  Weather (hub), profile samples (sample)
#    xiao-2  xiao-esp32c6  profile samples (spare, +sample)
#
#  modules:
#    AHT10 sensor    Weather (hub, sensor)
#    SD card reader  Weather (hub)
familiar library xiao-1            # jej role w każdym profilu, kiedy była ostatnio używana
familiar library "AHT10 sensor"    # urządzenia, w których jest, ich dokumenty
```

- **Płytki** to te z twojej kolekcji, z rolami w każdym profilu.
- **Moduły** to części urządzeń z kart projektów ([karta](#karta-projektu)). `AHT10 sensor` i `aht10 sensor` to jeden
  moduł.
- **Które projekty:** te, które wskazują twoje profile (`project` albo `config`), i projekt tego uruchomienia. Projektu
  bez profilu nie widać.
- Biblioteki nikt nie prowadzi ręcznie i niczego ona nie zmienia. Plik, którego nie da się przeczytać, to ostrzeżenie;
  reszta jest pokazywana.

### Wybór płytki

Każde polecenie, które działa na płytce (polecenie z `board = true`, `familiar board monitor`), wybiera ją tak samo:

| Opcja | Która płytka |
|---|---|
| `--board NAZWA` | Płytka z kolekcji o tej nazwie. |
| `--role ROLA` | Płytka z tą rolą w profilu. |
| `--role ROLA --extra` | Także płytka, która ma ją jako rolę dodatkową. |
| `--port PORT` | Płytka na tym porcie, także spoza kolekcji. Także numer portu płytki (`04`, `usb/00`) albo twoja nazwa portu (`logs`), samodzielnie albo z `--board` lub `--role`. |
| brak | Podłączona płytka, gdy jest tylko jedna. |

Gdy pasuje więcej niż jedna płytka, familiar pyta, która. Płytki, która się nie przedstawia, nie da się odróżnić od
innych tego typu, więc familiar za każdym razem pyta, którą płytką z kolekcji jest, chyba że mówi to `--board`.
Bez terminala familiar nigdy nie zgaduje: odmawia i podpowiada, która opcja wybierze płytkę.

### Polecenia na płytce

```toml
[[variants.app]]
name = "hub"
role = "nexus"                  # build tego wariantu jest dla płytek z tą rolą

[[commands]]
name = "flash"
variant = "app"
needs = "{builds}/{app.name}/zephyr/zephyr.bin"
board = true
interrupts = "The board restarts with the new firmware: what runs on it stops."
run = ["west", "flash", "-d", "{builds}/{app.name}", "--esp-device", "{port}"]
```

```sh
familiar run flash hub --role nexus
#  familiar: nexus-desk (role nexus): The board restarts with the new firmware: what runs on it stops.
#  flash hub on nexus-desk (role nexus)? [y/N]
```

Jak wgrywać, decyduje projekt (west, esptool, picotool, openocd, …): familiar wybiera płytkę, ostrzega, pyta i
podaje poleceniu `{port}` albo `{probe}`.

- **Inna rola.** Gdy wariant ma `role`, której płytka nie ma ani jako swojej roli, ani jako roli dodatkowej,
  familiar to mówi („The build node is for il-th1, this board is nexus.”) i pyta. Nie odmawia: decydujesz ty.
  Tak samo przy płytce bez roli („…, this board has no role.”). Polecenie bez wariantów albo takie, którego wariant
  nie ma `role`, może mieć własną `role`: „The command nrf-flash is for nrf5340, this board is nexus.”
- **Zajęty port.** Z portu szeregowego może naraz korzystać tylko jeden program. Przed poleceniem na płytce
  familiar sprawdza, kto ma port otwarty (pokazuje to `familiar board list`: `in use by picocom`). Inny program:
  familiar mówi który i nic nie robi („close it first”). `familiar board monitor` w innym terminalu: familiar
  proponuje go zatrzymać, po twoim „tak”; jego zapisane wyjście zostaje. W samym TUI monitor nie jest zatrzymywany:
  oddaje port poleceniu i wraca po nim ([monitor](#monitor)).
- **Polecenie, które nie mówi, na której płytce działa.** Gdy nie używa żadnej wartości płytki, a podłączona jest też
  inna płytka tego samego producenta USB, familiar ostrzega, że narzędzie może wziąć tamtą.

### Płytki innych producentów z Zephyrem

`west flash` jest taki sam dla każdej płytki; różni się to, po czym narzędzie pod spodem znajduje właściwą:

| Płytka | Co ją wybiera | W poleceniu |
|---|---|---|
| ESP32, przez esptool | port szeregowy | `--esp-device {port}` |
| Nordic DK, przez swój J-Link | numer seryjny programatora | `--runner jlink --dev-id {probe}` |
| STM32F429I-DISCO, przez swój ST-LINK i OpenOCD | numer seryjny programatora | `--runner openocd --cmd-pre-init "adapter serial {probe}"` |

```toml
[[commands]]
name = "flash-jlink"
variant = "board"
needs = "{builds}/{board.name}/zephyr/zephyr.hex"
board = true
interrupts = "The board restarts with the new firmware: what runs on it stops."
run = ["west", "flash", "-d", "{builds}/{board.name}", "--runner", "jlink", "--dev-id", "{probe}"]
```

`{probe}` to numer głównego urządzenia USB płytki, więc przy dwóch podłączonych J-Linkach każda płytka dostaje swój
program. To identyfikator: familiar pokazuje w jego miejscu `{probe}`, także z `--dry-run`. **Samo narzędzie może ten
numer wypisać**, np. `west` przy nieudanym wgraniu: sprawdź takie wyjście albo plik z `--save`, zanim je udostępnisz.
Gdy płytka nie ma takiego numeru albo podłączone jest tylko połączone z nią urządzenie, familiar odmawia.

Przykład [examples/zephyr-boards](../examples/zephyr-boards/familiar.toml) ma to wszystko dla pięciu płytek: XIAO
ESP32-C6, ESP32-S3-DevKitC-1, nRF5340 DK, nRF52840 DK i STM32F429I-DISCO. Jedno polecenie `build`, osobne wgrywanie dla
każdego z trzech sposobów oraz `flash-*-file`, które wgrywają bez west, także zachowany build
([wgranie zachowanego buildu](#wgranie-zachowanego-buildu)); typy płytek i pipeline, który wszystkie buduje, wgrywa
i podgląda. Co trzeba najpierw zainstalować (kompilatory, moduły Zephyra, J-Link, OpenOCD, reguły udev), mówią jego
notatki: `familiar project --notes`. Jego polecenia wgrywania mają `tools`, a warianty `programmer`: daj swoim
płytkom ich narzędzia przez `familiar board tools` ([narzędzia](#które-polecenia-pasują-do-płytki-narzędzia)).

### Wgrywanie bez west: J-Link i OpenOCD

`west flash` potrzebuje katalogu buildu Zephyra. Plik skądkolwiek (z innego systemu budowania, build z archiwum)
wgrywa samo narzędzie. familiar daje mu plik i płytkę; reszta to wiersz poleceń narzędzia.

```toml
[paths]
openocd = "/usr"                # gdzie jest OpenOCD: pod nim bin/openocd i share/openocd/scripts

[[variants.app]]
name = "nrf52840"
device = "nRF52840_xxAA"        # jak JLinkExe -device nazywa układ
programmer = "jlink"

[[variants.app]]
name = "stm32"
device = "board/stm32f429discovery.cfg"   # plik płytki OpenOCD
programmer = "stlink"

[[commands]]
name = "flash-jlink-file"
variant = "app"
needs = "{builds}/{app.name}/app.hex"
board = true
tools = ["jlink"]
interrupts = "The board restarts with the new firmware: what runs on it stops."
run = ["sh", "-c", '''s=$(mktemp --suffix=.jlink) && trap 'rm -f "$s"' EXIT &&
printf 'ExitOnError 1\nr\nloadfile "%s"\nr\ng\nq\n' "$0" > "$s" &&
JLinkExe -device "$1" -if SWD -speed 4000 -USB "$2" -autoconnect 1 -NoGui 1 -CommanderScript "$s"''',
       "{file}", "{app.device}", "{probe}"]

[[commands]]
name = "flash-stlink-file"
variant = "app"
needs = "{builds}/{app.name}/app.hex"
board = true
tools = ["stlink"]
interrupts = "The board restarts with the new firmware: what runs on it stops."
run = ["{openocd}/bin/openocd", "-s", "{openocd}/share/openocd/scripts", "-f", "{app.device}",
       "-c", "adapter serial {probe}", "-c", "program {file} verify reset exit"]
```

```sh
familiar run flash-stlink-file stm32 --dry-run
#  in /home/you/src/lab (board: disco-1 (role stm32)):
#    /usr/bin/openocd -s /usr/share/openocd/scripts -f board/stm32f429discovery.cfg -c 'adapter serial {probe}' -c 'program /home/you/src/lab/build/stm32/app.hex verify reset exit'
```

- **JLinkExe** czyta polecenia tylko z pliku: polecenie zapisuje tymczasowy i usuwa go na końcu (`trap`). Plik ma
  tylko ścieżkę obrazu; numer J-Linka idzie jako `-USB {probe}`, więc przy kilku podłączonych każda płytka dostaje swój
  obraz. `ExitOnError 1`: krok, który się nie uda, kończy JLinkExe błędem, więc familiar widzi nieudane uruchomienie,
  a nie `ok`. Z `--dry-run` to polecenie pokazuje cały swój skrypt, w cudzysłowach.
- **OpenOCD** wybiera programator przez `adapter serial {probe}`. `-f` to plik płytki z wariantu; `program {file}
  verify reset exit` wgrywa, sprawdza i restartuje. Na płytce, na której działający program psuje połączenie, dodaj
  `-c "reset_config srst_only srst_nogate connect_assert_srst"` przed `program`
  ([typowe problemy](#13-typowe-problemy)).
- **`{file}`** to plik z `needs`, a z `familiar archive flash` jego kopia w archiwum
  ([wgranie zachowanego buildu](#wgranie-zachowanego-buildu)). **`{probe}`** to numer seryjny USB płytki: familiar
  pokazuje `{probe}`, a nie numer.
- `device` to klucz wariantu jak każdy inny (`{app.device}`); `programmer` i `tools` mówią, gdy polecenie nie pasuje do
  płytki ([narzędzia](#które-polecenia-pasują-do-płytki-narzędzia)).
- Same narzędzia (J-Link Software, OpenOCD, reguły udev dla programatorów) instalujesz osobno; familiar je uruchamia,
  ale ich nie przynosi. [examples/zephyr-boards](../examples/zephyr-boards/familiar.toml) ma oba dla swoich płytek, z
  OpenOCD z Zephyr SDK.

### Które polecenia pasują do płytki: narzędzia

Płytkę można wgrać na kilka sposobów (west, esptool, JLinkExe, OpenOCD), a płytka ma niektóre narzędzia do tego, nie
wszystkie. Zapisz, które, a familiar powie, gdy polecenie potrzebuje innego:

```toml
[[variants.board]]
name = "stm32"
programmer = "stlink"           # czym wgrywa się jego build: nazwa albo lista

[[commands]]
name = "flash-jlink"
board = true
tools = ["west", "jlink"]       # czego potrzebuje na płytce; tylko w poleceniu z board = true
```

```sh
familiar board tools nordic-1 west jlink     # narzędzia płytki z kolekcji; --clear je zdejmuje
familiar board add nordic-2 --tools jlink    # albo przy dodawaniu
```

- **Płytka pasuje do polecenia**, gdy ma wszystkie jego narzędzia. Płytka bez `tools` albo polecenie bez nich pasuje
  do każdego.
- **Wariant pasuje do polecenia**, gdy któryś z jego `programmer` jest narzędziem polecenia. Wariant bez `programmer`
  pasuje do każdego. `programmer` jest dla familiar, a nie wartością dla kroków: `{board.programmer}` to błąd.
- **Ostrzeżenie, nigdy odmowa.** Przed uruchomieniem na płytce, która nie pasuje, familiar mówi dlaczego i pyta, jak
  przy innej roli: "This board uses jlink; flash-esp needs west, esptool." albo "The variant stm32 is flashed with
  stlink; flash-jlink uses west, jlink." `familiar run POLECENIE --list` oznacza wariant, który nie pasuje, a
  `pipeline run --dry-run` pokazuje ostrzeżenie pod płytką, nie jako problem.
- **W TUI** to, co nie pasuje do podświetlonej płytki, jest wyszarzone, z powodem na końcu opisu; nic nie znika
  ([płytki w TUI](#płytki-w-tui)).
- Nazwy są twoje: litery, cyfry, `-` i `_`. familiar żadnej nie zna; narzędzie płytki, którego nie potrzebuje żadne
  polecenie projektu, daje ostrzeżenie i i tak jest zapisywane (może być dla innego projektu).

### Akcje przerywające pracę płytki

Polecenie z `interrupts`, `familiar board identify` i `familiar board monitor --reset` przerywają to, co działa na
płytce. Każde takie polecenie
najpierw mówi, co się stanie, wykonuje się dopiero po odpowiedzi `y` i zapisuje twoją decyzję w logu jako akcję
użytkownika (np. `user action: flash hub on nexus-desk (role nexus)`), żeby restart nie wyglądał później na
awarię. W skrypcie wymaga `--yes`, inaczej jest odrzucane. `--dry-run` pokazuje płytkę i kroki, nic nie uruchamia.

### Monitor

`familiar board monitor` pokazuje, co płytka wypisuje na swój port szeregowy:

```sh
familiar board monitor --role nexus
familiar board monitor --board th1-balcony --save --duration 12h
```

- Tylko odczyt: nic nie jest wysyłane do płytki. Ctrl+C kończy monitor.
- **Monitor nigdy sam nie restartuje płytki.** Linux przy otwieraniu portu włącza linie DTR i RTS;
  familiar wyłącza je zaraz potem, najpierw RTS, bo wyłączone DTR przy włączonym RTS to reset płytek ESP32. Dzięki
  temu samo otwarcie portu nie restartuje płytki: to, co na niej działa, działa dalej, a monitor pokazuje to, co
  przychodzi od tej chwili.
- Płytka z kilkoma portami: [który z nich otwiera](#kilka-portów-dwa-kable-brak-portu). Płytka bez portu nie ma
  monitora.
- `--baud N`: prędkość portu, domyślnie 115200.
- `--save [PLIK]`, `--duration CZAS`: jak w `familiar run` ([zapisywanie](#zapisywanie-wyjścia)); bez `PLIK` plik
  to `monitor-<płytka>-<data>T<czas>.log`. Bez `--duration` `--save` dostaje ostrzeżenie: monitor sam się nie
  kończy.
- Gdy płytka zniknie (odłączona albo jej USB się zrestartuje), monitor kończy się kodem 1, chyba że podasz
  `--reconnect` (niżej).

**`--reset`: płytka się restartuje.** Żeby zobaczyć start płytki od pierwszej linii, podaj `--reset`. Wtedy familiar
**restartuje płytkę**, a to, co na niej działa, zatrzymuje się. Dzieje się to tylko na twoje żądanie, tak, jak mówi
`reset` typu płytki ([typy płytek](#typy-płytek)):

- `reset = "rts"`: familiar najpierw otwiera port, potem restartuje płytkę, więc monitor pokazuje start od pierwszej
  linii;
- polecenie: rusza najpierw, potem familiar otwiera port (pierwsze linie startu mogą umknąć).

Jak każda akcja przerywająca pracę płytki, `--reset` najpierw mówi, co się stanie, i pyta (`--yes` w skrypcie), a
w logu zapisuje `user action: reset of <płytka> for the monitor`. Typ płytki bez `reset` jest odrzucany: familiar
nie zgaduje, jak zrestartować płytkę.

```sh
familiar board monitor --role nexus --reset
#  familiar: nexus-desk (role nexus): --reset: familiar restarts the board right after it opens the port: what runs
#  on the board stops, and the monitor shows its start from the first line.
#  Monitor with a reset on nexus-desk (role nexus)? [y/N]
```

**`--reconnect`: monitor czeka na płytkę.** Bez tej opcji monitor się kończy, gdy płytka zniknie: przez kabel albo reset
płytki, której USB jest w samym procesorze. Z nią monitor czeka i działa dalej, gdy płytka wróci, na dowolnym porcie:

```sh
familiar board monitor --board th1-balcony --reconnect --save     # czeka, ile trzeba
familiar board monitor --board th1-balcony --reconnect 10s        # za każdym razem najwyżej 10 sekund
#  familiar: monitor: th1-balcony (role node) went away: waiting for it, at most 10s (Ctrl+C ends it)
#  familiar: monitor: th1-balcony (role node) is connected again on /dev/ttyACM1, after 1.2 s
```

- **Czas to limit jednej przerwy.** Nie mówi, jak często familiar szuka płytki, ani jak długo działa cały monitor (to
  `--duration`, który biegnie także w czasie czekania). Po każdej przerwie liczy się od nowa.
- Bez czasu: `[monitor] reconnect` z [config.toml](#konfiguracja-użytkownika-configfamiliarconfigtoml) albo bez limitu.
  Samo to ustawienie nie włącza czekania w wierszu poleceń: podaj `--reconnect`.
- Gdy płytka nie wróci na czas, kod wyjścia to 1; po `--duration` 4, jak zawsze.
- Portu szuka tylko komputer, dziesięć razy na sekundę; do płytki nic nie jest wysyłane. Port jest w tym czasie wolny,
  więc można wgrać program na płytkę.
- Wyjście trafia dalej do tego samego pliku. Przerwę oznaczają dwie linie: `--- familiar: the board went away ---` i
  `--- familiar: connected again after 1.2 s ---`.
- **To, co płytka wypisze, zanim jej port znów jest otwarty, przepada**, często pierwsze linie startu. Żeby zobaczyć
  cały start, użyj `--reset`. Płytka z osobnym układem USB-UART zwykle nie traci portu przy resecie, więc przerwy
  nie ma.
- Płytka jest rozpoznawana po numerze seryjnym USB. Taka, która się nie przedstawia, tylko po porcie: każda płytka na
  tym porcie jest brana za nią.

W TUI czeka tak każdy monitor. Oddaje też swój port innej akcji w TUI, np. wgrywaniu, i wraca, gdy się skończy. Monitor,
który jest krokiem [pipeline'u](#pipeliney), nie czeka: gdy płytka zniknie, krok się nie udaje.

Monitor, który dekoduje awarie (np. `west espressif monitor`), potrzebuje builda, który działa na płytce; to
polecenie projektu z `board = true` i `endless = true`. **`west espressif monitor` zawsze restartuje płytkę przy
starcie** (nie ma opcji, żeby zostawić ją działającą), więc takie polecenie potrzebuje `interrupts`, które to mówi:

```toml
[[commands]]
name = "monitor-decode"
variant = "app"
needs = "{builds}/{app.name}/zephyr/zephyr.elf"
board = true
endless = true
interrupts = "The monitor of Espressif restarts the board when it starts: what runs on the board stops."
shell = true
run = 'cd "{builds}/{app.name}" && west espressif monitor -p "{port}" --enable-address-decoding -e "{builds}/{app.name}/zephyr/zephyr.elf"'
```

## 10. TUI

TUI to okno w terminalu nad tym samym familiar: te same profile, pliki konfiguracji, płytki, zaufanie, ostrzeżenia i log
co w wierszu poleceń. Wymaga Textual ([instalacja](#2-instalacja)).

```sh
familiar tui     # albo samo familiar, z [familiar] mode = "tui" w konfiguracji użytkownika
familiar cli     # pomoc wiersza poleceń, także z mode = "tui"
```

### Pierwsze kroki w TUI

Uruchom je w katalogu projektu. Aktywny jest panel Commands, więc klawisze działają od razu:

1. Strzałki w górę i w dół wybierają polecenie. Pod nim są jego warianty: Tab przechodzi do nich, można też kliknąć.
2. Dla polecenia, które działa na płytce, wybierz płytkę w panelu Boards po lewej.
3. `d` pokazuje, co by ruszyło, i nic nie uruchamia.
4. `r` uruchamia. familiar zadaje te same pytania co w terminalu; wyjście pojawia się w kaflu na dole.
5. `m` otwiera monitor podświetlonej płytki, w osobnym kaflu.
6. `s` zatrzymuje to, co działa w wybranym kaflu, `x` zamyka kafel, `q` kończy TUI.

`F2` otwiera menu, a `F1` pokazuje wszystkie klawisze. Wszystko działa też myszą: kliknięcie wybiera, podwójne
kliknięcie pokazuje szczegóły.

### Okno

**Pasek na górze:**

- `≡ Menu` ([menu](#menu)).
- Karty: `0: Main` z panelami i pozostałe, jeśli są ([kafle i karty](#kafle-i-karty)).
- Po prawej: profil (kliknięcie go przełącza), projekt (kliknięcie go pokazuje), liczba podłączonych płytek i liczba
  działających akcji. W wąskim oknie część z nich znika.

**Panele**, w karcie Main:

- **Boards**, po lewej: nazwa, rola, port, ostatnie uruchomienie, początek notatki i typ, w sekcjach: connected, busy,
  unknown, not connected. Przy porcie zajętej płytki jest to, co go używa: `ttyACM0  picocom` to inny program,
  `ttyACM0  monitor here` to akcja tego TUI. Płytka z kilkoma portami albo połączonymi urządzeniami ma strzałkę `▸`:
  strzałka w prawo albo kliknięcie w `▸` otwiera wiersz dla każdego portu, strzałka w lewo je zamyka. `(3)` po nazwie to
  liczba portów, a `(1/2)` mówi, że jedno z dwóch urządzeń płytki nie jest podłączone.
- **Builds**, pod Boards: buildy z current, w All, Single i Pipelines (`B`) ([buildy w TUI](#buildy-w-tui)).
- **Po prawej jeden z trzech**, zmieniany przez `c` albo kliknięcie w tytuł:
  - **Commands** w swoich grupach ([grupy](#grupy)), a pod nimi **Variants**: co jest zbudowane (czas, rozmiar) albo
    gotowe; to, co nie pasuje do podświetlonej płytki (jej narzędzia) albo do polecenia (`programmer` wariantu), jest
    wyszarzone, z powodem na końcu opisu, a tytuł mówi, która to płytka: `· for nordic-1 (jlink)`
    ([narzędzia](#które-polecenia-pasują-do-płytki-narzędzia));
  - **Scripts**: ostatnio używane, potem każdy katalog ([skrypty](#skrypty)); pod nimi to, co podświetlony skrypt mówi o
    sobie;
  - **Pipelines**: każdy z tym, jak się ostatnio skończył, a pod nimi jego kroki ([pipeline'y](#pipeliney)).

**Wyjście**, na dole: kafel dla każdego uruchomienia, próby na sucho i monitora.

**Co i kiedy jest czytane od nowa.** Płytki są czytane same co `[tui] boards_refresh` (2 sekundy, gdy nie jest
ustawione). `F5` czyta też to, co jest zbudowane, skrypty i to, jak ostatnio skończyły się pipeline'y. **Po ręcznej
zmianie pliku konfiguracji** (`familiar.toml`, `pipelines.toml`, profil) `F5` nie wystarczy: wybierz Settings → Check
the configuration. Czyta pliki od nowa i TUI od razu ich używa; gdy plik jest błędny, pokazuje dlaczego i działa dalej z
tym, co miało.

### Menu

Otwiera je `F2` albo kliknięcie. Strzałki w górę i w dół wybierają, w prawo albo Enter wchodzi, w lewo wraca, Esc
zamyka.

| Menu | Pozycja | Co robi |
|---|---|---|
| Project | Show the project | Karta projektu ([niżej](#projekt-i-biblioteka)). |
| | Create a configuration | Nowy `familiar.toml`, jak `familiar config init`. |
| | New command | Okno, które dodaje polecenie ([niżej](#nowe-polecenie-w-tui)). |
| | Edit the command, Remove the command | Podświetlone polecenie, tak jak `e` i `Delete` w panelu Commands. |
| | New pipeline | Okno, które tworzy pipeline ([niżej](#skrypty-i-pipeliney-w-tui)). |
| | Edit the pipeline, Remove the pipeline | Podświetlony pipeline, tak jak `e` i `Delete` w panelu Pipelines. |
| | Outputs (list, remove) | Katalogi utworzone przez polecenia, do zaznaczenia i usunięcia. |
| | Builds | Buildy i uruchomienia z current i z archiwum (`b`, [niżej](#buildy-w-tui)). |
| Profile | Show the profile | Dlaczego został wybrany, jego pliki, log i ścieżki. |
| | Switch profile | Inny profil, tylko dla tego okna (`p`). |
| | Create a profile | Jak `familiar profile create`; potem pyta, czy się na niego przełączyć. |
| Roles | Show the roles | Każda rola, co znaczy i które płytki ją mają. |
| | Add a role, What a role means, Remove a role | Role profilu. Role projektu zmienia się w jego pliku. |
| Boards | History | Co robiono ze wszystkimi płytkami i jak skończyły się pipeline'y. |
| Library | | Twoje płytki i moduły ze wszystkich twoich projektów ([niżej](#projekt-i-biblioteka)). |
| View | Refresh, Zoom the output, Move the output to a tab, Close what ended, Scripts, pipelines | To samo co `F5`, `z`, `t`, `X`, `c`. |
| | Rename the tab | Nowa nazwa pokazanej karty (nie dla Main). |
| | Outputs in tabs, or in Main | Nowe wyjście w karcie dla każdego polecenia i wariantu albo znowu w Main; zapisane w `config.toml` (`[tui] outputs`). |
| Settings | Paths | Każdy katalog używany przez familiar, gdzie jest ustawiony, i jego zmiana. |
| | Check the configuration | Czyta pliki konfiguracji od nowa i je pokazuje, jak `familiar config check`. |
| | Trust the configuration | Jak `familiar config trust`. |
| | Check the setup (doctor) | Jak `familiar doctor`. |
| Help | Keys, About familiar | Wszystkie klawisze (`F1`); wersja i licencja. |
| Quit | | Jak `q`. |

### Klawisze

Klawisze działające na podświetlonym wierszu (`r`, `R`, `d`, `m`, `M`, `o`, `a`, `h`, `c`, `Delete`, a w panelu
Builds `Spacja`, `t`, `f`) nic nie robią, gdy paneli nie widać: w innej karcie niż Main albo przy powiększonym kaflu.

| Klawisz | Co robi |
|---|---|
| **Ogólne** | |
| `q` | Kończy TUI. Gdy działają akcje, pyta raz, czy zatrzymać je wszystkie; gdy otwarte są kafle albo widoki w karcie, też pyta: to, co pokazują, znika. |
| `F1`, `F2`, `F5` | Klawisze; menu; odświeżenie. |
| `p` | Przełącza profil tego okna (nie w trakcie działania akcji). |
| `Ctrl+P` | Paleta poleceń. **Pochodzi z Textual**, biblioteki, z której zrobione jest TUI, tak samo jak jej polecenia (Theme, Keys, Maximize, Screenshot, Quit) i wszystkie schematy kolorów; familiar nic do niej nie dodaje. familiar tylko zapamiętuje schemat wybrany przez Theme: TUI startuje z nim następnym razem ([`[tui] theme`](#konfiguracja-użytkownika-configfamiliarconfigtoml)). |
| `Tab`, `Shift+Tab` | Następny element, poprzedni. |
| `Enter`, podwójne kliknięcie | Szczegóły płytki, polecenia, skryptu albo pipeline'u. |
| `Esc` | Zamyka menu albo okno. |
| **Uruchamianie** | |
| `c` | Po prawej Commands, potem Scripts, potem Pipelines. |
| `r` | Uruchamia podświetlone polecenie (jego podświetlony wariant, na podświetlonej płytce), skrypt albo pipeline. |
| `R` | Uruchamia polecenie albo skrypt z opcjami (Shift+r); pipeline z jego tagiem i auto-archive. |
| `d` | Próba na sucho: co by ruszyło, w nowym kaflu; nic nie rusza. |
| `e` | Zmienia podświetlone polecenie albo pipeline: jego okno, wypełnione ([niżej](#nowe-polecenie-w-tui)). |
| `Delete` | W panelach Commands i Pipelines: usuwa podświetlony wpis z jego pliku (najpierw pyta). |
| `s` | Zatrzymuje akcję wybranego kafla, tak jak Ctrl+C w terminalu. |
| **Płytki** | |
| `→`, `←` | Otwierają i zamykają porty płytki, która ma ich kilka. W wierszu portu `m` i `o` otwierają ten port; pozostałe klawisze działają na całej płytce. |
| `m` | Monitor podświetlonej płytki; nigdy nie restartuje płytki. |
| `M` | Monitor, a najpierw restart płytki, po twoim „tak”, jak `--reset` (Shift+m). |
| `o` | Monitor z opcjami. |
| `a` | Dodaje podświetloną nieznaną płytkę do twojej kolekcji. |
| `h` | Historia podświetlonej płytki. |
| `Delete` | Usuwa podświetloną płytkę z twojej kolekcji (najpierw pyta). |
| **Buildy** | |
| `b` | Okno Builds: buildy i uruchomienia z current i z archiwum. |
| `B` | Następna zakładka panelu Builds: All, Single, Pipelines (Shift+b). |
| `Spacja` | W panelu Builds (gdy ma fokus) i w oknie Builds: zaznacza podświetlony build albo uruchomienie, albo zdejmuje zaznaczenie. Tam działają też `a`, `Delete`, `t` i `f` poniżej. |
| `a`, `Delete` | Kopiuje zaznaczone (gdy żadne: podświetlone) do archiwum; usuwa je (najpierw pyta). |
| `t`, `f` | Tag podświetlonego buildu; wgrywa go na podświetloną płytkę. |
| **Widok** | |
| `0` do `9` | Pokazuje kartę z tym numerem. |
| `z` | Wybrany kafel w całym oknie; znowu `z`: powrót. |
| `t` | Przenosi wybrany kafel do innej karty albo do nowej. |
| `x`, `X` | Zamyka wybrany kafel, a na karcie widoku widok i jego kartę; zamyka wszystkie zakończone kafle karty (Shift+x). |

### Uruchomienia w TUI

- **Te same pytania co w terminalu**, jako okna: zaufanie, co stanie się z płytką, który wariant. Aktywne jest `No`, a
  `Esc` to „nie”, jak `[y/N]` w terminalu; `y` to „tak”.
- **Kilka akcji naraz**, np. monitor na każdej płytce i build, ale nie ta sama dwa razy
  (`monitor xiao-1 is running: wait until it ends`). Ich pytania przychodzą po kolei, każde z akcją, która pyta:
  `asked by: run flash hello_world on xiao-1`.
- **Z opcjami** (`R` dla uruchomienia, `o` dla monitora): argumenty po `--`, zapis wyjścia, czas, po którym się
  zatrzyma; dla monitora także restart na początku. Okno pamięta je dla tego polecenia, skryptu albo płytki do
  zamknięcia TUI. Puste pole argumentów oznacza brak argumentów, a nie `default_args`. Polecenie, które
  zachowuje swój build, ma też pole tag; pipeline: swój tag i auto-archive ([buildy w TUI](#buildy-w-tui)).
- **Programy nie dostają wejścia.** Skrypt, który o coś pyta, trzeba uruchomić w terminalu.
- **Znak na kaflu** mówi, co się dzieje: `…` działa, `↻` czeka na płytkę, `✓` zrobione, `✗` nieudane, `■` zatrzymane.
- Kafel trzyma ostatnie 10 000 linii. Żeby mieć całe wyjście, zapisz je do pliku ([zapisywanie](#zapisywanie-wyjścia)).
- **Enter na poleceniu** pokazuje jego kroki tak, jak są zapisane w pliku, i każdy używany katalog z miejscem, które go
  podaje.

### Monitor w TUI

To ten sam monitor co w wierszu poleceń ([monitor](#monitor)), z prędkością 115200. Dwie rzeczy robi sam:

- **Czeka na swoją płytkę.** Gdy płytka zniknie (kabel, restart), kafel dostaje `↻`, a monitor działa dalej, gdy płytka
  wróci. Jak długo najwyżej czeka, mówi `[monitor] reconnect` z
  [config.toml](#konfiguracja-użytkownika-configfamiliarconfigtoml); gdy nie jest ustawione, nie ma limitu.
- **Oddaje port innej akcji.** Gdy wgrywasz program na płytkę, której monitor działa w tym TUI, familiar mówi o tym
  przed pytaniem: `The port is used here by monitor xiao-1: it will wait, and go on when this ends.` Po wgraniu monitor
  działa dalej w tym samym kaflu, także gdy wgranie się nie udało. Przy pipelinie czeka na koniec całego pipeline'u.

`s` kończy monitor na dobre, także w czasie czekania. Pierwsze linie, które płytka wypisze po wgraniu, mogą przepaść, bo
monitor wraca chwilę później; cały start pokazuje `M`.

Port oddaje tylko monitor. Gdy używa go inna akcja, np. wgrywanie, druga jest odrzucana:
`port ... is in use here by ...: wait until it ends`. `familiar board monitor` w innym terminalu jest zatrzymywany, po
twoim „tak”, i nie wraca.

### Kafle i karty

- **Kafel** to wyjście jednej akcji. Wybiera go kliknięcie (albo Tab) i na nim działają `s`, `x`, `t`, `z`: jego ramka
  ma inny kolor. Strzałki, Page Up i Page Down go przewijają. Kafel można zamknąć dopiero, gdy jego akcja się skończy.
- **Karta** to grupa kafli. `0: Main` ma panele i jest zawsze. Pozostałe, najwyżej dziewięć, mają na kafle całe okno i
  znikają po zamknięciu ostatniego.
- **`t` przenosi kafel** do innej karty albo do nowej, np. `monitors`; to, co w nim działa, działa dalej. Nazwa może być
  pusta: wtedy karta ma tylko numer.
- **Kropka** przy karcie: coś w niej działa. Czerwona: coś się nie udało; miga, dopóki tam nie przejdziesz.
- **Wyjścia w kartach** (View → Outputs in tabs, or in Main): nowe wyjście trafia do karty swojego polecenia i
  wariantu, po jednej dla każdego, a ty zostajesz tam, gdzie jesteś. Zapisuje to `[tui] outputs` w config.toml.
- **Widok w karcie:** Builds, historia i biblioteka we własnej karcie ([buildy w TUI](#buildy-w-tui)). `t` nie
  przenosi tam kafla; `x` albo Esc ją zamyka.
- Przejście do innej karty ani powiększenie niczego nie zatrzymuje.

### Skrypty i pipeline'y w TUI

**Skrypty** (`c`): `r` uruchamia podświetlony, `R` z argumentami i opcjami, `d` pokazuje, co by ruszyło. Gdy panel jest
pusty, bo żaden katalog nie jest ustawiony, podaj go w Settings → Paths, `+ new path`, z nazwą `scripts`.

**Pipeline'y** (znowu `c`): `r` uruchamia podświetlony po jednym pytaniu, `R` z jego tagiem i auto-archive, `d`
pokazuje każdy krok i jego płytki. Enter pokazuje, co uruchamia każdy krok, i historię pipeline'u.

Pipeline ma swoją kartę. Jeden kafel pokazuje cały przebieg, a na końcu podsumowanie. Kroki, które działają naraz
(`parallel`), mają też kafel na każdą płytkę albo pipeline. `s` na dowolnym z tych kafli zatrzymuje cały pipeline.

**Nowy pipeline:** Project → New pipeline.

1. Podaj nazwę i to, co pipeline robi.
2. **Add step** i wybierz, co robi krok: polecenie, monitor, skrypt albo inny pipeline. Strzałki w lewo i w prawo
   zmieniają zakładkę, Enter wybiera.
3. Wypełnij pola: wariant, płytkę, argumenty, czasy, zapis wyjścia. **Wybierasz płytkę, ale do pliku trafia jej rola**:
   krok ruszy na każdej podłączonej płytce z tą rolą, a okno je wymienia. Płytki bez roli nie ma na liście.
4. `start together with the step before` łączy krok z poprzednim w jedną grupę (`parallel`); lista pokazuje go z `+`.
5. Enter zmienia krok, Delete go usuwa, przyciski Up i Down go przesuwają.
6. **Save** wszystko sprawdza, pokazuje, co zostanie zapisane, i pyta. Przy błędzie okno zostaje, ze wszystkim, co w nim
   jest.

**Zmiana pipeline'u:** `e` w panelu Pipelines, Edit w jego szczegółach albo Project → Edit the pipeline: to samo okno
z jego krokami; nazwa zostaje. Save pokazuje linie, które się zmienią, i pyta. `Delete` go usuwa, po pytaniu.

Pipeline'y, które już są w pliku, zmienia się ręcznie ([pipeline'y](#pipeliney)).

### Nowe polecenie w TUI

Project → New command albo New command w szczegółach płytki (wtedy okno zaczyna od wgrywania):

1. Podaj nazwę, [grupę](#grupy), w której polecenie jest na liście, i to, co robi. Przy pustej grupie build trafia do
   `build`, a wgrywanie do `flash`. **Role**: rola płytki, dla której jest polecenie (`role`), `(no role)` albo
   `+ new role`, która definiuje nową rolę w profilu, razem z poleceniem, po twoim „tak”. Gdy projekt ma
   `[[roles]]`, tylko jego role, bez `+ new role`. Ze szczegółów płytki okno zaczyna od roli tej płytki.
2. Wybierz `build`, `flash` albo `other`. Wgrywanie ma jeszcze jedno pole: co stanie się z płytką. familiar pokazuje to
   i pyta przed każdym uruchomieniem.
3. Wklej polecenie tak, jak działa w terminalu, także w kilku liniach zakończonych `\`. Okno mówi, w którym katalogu
   ruszy. **Insert {port}** i **Insert {probe}** wstawiają wartość płytki w miejscu kursora: port dla esptool, numer
   programatora dla J-Linka i ST-Linka.
4. **Save** sprawdza polecenie, pokazuje, co zostanie zapisane, razem z ostrzeżeniami, i pyta. Przy błędzie okno
   zostaje, ze wszystkim, co w nim jest.

Pod spodem nie ma powłoki, więc `|`, `&&`, `>` albo `$NAZWA` poza pojedynczymi cudzysłowami są odrzucane: takie
polecenie wpisz w pliku, z `shell = true`. Reszta jest taka jak w wierszu poleceń
([dodawanie polecenia](#dodawanie-polecenia)).

**Zmiana polecenia:** `e` w panelu Commands, Edit w jego szczegółach albo Project → Edit the command: to samo okno,
wypełnione; nazwa zostaje, a pusta grupa to brak grupy. **Save** pokazuje linie, które się zmienią (`-`, `+`), i
pyta; gdy nic się nie zmienia, okno to mówi. Polecenie z kilkoma krokami albo z powłoką zmienia się w pliku.
`Delete` je usuwa, po pytaniu; pipeline, który je uruchamia, to ostrzeżenie
([zmiana polecenia](#zmiana-albo-usunięcie-polecenia)).

### Płytki w TUI

- **Szczegóły** (Enter): nazwa, typ, role, notatka, narzędzia, stan, port, producent, identyfikatory USB, ostatnie
  uruchomienie i sposób rozpoznawania płytki. **Identyfikator jest ukryty:** Show id (`i`) pokazuje go tylko w tym
  oknie, a log dostaje `board id shown on screen: NAZWA`, bez identyfikatora. Z `--debug` jest widoczny od razu.
- **Przyciski w szczegółach:** Set role, Extra roles (tylko dla płytki, która ma rolę), Edit note, Rename, Remove,
  History, Tools (narzędzia płytki rozdzielone spacją, np. `west jlink`; puste pole je zdejmuje), New command
  ([wyżej](#nowe-polecenie-w-tui)). Po zmianie nazwy role we wszystkich profilach idą za nią. Remove najpierw pyta.
- **Ports** (dla płytki z kilkoma portami albo połączonymi urządzeniami): wybierz port, żeby nadać mu nazwę albo zrobić
  z niego port monitora, albo odłącz urządzenie od płytki.
- **Link with a board** (w szczegółach nieznanej płytki): drugi kabel albo przejściówka staje się częścią płytki, którą
  już masz ([dwa kable](#kilka-portów-dwa-kable-brak-portu)).
- **Nowa rola tam, gdzie wybiera się rolę:** `+ new role` na końcu listy pyta o jej nazwę i opis, a płytka ją dostaje.
- **Dodanie płytki** (`a` albo w szczegółach): jej nazwa i rola z listy, a gdy pasuje kilka typów, także typ; pod rolami
  narzędzia, które ma, rozdzielone spacją (dochodzi się tam Tabem; może zostać puste). Przy płytce, która się nie
  przedstawia, jest też pole na jej identyfikator. **Read id** (gdy jej typ ma `read_id`) go odczytuje: to przerywa
  pracę płytki, więc najpierw pyta, a potem pokazuje w oknie to, co wypisał program ([dodawanie
  płytek](#dodawanie-płytek)).
- **Historia** (`h`): co robiono z płytką w tym projekcie, a w drugiej zakładce we wszystkich, po 100 ostatnich wpisów
  ([historia](#historia-płytek)).

### Buildy w TUI

Buildy i uruchomienia, które familiar zachowuje ([archiwum](#zachowane-buildy-archiwum)), są w dwóch miejscach: w
panelu Builds pod Boards i w oknie Builds.

**Panel Builds** pokazuje buildy z current, pogrupowane według roli i wariantu, od najnowszego: ID, polecenie, wynik,
tag, rozmiar, Run (w All i Pipelines: uruchomienie, z którego jest build pipeline'u) i Archived (`yes`, gdy archiwum
ma kopię). Ma trzy zakładki: `B` przechodzi do następnej, można też kliknąć jej nazwę w tytule.

- **All:** każdy build z current.
- **Single:** buildy zachowane poza pipeline'ami.
- **Pipelines:** buildy z uruchomień pipeline'ów, z ich uruchomieniem.

Single i Pipelines pokazują buildy zaznaczonej płytki z twojej kolekcji: zachowane przez uruchomienie na niej,
zachowane dla niej (`--for`) albo wgrane na nią z archiwum. Tytuł kończy się jej nazwą. Gdy żadna taka płytka nie jest
zaznaczona, pokazują wszystkie buildy.

**Okno Builds** (`b` albo Project → Builds) ma cztery zakładki: Current builds, Current runs, Archive builds, Archive
runs. Każda pokazuje, ile zawiera. Nad nimi jest jedna linia: wyszukiwanie, only failed, pole tab (niżej) i na końcu
Close. Historia i biblioteka mają na górze taką samą linię. Pod nią linia mówi, ile zajmują current i archiwum, ile
każde ma buildów i uruchomień, i ile wolnego miejsca jest na dysku:
`current: 12.4 MiB, 3 build(s), 1 run(s) · archive: 4.1 MiB, 1 build(s), 0 run(s) · free: 117.2 GiB`. Jest
odczytywana na nowo po kopii, usunięciu i zmianie tagu.

- `/` przechodzi do wyszukiwania. Zostają wiersze, które mają ten tekst, we wszystkich zakładkach: ID, rola, nazwa
  płytki z tą rolą, wariant, polecenie, wynik, tag, pipeline.
- **only failed** zostawia te, które nie skończyły się dobrze.
- Strzałki w górę i w dół wybierają wiersz, w lewo i w prawo zakładkę.
- **Enter** pokazuje, co zawiera build albo uruchomienie: ID, tag, polecenie, wynik, czas, rozmiar, kroki i pliki.
  **Show the log** pokazuje koniec logu. Przy uruchomieniu **Show a log** pyta, którego kroku.

**Klawisze w panelu i w oknie:**

- **Spacja** zaznacza wiersz albo zdejmuje zaznaczenie (`●`).
- **`a`** kopiuje zaznaczone buildy (gdy żaden nie jest zaznaczony: ten podświetlony) do archiwum, jak
  `familiar archive add`. Te, które już są w archiwum, są pomijane.
- **`Delete`** je usuwa, po pytaniu z listą i ich rozmiarem. W current, gdy któryś nie ma kopii w archiwum, **Copy to
  the archive first** najpierw je kopiuje, a potem usuwa.
- **`t`** zmienia tag podświetlonego buildu; pusty tag go zdejmuje. Uruchomienie dostaje tag wtedy, gdy działa
  ([tagi](#tagi)).
- **`f`** wgrywa podświetlony build na płytkę zaznaczoną w panelu Boards, poleceniem, które może go wgrać. Gdy może
  kilka, familiar pyta które; to, które nie pasuje do płytki albo do buildu, ma powód po nazwie i też można je wybrać.
  Przedtem padają te same pytania co przy `familiar archive flash` ([wgranie zachowanego
  buildu](#wgranie-zachowanego-buildu)). Okno się zamyka, a wyjście jest w kaflu w Main (przy wyjściach w kartach: w
  karcie jego polecenia).

`t` i `f` działają na jednym buildzie. Gdy są zaznaczone wiersze, i tak biorą podświetlony i o tym mówią.

**Zachowanie buildu:**

- **`r` na poleceniu, które zachowuje swój build** i nie działa na żadnej płytce, przy zaznaczonej płytce z twojej
  kolekcji, zachowuje build dla tej płytki, tak jak `--for`. Kafel ma w tytule `for PŁYTKA`.
- **`R`** na takim poleceniu ma też pole tag.
- **`R` na pipeline'ie** pyta o tag uruchomienia i o to, czy na końcu skopiować je do archiwum (auto-archive).
  **Dry run** pokazuje, co by uruchomił.

**We własnej karcie:** okno Builds, historia (`h` na płytce albo menu Boards → History) i biblioteka mają w linii na
górze pole **tab**. Oznacza ono: zawsze otwieraj w nowej karcie. Gdy jest zaznaczone, od tej pory otwierają się we
własnej karcie, a nie nad panelami. familiar zapisuje
to w [config.toml](#konfiguracja-użytkownika-configfamiliarconfigtoml) (`[tui] views_in_tab`). Każde ma jedną kartę:
otwarte ponownie, np. historia innej płytki, pojawia się w niej zamiast poprzedniego, z odczytanymi na nowo danymi.
Otwarte z innego okna, np. ze szczegółów płytki, nadal pojawiają się w oknie, tak samo gdy nie ma już wolnego numeru
karty. `x` albo Esc zamyka kartę.

### Projekt i biblioteka

- **Project → Show the project** albo kliknięcie projektu na górze: karta projektu ([karta](#karta-projektu)) w
  zakładkach: przegląd, urządzenia, części, role i płytki, dokumenty, notatki. Pustej zakładki nie widać. Enter na
  urządzeniu pokazuje jego części i rysunek połączeń; szeroki rysunek przewijają strzałki w lewo i w prawo.
- **Project → Create a configuration** pyta o katalog i tworzy w nim `familiar.toml`. Gdy to TUI działa już z innym
  plikiem, proponuje utworzenie profilu dla nowego.
- **Project → Outputs** wypisuje katalogi utworzone przez polecenia, z rozmiarem. Zaznacz te do usunięcia; najpierw
  pyta. Nie w trakcie działania polecenia; monitor nie przeszkadza.
- **Library** ([biblioteka](#biblioteka)): zakładki Boards i Modules, a na górze jedna linia: wyszukiwanie, pole tab
  ([we własnej karcie](#buildy-w-tui)) i Close. `/` przechodzi do wyszukiwania, które szuka w obu; Enter wraca do
  listy. Nazwa każdej zakładki mówi, ile znaleziono. Strzałki w górę i w dół wybierają, w lewo i w prawo zakładkę,
  Enter pokazuje, gdzie to jest używane. Zakładka Warnings jest tylko wtedy, gdy jakiegoś pliku nie da się
  przeczytać.

### Profile i ustawienia

- **Switch profile** (`p`): inny profil tylko dla tego okna; inne okna i terminale zostają przy swoich. Nie w trakcie
  działania akcji. `--config` i `--path` z uruchomienia nie przechodzą dalej: decyduje nowy profil. Log każdego z
  profili dostaje wpis o przełączeniu.
- **Settings → Paths**: każdy katalog z miejscem, które go ustawia. Enter zmienia, `+ new path` dodaje. `save` i
  `history` są dla wszystkich profili (`config.toml`) i nie zmieniają się w trakcie działania akcji; pozostałe są dla
  tego profilu. Katalog musi istnieć; puste pole usuwa to, co było ustawione. TUI używa zmiany od razu.
- **Check the configuration** i **Check the setup (doctor)** najpierw czytają pliki konfiguracji od nowa, więc nie w
  trakcie działania akcji.

### Wiersz poleceń i TUI

Pod oboma jest ten sam rdzeń, więc zasady, pytania i log są te same; niektóre rzeczy robi tylko jeden z nich.

| Co | Wiersz poleceń | TUI |
|---|---|---|
| Uruchomienie polecenia, próba na sucho | `run`, `run --dry-run` | `r`, `d` |
| Argumenty po `--`, `--save`, `--duration` | tak | `R`; dla monitora `o` |
| Kilka akcji naraz | po jednej w każdym terminalu | tak, w kaflach i kartach |
| Program, który o coś pyta | tak | nie: nie dostaje wejścia |
| Skrypty | `script list`, `script run` | panel Scripts (`c`) |
| Pipeline'y: lista, uruchomienie | `pipeline list`, `pipeline run` | panel Pipelines (`c`) |
| Nowe polecenie | `command create` | Project → New command; New command w szczegółach płytki |
| Zmiana albo usunięcie polecenia | `command edit`, `command remove` | `e`, `Delete` w panelu Commands; Edit, Remove w jego szczegółach |
| Nowy pipeline | `pipeline create` | Project → New pipeline |
| Zmiana albo usunięcie pipeline'u | `pipeline edit`, `pipeline remove` | `e`, `Delete` w panelu Pipelines; Edit, Remove w jego szczegółach |
| Historia pipeline'ów | `pipeline history` | Enter na pipelinie; Boards → History |
| Monitor, z restartem | `board monitor`, `--reset` | `m`, `M` |
| Monitor czeka na swoją płytkę | z `--reconnect` | zawsze |
| Prędkość portu | `--baud` | 115200 |
| Płytki | `board list [--all]` | panel Boards, sam czytany od nowa |
| Identyfikator płytki | `board list` dla nieznanej; dla twojej jest w `boards.toml` | Enter, Show id |
| Dodanie płytki, która się przedstawia | `board add` | `a` |
| Dodanie płytki, która się nie przedstawia | `board add --id` | `a`, z jej identyfikatorem |
| Odczyt identyfikatora | `board identify` | Read id w oknie `a`, dla płytki spoza kolekcji |
| Port monitora, nazwy portów | `board port` | Ports w szczegółach |
| Port na jedno uruchomienie | `--port` | `m` albo `o` w wierszu portu |
| Połączenie i odłączenie urządzenia USB | `board link`, `board unlink` | Link with a board; Ports |
| Zmiana nazwy, usunięcie płytki, jej notatka | `board rename`, `board remove`, `board note` | Rename, Remove (`Delete`), Edit note |
| Narzędzia płytki | `board tools`, `board add --tools` | Tools w szczegółach; pole w oknie dodawania płytki |
| Rola i role dodatkowe płytki | `board role` | Set role, Extra roles |
| Płytka według roli | `--role`, `--extra` | podświetlona płytka |
| Historia płytek | `board history` | `h`; Boards → History |
| Typy płytek | `board types` | typ w szczegółach płytki |
| Role: lista, dodanie, opis, usunięcie | `role ...` | menu Roles |
| Projekt, biblioteka | `project`, `library` | Project → Show the project; Library |
| Nowa konfiguracja | `config init` | Project → Create a configuration |
| Profile: lista, utworzenie, pokazanie | `profile list`, `create`, `show` | `p`; menu Profile |
| Inny profil | `--profile`, na jedno uruchomienie | `p`, dla okna |
| Katalogi | `profile path`, `config path` | Settings → Paths |
| Zaufanie, sprawdzenie, doctor | `config trust`, `config check`, `doctor` | menu Settings |
| Wyniki | `output list`, `output remove` | Project → Outputs |
| JSON | `--json` | nie |
| Odpowiedzi dla skryptów | `--yes` | nie: pytają okna |

## 11. Log profilu

`~/.local/state/familiar/familiar-<profil>.log`: zawsze z nazwą profilu, więc praca nad jednym projektem nigdy nie
pojawia się w logu innego.

```text
2026-12-06T18:02:11+01:00 INFO start: familiar 0.1.0, run, profile lab (chosen by project folder)
2026-12-06T18:02:11+01:00 INFO project configuration: familiar.toml
2026-12-06T18:02:14+01:00 INFO configuration trusted: familiar.toml
2026-12-06T18:02:14+01:00 INFO run: build big (1 step)
2026-12-06T18:03:40+01:00 INFO run: build big: done
2026-12-06T18:03:40+01:00 INFO end: run, exit code 0
```

- **Co trafia do logu:** to, co zrobił familiar: polecenie, profil, wynik, ostrzeżenia i twoje decyzje.
- **Co nie trafia:** wyjście programów uruchamianych przez familiar (do tego jest `--save`); sekrety (hasła,
  klucze, tokeny) nigdy.
- **Płytki** po ich nazwach z kolekcji; płytka spoza kolekcji np. jako `unknown board on /dev/ttyACM0
  (Espressif)`.
- **Identyfikatory** (ścieżki z nazwą użytkownika, numery seryjne, adresy MAC): tylko z
  `--debug`, jako linie `DEBUG`, łatwe do znalezienia i usunięcia przed udostępnieniem logu. Bez `--debug`
  nieudane polecenie jest zapisywane tylko z rodzajem błędu (np. `UsageError`), bo komunikat może zawierać ścieżkę.
- **TUI** zapisuje to, co uruchamia (`tui: run flash hello_world on xiao-1`, `tui: monitor xiao-1`), przełączenie
  profilu (`tui: profile switched to lab`, w logu obu profili) i `board id shown on screen: NAZWA` bez
  identyfikatora.
- **Pipeline** zapisuje swój start, każdy krok z tym, jak się skończył (`pipeline check: step 2 of 3, test: ok`), i
  koniec. **Skrypt** zapisuje nazwę i liczbę argumentów, nigdy same argumenty: `script: hi.py (0 arguments)`.
- **Monitor**, który czeka na swoją płytkę, zapisuje, kiedy zniknęła i kiedy wróciła.
- **Notatki** płytek nigdy: tylko `board note changed: NAZWA`. Opisy ról też nie: tylko `role added: NAZWA`.
- Rotacja według rozmiaru: `[log] max_kib` i `backups` w konfiguracji użytkownika.

## 12. Kody wyjścia i wynik w JSON

| Kod | Znaczenie |
|---|---|
| 0 | zrobione |
| 1 | polecenie się nie udało: np. krok `familiar run` albo pipeline'u zakończył się błędem, plik nie dostał zaufania albo zniknęła płytka monitora |
| 2 | złe argumenty, nieznany profil, polecenie albo płytka, albo potrzebna odpowiedź bez terminala (`--yes`) |
| 3 | brakuje pliku konfiguracji albo jest on błędny lub ma nowszy format |
| 4 | zatrzymane po czasie z `--duration`; krok pipeline'u trwał dłużej niż jego `duration` |
| 130 | zatrzymane przez Ctrl+C (jak w powłoce) |

Komunikaty błędów trafiają na stderr jako jedna linia zaczynająca się od `familiar:`.

`--json` wypisuje wynik jako JSON na stdout, np. `familiar --json config check`:

```json
{
  "profile": "lab",
  "chosen_by": "project folder",
  "profile_file": "/home/ty/.config/familiar/profiles/lab.toml",
  "user_config": null,
  "mode": "cli",
  "project_config": "/home/ty/src/moj-projekt/familiar.toml",
  "project_trusted": true,
  "pipelines_config": "/home/ty/src/moj-projekt/pipelines.toml",
  "pipelines_trusted": true,
  "paths": {
    "builds": {"path": "/home/ty/src/moj-projekt/build", "from": "default"},
    "scripts": {"path": "/home/ty/src/moj-projekt/scripts", "from": "project"}
  },
  "user_paths": {
    "save": {"path": "/home/ty/.local/share/familiar", "from": "default"},
    "history": {"path": "/home/ty/.local/share/familiar", "from": "default"}
  }
}
```

- `null` oznacza, że czegoś nie ma, np. pliku, albo że projekt nie ma pipeline'ów (`pipelines_config`).
- Z `--json` wyjście programów trafia na stderr, więc na stdout jest tylko wynik. Komunikaty błędów nie są w JSON:
  sprawdzaj kod wyjścia.
- Czasy w wynikach są w UTC (`2026-12-15T12:50:41+00:00`); listy dla ludzi pokazują czas komputera.
- `board list` daje wiersz na każdą płytkę. `port` to port monitora albo pierwszy z portów, gdy nie wiadomo który; dla
  płytki bez portu szeregowego to jej miejsce, `usb:3-6.2`. `ports` to wszystkie jej porty szeregowe, każdy z `port`,
  `interface` (jego numer), `name`, `monitor` i `in_use`. `links` to połączone z nią urządzenia (`name`, `connected`), a
  `main_connected` mówi, czy podłączone jest jej główne urządzenie USB.
- `command create` daje treść wpisu (`text`), to, czy został zapisany (`written`), i ostrzeżenia (`warnings`).
- `pipeline run` daje wiersz na każdy krok i płytkę: `status` to `ok`, `failed`, `stopped`, `interrupted`,
  `disconnected` albo `not run`, a `saved` to plik z jego wyjściem. Kroki jednej grupy mają ten sam `number`. `inner` to
  kroki pipeline'u, który krok uruchomił, inaczej `null`.
- W `pipeline list` grupa to jeden tekst: `flash hub + flash node`.
- W `pipeline history` każde uruchomienie ma swoje `run`, a `parent` to uruchomienie, którego było krokiem.

## 13. Typowe problemy

| Komunikat | Co zrobić |
|---|---|
| `error: externally-managed-environment` przy instalacji | Instaluj w środowisku wirtualnym ([instalacja](#2-instalacja)). |
| `familiar: command not found` | Aktywuj środowisko wirtualne albo użyj pełnej ścieżki (`~/src/.venv/bin/familiar`). |
| `no profile 'x' (--profile)` | Zobacz `familiar profile list`; utwórz profil: `familiar profile create x`. |
| `no profile 'x' (FAMILIAR_PROFILE)` | Zmienna środowiskowa wskazuje nieistniejący profil: `unset FAMILIAR_PROFILE` albo utwórz profil. |
| `not a familiar configuration` | Plik nie ma tabeli `[familiar]` z `format` albo `--config` wskazuje inny plik TOML. |
| `format N is newer than this familiar knows` | Plik powstał dla nowszego familiar: zaktualizuj familiar. |
| `unrecognized arguments: --profile` | Opcje globalne podaje się przed poleceniem ([opcje globalne](#4-opcje-globalne)). |
| `... needs your answer: run it in a terminal, or add --yes` | Uruchom w terminalu albo dodaj `--yes`, jeśli ufasz plikowi ([zaufanie](#zaufanie)). |
| `... is not trusted: nothing was run` | Odpowiedź brzmiała „nie”. Sprawdź plik; uruchom ponownie, żeby znów dostać pytanie. |
| `unknown value {x}` | Polecenie używa wartości, której familiar nie zna, albo klucza innego zestawu ([wartości](#8-uruchamianie-poleceń)). |
| `step N: program not found: X` | Program nie jest zainstalowany albo nie ma go w `PATH` (np. środowisko wirtualne nie jest aktywne). |
| `the file exists already` (`--save PLIK`) | Podaj inną nazwę; familiar nigdy nie nadpisuje pliku. |
| `the archive folder X does not exist (...)` | Utwórz katalog albo podaj inny: `familiar config path archive KATALOG`; `--clear`: domyślny. Żeby raz zbudować bez archiwum, odpowiedz `y` ([archiwum](#zachowane-buildy-archiwum)). |
| `the archive folder X cannot be written: no access` | Sprawdź jego prawa (`ls -ld X`) albo podaj inny katalog. |
| `command 'X' cannot flash from the archive: ...` | Daj mu `needs` i `{file}` w krokach; `familiar archive info` pokazuje te, które mogą. |
| `no build in current fits 'X'` | Żaden build jego wariantów w current nie ma jego pliku (`latest` bez `--tag` dotyczy tylko current): zbuduj jeden albo podaj ID buildu z archiwum (`familiar archive list --archived`). |
| `no build ID in current or in the archive` | Zobacz `familiar archive list` i `familiar archive list --archived`. |
| `--tag is for a command that keeps its build` | Daj poleceniu `archive_flash` albo `archive_info` albo uruchom je bez `--tag`. |
| `--for is for a command that keeps its build` | Daj poleceniu `archive_flash` albo `archive_info` albo uruchom je bez `--for`. |
| `command 'X' works on a board: its build is of the board it runs on; give that one with --board` | `--for` jest dla polecenia, które nie działa na płytce; to dostaje płytkę przez `--board`. |
| `give the tools, or --clear` | `familiar board tools NAZWA NARZĘDZIE...` albo `--clear`, żeby zdjąć narzędzia ([narzędzia](#które-polecenia-pasują-do-płytki-narzędzia)). |
| `tools is for a command with board = true` | Narzędzia to to, czego polecenie potrzebuje na płytce: daj mu `board = true` albo usuń `tools`. |
| `{SET.programmer}: programmer of a variant is for familiar, not a value of the steps` | `programmer` mówi, czym wgrywa się build; to, czego potrzebują kroki, zapisz w innym kluczu, np. `device`. |
| `This board uses X; C needs Y.`, `The variant V is flashed with X; C uses Y.` | Ostrzeżenie, nie błąd: odpowiedz `y`, jeśli wiesz lepiej. W przeciwnym razie daj płytce jej narzędzia (`familiar board tools`) albo weź polecenie, które pasuje; w TUI to to, które nie jest wyszarzone. |
| `no board 'x' in the collection; see: familiar board list` | Podaj w `--for` nazwę płytki z twojej kolekcji. |
| `The build X is for R, the board B is ...` (`--for`) | To tylko ostrzeżenie, decydujesz ty. Rolę płytce daje: `familiar board role B R`. |
| `WARNING: the copy takes X MiB, the disk of the archive has Y GiB free: it may stop half way` | Zwolnij miejsce na dysku albo trzymaj archiwum na innym: `familiar config path archive FOLDER`. |
| `a tag cannot hold a control character (U+…)` | Zapisz tag bez tego znaku. |
| `WARNING: the tag 'X' is not a name git takes for a tag (...)` | To tylko ostrzeżenie. Jeśli tag ma zostać tagiem gita, zmień go: `familiar archive tag ID TAG`. |
| `no build tagged T in current or in the archive fits 'X'` | Zobacz `familiar archive list --tag T`, także z `--archived`. |
| `[archive]: keep is a list of patterns of tags` | Zapisz to jako listę: `keep = ["v?.?.?"]`. |
| `ID: not kept in the archive for good (...)` | Build jest dalej w current, a przyczyna jest w komunikacie. Gdy zostanie usunięta, skopiuj go przez `familiar archive add ID`. |
| `WARNING: ID is not in the archive: it goes for good` | Najpierw go zachowaj: `familiar archive add ID`, potem usuń. |
| `WARNING: ID is the last copy (it is not in current)` | Odpowiedz `n`, chyba że ma zniknąć na zawsze. |
| `not copied to the archive: ID (...)`, `not removed from ...: ID (...)` | Przyczyna jest w nawiasie, np. pełny dysk albo brak dostępu; pozostałe zostały zrobione. |
| `WARNING: ID: NAME in current is not the file that was kept` | Kopia w current została zmieniona albo uszkodzona po buildzie: odpowiedz `y` tylko wtedy, gdy zmiana była twoja. |
| `several builds fit (a, b): give the variant` | Dodaj wariant: `familiar archive flash latest X a`. |
| `build ID has no NAME (its files: ...)` | Ten build nie ma kopii pliku z `needs`: sprawdź `archive_flash` polecenia, które buduje. |
| `WARNING: NAME in the archive is not the file that was kept` | Kopia została zmieniona albo uszkodzona po buildzie: wgraj inny build albo odpowiedz `y`, jeśli zmiana była twoja. |
| `no board type for USB 303a:1001` | Opisz typ dla tych identyfikatorów USB w `~/.config/familiar/board-types.toml` ([typy płytek](#typy-płytek)). |
| `lsusb` pokazuje płytkę, a `familiar board list` nie | Płytka bez portu szeregowego wymaga typu z `serial_port = false` ([typy płytek](#typy-płytek)). Gdy nie widać jej też w `lsusb`: kabel tylko do ładowania nie ma linii danych. |
| `... has several ports and none is set for the monitor` | `familiar board port NAZWA PORT --monitor` albo `--port` na jedno uruchomienie ([kilka portów](#kilka-portów-dwa-kable-brak-portu)). |
| `port ... set for the monitor, is not there now` | Jeden z kabli płytki jest odłączony; inny port, tym razem: `--port`. |
| `... has no serial port` | Płytka nie ma monitora ani `{port}` dla polecenia: użyj `{probe}`. |
| `the main USB device of ... is not connected` | `{probe}` to numer programatora na głównym urządzeniu płytki: podłącz ten kabel. |
| Płytka jest na liście, choć jej gniazdo w hubie USB zostało wyłączone | Niektóre huby odcinają tylko zasilanie, bez linii danych, a płytka z drugim kablem działa dalej: wyjmij kabel. |
| `DP initialisation failed` (OpenOCD, STM32) | Działający program przeszkadza w połączeniu: przytrzymaj wtedy procesor w resecie, tak jak `flash-stlink` z [examples/zephyr-boards](../examples/zephyr-boards/familiar.toml) (`reset_config srst_only srst_nogate connect_assert_srst`). |
| Wgrywanie JLinkExe kończy się `ok`, ale płytka ma stary program | Bez `ExitOnError 1` w skrypcie JLinkExe kończy się kodem 0 także wtedy, gdy krok się nie uda: daj go na początek, jak w [bez west](#wgrywanie-bez-west-j-link-i-openocd). |
| `Failed to read memory` na końcu wgrywania (OpenOCD, STM32) | Zdarza się na STM32F429I-DISCO po udanym wgraniu: sprawdź kod wyjścia, 0 to sukces. |
| `... in the command needs a shell` (New command) | Ujmij znak w pojedyncze cudzysłowy albo wpisz polecenie w pliku, z `shell = true` ([dodawanie polecenia](#dodawanie-polecenia)). |
| `this name is used twice; nothing was written` | Projekt ma już polecenie o tej nazwie: podaj inną albo zmień tamto w pliku. |
| `several unknown boards connected: give --port` | Wybierz płytkę przez `--port` (`familiar board list` pokazuje porty) albo podaj ją przez `--id`. |
| `does not present itself` | Odczytaj jej identyfikator i podaj go w `--id` ([dodawanie płytek](#dodawanie-płytek)). |
| `type 'x' is defined in ... too` | Ta sama nazwa typu w twoich typach płytek i w projekcie: zmień nazwę swojego. |
| `no role 'x' (roles: ...); add it: familiar role add x` | Role są zdefiniowane: wybierz jedną z nich albo zdefiniuj tę ([role](#role)). |
| `board 'x' has no role: give it a role first` | Rola dodatkowa wymaga roli: najpierw `familiar board role x ROLA`. |
| `board 'x' has extra roles (...): remove them first` | `familiar board role x --remove-extra ROLA` dla każdej, potem `--clear`. |
| `role 'x' is used by: ...` | Najpierw zabierz rolę tym płytkom, potem ją usuń. |
| `x is a role of familiar.toml` | Role projektu zmienia się w jego pliku, nie przez `familiar role`. |
| `--extra goes with --role` | `--extra` dokłada do `--role ROLA` płytki z rolą dodatkową. |
| `boards with x as an extra role are chosen with --extra` | Żadna płytka nie ma x jako swojej roli; dodaj `--extra`, żeby wziąć płytkę z x jako rolą dodatkową. |
| `no connected board fits (...)` | Żadna podłączona płytka nie ma tej nazwy ani roli: zobacz `familiar board list`. |
| `Which board? needs your answer` | Pasuje kilka płytek albo płytka się nie przedstawia: podaj `--board` albo `--port`. |
| `port ... is in use by ... close it first` | Zamknij program, który używa portu (np. inny monitor), i uruchom ponownie. |
| `... does not exist; make it with: ...` | Brakuje pliku, którego potrzebuje polecenie: uruchom polecenie z podpowiedzi. |
| `nothing ready for 'x'` | Żaden wariant polecenia nie ma jeszcze pliku z `needs`: najpierw zbuduj któryś. |
| `output ... must be a folder inside workdir or builds` | Popraw `output` w konfiguracji projektu: familiar usuwa tylko katalogi wewnątrz tych dwóch. |
| `--path X: give it as NAME=DIR` | Podaj też nazwę ścieżki, np. `--path logs=/media/card` ([ścieżki](#ścieżki)). |
| `invalid path name 'x'` | Małe litery, cyfry i `_`, nie nazwa innej wartości, np. `workdir` czy `port`. |
| `takes no arguments after --` | Polecenie nie ma `args = true` albo to polecenie familiar nie przyjmuje argumentów ([argumenty](#argumenty-po---)). |
| `no scripts folder` | Podaj ścieżkę `scripts` w `[paths]` projektu albo profilu, albo `--path scripts=KATALOG` ([skrypty](#skrypty)). |
| `... is not executable: chmod +x it, or name it .py or .sh` | Nadaj skryptowi prawo wykonania albo rozszerzenie jego języka. |
| `--reset: board type 'x' has no reset` | Dodaj `reset` do typu płytki ([typy płytek](#typy-płytek)) albo uruchom monitor bez `--reset`. |
| `the reset of ... failed: the monitor was not started` | Polecenie `reset` typu płytki się nie udało: uruchom je ręcznie, żeby zobaczyć dlaczego. |
| `the TUI needs Textual, which is not installed` | `pip install -e "ImpFamiliar[tui]"` ([instalacja](#2-instalacja)) albo `mode = "cli"` w konfiguracji użytkownika. |
| `[familiar] mode must be "cli" or "tui"` | Popraw `mode` w `~/.config/familiar/config.toml`. |
| `[tui] boards_refresh must be a time of at least 1s` | Podaj czas, np. `2s` albo `1m`. |
| `[tui] outputs must be "main" ... or "tabs" ...` | Popraw `outputs` w `[tui]` w `~/.config/familiar/config.toml` albo wybierz View → Outputs in tabs, or in Main. |
| `[tui] views_in_tab is a list of the views that open in a tab of their own: ...` | Tylko `"builds"`, `"history"` i `"library"`, np. `views_in_tab = ["builds"]`. |
| `[tui] theme 'x' is not a theme of this Textual: the default one` | Literówka albo schemat z innej wersji Textual: wybierz schemat poleceniem Theme w palecie (`Ctrl+P`) albo usuń klucz. |
| `port ... is in use here by ...: wait until it ends` | Inna akcja tego TUI używa portu (np. wgrywanie): poczekaj, aż się skończy, albo ją zatrzymaj (`s`). |
| `... is running: wait until it ends` | Ta sama akcja już działa w tym TUI: jedna naraz. |
| `group must be a name` | Litery, cyfry, `-` i `_`, np. `group = "checks"` ([grupy](#grupy)). |
| `a note is one line of text` / `a note has at most 200 characters` | Jedna linia, bez tabulatorów i nowych linii, najwyżej 200 znaków ([notatki](#notatki)). |
| `... no such folder` (`profile path`, `config path`) | Najpierw utwórz katalog albo podaj właściwy. |
| `no project configuration: familiar.toml here or above, ...` | Przejdź do katalogu projektu albo utwórz plik: `familiar config init` ([szybki start](#1-szybki-start)). |
| `... is there already: nothing was changed` (`config init`) | W katalogu jest już `familiar.toml`: familiar nigdy go nie nadpisuje. |
| `... names no file of pipelines` | Dodaj `pipelines = "pipelines.toml"` do `[project]` albo utwórz pierwszy przez `familiar pipeline create` ([pipeline'y](#pipeliney)). |
| `... is there, but familiar.toml does not name it` | Dodaj `pipelines = "pipelines.toml"` do `[project]`. |
| `pipeline x did not start: ...` | Dalej jest powód razem z krokiem. Cała lista: `familiar pipeline run x --dry-run`. |
| `no connected board with the role x` | Podłącz płytkę z tą rolą albo ją nadaj: `familiar board role NAZWA x`. Płytka z nią jako rolą dodatkową liczy się tylko z `extra = true` w kroku. |
| `duration is required: the step never ends by itself` | Podaj `duration` w kroku albo daj go na koniec. |
| `unknown key 'x' for a step with ...` | Ten rodzaj kroku nie przyjmuje tego klucza; komunikat wymienia dozwolone ([pipeline'y](#pipeliney)). |
| `not a step: ...` (`pipeline create`) | Zapisz krok jak w pliku, w pojedynczych cudzysłowach: `--step '{ run = "build" }'`. |
| `'x' is like that already; nothing was written` (`command edit`, `pipeline edit`) | To, co podajesz, plik już ma: nie ma czego zmieniać. |
| `command 'x' has several steps: change them in familiar.toml yourself; nothing was written` | `-- POLECENIE` zmienia tylko polecenie z jednym `run`, bez powłoki (polecenie z powłoką: `has a shell`); jego inne klucze zmieniają opcje. |
| `warning: pipeline x runs it: until you change that step in pipelines.toml, familiar refuses the project` | To tylko ostrzeżenie. Po twoim „tak” zmień albo usuń ten krok w pliku pipeline'ów. |
| `warning: its comments in the lines that change go: ...` | To tylko ostrzeżenie: odpowiedz `y`, jeśli mogą zniknąć, albo zmień te linie w pliku ręcznie. |
| `board x is not connected any more` | Płytka nie wróciła w ciągu 10 sekund po poprzednim kroku: sprawdź kabel i uruchom ponownie. |
| `... cannot be asked while other boards work` | Coś zajęło port, gdy kroki działały naraz: zamknij to i uruchom pipeline ponownie. |
| `monitor: ... did not come back within 10s` | Płytki nie było dłużej niż czas z `--reconnect` albo z `[monitor] reconnect`. |
| `[monitor] reconnect must be a time like 10s or 5m` | Popraw w `~/.config/familiar/config.toml`; żeby nie było limitu, usuń tę linię. |
| `[save] folder must be a full path or start with ~` | Tak samo dla `[history] folder`: np. `folder = "~/logs/familiar"`. |
| `written in a way familiar does not change` | Linia w pliku jest zapisana w nietypowy sposób: wpisz tam ręcznie to, co mówi komunikat. |
| `several scripts are named 'x': ...; give the whole name` | Mają go dwa katalogi: `familiar script run KATALOG/x` ([skrypty](#skrypty)). |
| `step N: cannot be started: ...` | Program jest, ale nie da się go uruchomić, np. nie ma prawa wykonania (`chmod +x`) albo skrypt nie ma linii `#!`. |

## 14. Testy

```sh
cd ImpFamiliar
python -m pytest
```

Testy TUI wymagają dodatku `[tui]` (`pip install -e "ImpFamiliar[dev,tui]"`); bez Textual są pomijane.
Każde uruchomienie mierzy też pokrycie (`pytest-cov`, z `[dev]`) i wypisuje linie bez testu. Nie ma progu
procentowego: pokryta linia to jeszcze nie sprawdzony wynik. Raport HTML: `python -m pytest --cov-report=html`
(katalog `htmlcov/`). Każdy test działa we własnym tymczasowym katalogu domowym, więc nie dotyka twojej konfiguracji
ani logów.

## 15. Strona z dokumentacją

Angielską dokumentację można też czytać jako stronę, z wyszukiwarką i opisem kodu. Powstaje z tych samych plików
`.md` i z kodu źródłowego, w programie [Sphinx](https://www.sphinx-doc.org/) (BSD):

```sh
cd ImpFamiliar
pip install -e ".[tui,docs]"          # [docs]: Sphinx, MyST-Parser i Furo
sphinx-build -W doc build/site        # -W: ostrzeżenie, np. błędny link, jest błędem
```

Potem otwórz `build/site/index.html`. Nowy moduł trzeba dopisać na jednej ze stron `doc/code-*.md`; pilnuje tego test.
