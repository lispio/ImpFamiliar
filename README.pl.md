# ImpFamiliar

*[English version](README.md)*

**Buduj, wgrywaj i monitoruj płytki swojego projektu z jednego miejsca: z wiersza poleceń (CLI) albo z okna (TUI)
w terminalu.**
ImpFamiliar nie zastępuje twoich narzędzi (west, twoje skrypty, …), tylko je uruchamia tak, jak mówi twoja
konfiguracja.

![TUI ImpFamiliar: dwie płytki zajęte przez swoje monitory, polecenia projektu w ich grupach i cztery kafle:
skończone wgrywanie i działający monitor każdej płytki](doc/media/tui.svg)

<video src="https://github.com/user-attachments/assets/ddf9fe05-563f-4fa3-9549-f92b525f8b3e" controls width="100%"></video>

<div align="center">

[ImpFamiliar showcase](https://github.com/user-attachments/assets/ddf9fe05-563f-4fa3-9549-f92b525f8b3e)

</div>

## Po co

Przy jednej płytce na biurku wystarczy terminal. Przy trzech jest już okno na każdy monitor, wgrywanie, które się nie
udaje, bo port trzyma monitor, i pytanie, która płytka jest dziś na `/dev/ttyACM1`. familiar zna twoje płytki po
nazwach, trzyma polecenia projektu w jednym pliku i pokazuje naraz wszystko, co działa. Wgrywanie, restart i
wszystko, co przerywa pracę płytki, czeka na **twoje „tak”**.

## Jak to wygląda

### Płytki mają nazwy i role

Nazwę nadajesz raz; płytkę, która przedstawia się przez USB, familiar rozpoznaje w każdym gnieździe. Rola mówi, do
czego płytka służy w tym projekcie:

```text
$ familiar board list
/dev/ttyACM0: xiao-1 (xiao-esp32c6, role sample)
/dev/ttyACM1: xiao-2 (xiao-esp32c6, role spare)
```

### Polecenia projektu są w jednym pliku

Fragment `familiar.toml`: twoje własne polecenie, a port i wariant wstawia familiar.

```toml
[[variants.sample]]
name = "blinky"
path = "samples/basic/blinky"
role = "spare"

[[commands]]
name = "flash"
variant = "sample"
board = true
interrupts = "The board restarts with the new firmware: what runs on it stops."
run = ["west", "flash", "-d", "{builds}/{sample.name}", "--esp-device", "{port}"]
```

Przy uruchomieniu podajesz rolę, nie port, a z płytką nic się nie dzieje bez twojego „tak”:

```text
$ familiar run flash blinky --role spare
familiar: xiao-2 (role spare): The board restarts with the new firmware: what runs on it stops.
familiar: flash blinky on xiao-2 (role spare)? [y/N]
```

### Pipeline robi całą rundę

Build, wgranie i podgląd startu pod jedną nazwą, na każdej podłączonej płytce z właściwą rolą. familiar pyta raz, przed
pierwszym krokiem, a na końcu pokazuje podsumowanie:

```toml
[[pipelines]]
name = "check"
steps = [
    { run = "build", variant = "blinky" },
    { run = "flash", variant = "blinky", role = "spare" },
    { monitor = true, role = "spare", duration = "20s", save = true },
]
```

```text
$ familiar pipeline run check
...
pipeline check: ok, 41s
  1. build blinky          ok  12s
  2. flash blinky  xiao-2  ok   9s
  3. monitor       xiao-2  ok  20s
```

Te same płytki, polecenia i pipeline'y są w TUI (`familiar tui`), gdzie kilka rzeczy działa obok siebie.

## Co robi

- **Wiele płytek naraz:** monitory, buildy i wgrywanie obok siebie, w kaflach i kartach TUI.
- **Pipeline'y:** kroki po kolei albo naraz, z historią, jak skończyło się każde uruchomienie.
- **Zachowane buildy:** pliki do wgrania i to, z czego build powstał, z tagiem, jeśli chcesz; ostatnie w current,
  te zachowane na stałe w archiwum, a każdy z nich można później wgrać ponownie, także z TUI.
- **Znajome płytki:** nazwa, rola w każdym projekcie, role dodatkowe i twoja notatka; płytka z kilkoma portami, dwoma
  kablami albo bez portu szeregowego to nadal jedna płytka.
- **Monitor, który czeka:** może działać dalej, gdy płytka wróci, w tym samym pliku.
- **Wiadomo, co jest czym:** karta projektu, biblioteka płytek i modułów, historia każdej płytki.
- **Nic nie przerywa pracy płytki bez twojego „tak”:** wgrywanie, restart, odczyt identyfikatora.
- **Zaufanie:** polecenia projektu ruszają dopiero, gdy zaufasz jego plikowi, i znowu po każdej jego zmianie.
- **Logi bez sekretów:** bez haseł i kluczy; ścieżki i identyfikatory tylko z `--debug`.
- **Twoje narzędzia, nie zamienniki:** west, Twister, twoje skrypty; `--dry-run` pokazuje, co by ruszyło.

## Szybki start

Linux, Python 3.12+, w środowisku wirtualnym:

```sh
git clone https://github.com/lispio/ImpFamiliar
pip install -e "ImpFamiliar[tui]"
familiar profile create lab --project ~/src/moj-projekt   # profil, wybierany sam w tym katalogu
cd ~/src/moj-projekt
familiar config init                                      # pierwszy familiar.toml, z przykładami
familiar run                                              # polecenia projektu
familiar run hello                                        # uruchamia jedno: za pierwszym razem pyta, czy ufasz plikowi
familiar tui                                              # to samo w oknie
```

Przykładowa konfiguracja, dla przykładów Zephyra na Seeed XIAO ESP32-C6:
[examples/zephyr-samples](examples/zephyr-samples/familiar.toml). Z płytkami ESP32, Nordic i STM32 w jednym projekcie:
[examples/zephyr-boards](examples/zephyr-boards/familiar.toml).

## Co dalej

| Chcę… | W poradniku |
|---|---|
| zacząć od zera, krok po kroku | [Szybki start](doc/getting-started.pl.md#1-szybki-start) |
| napisać polecenia swojego projektu | [Uruchamianie poleceń](doc/getting-started.pl.md#8-uruchamianie-poleceń) |
| wiedzieć, który plik konfiguracji jest do czego | [Pliki konfiguracji](doc/getting-started.pl.md#7-pliki-konfiguracji) |
| dodać płytkę i nadać jej rolę | [Płytki](doc/getting-started.pl.md#9-płytki) |
| podglądać płytkę i zapisać, co pisze | [Monitor](doc/getting-started.pl.md#monitor) |
| testować, budować i wgrywać jednym poleceniem | [Pipeline'y](doc/getting-started.pl.md#pipeliney) |
| zachować build i wgrać go później ponownie | [Zachowane buildy](doc/getting-started.pl.md#zachowane-buildy-archiwum) |
| pracować w oknie, poznać klawisze | [TUI](doc/getting-started.pl.md#10-tui) |
| używać familiar we własnych skryptach | [Kody wyjścia i wynik w JSON](doc/getting-started.pl.md#12-kody-wyjścia-i-wynik-w-json) |
| rozwiązać problem | [Typowe problemy](doc/getting-started.pl.md#13-typowe-problemy) |

Każde polecenie, opcja i plik: [cały poradnik](doc/getting-started.pl.md).

## Bezpieczeństwo

- **Konfiguracja projektu jest kodem.** familiar pokazuje jej polecenia i pyta, czy ufasz plikowi; po zmianie (np. po
  `git pull`) pyta znowu. Bez powłoki, chyba że polecenie o nią prosi.
- **Twoje decyzje są w logu:** restart, na który była zgoda, nie wygląda później na awarię.
- **W logu nie ma sekretów:** ani haseł, ani kluczy, a ścieżek, numerów seryjnych i adresów MAC nie ma bez `--debug`.
  To, co pisze płytka, jest zapisywane bez zmian, gdy poprosisz o to przez `--save`.

## Stan

0.0.3, wydana 2026-12-10: wiersz poleceń i TUI, z własnymi rolami i rolami dodatkowymi płytki, oraz Twister w
przykładzie ([lista zmian](doc/CHANGELOG.pl.md)). Tylko Linux. Płytki, na
których go sprawdzono: [sprawdzone płytki](doc/tested-boards.pl.md).

## Licencja

[Apache-2.0](LICENSE).
