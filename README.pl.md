# ImpFamiliar

*[English version](README.md)*

Lokalny, konfigurowalny interfejs do narzędzi twojego labu: jedno miejsce na buildy, płytki, wgrywanie i logi, dla
dowolnego projektu i dowolnych płytek. ImpFamiliar nie zastępuje twoich narzędzi (west, twoje skrypty, …), tylko
je uruchamia tak, jak mówi twoja konfiguracja, z wiersza poleceń albo z okna.

![TUI ImpFamiliar: dwie płytki zajęte przez swoje monitory, polecenia projektu w ich grupach i cztery kafle:
skończone wgrywanie i działający monitor każdej płytki](doc/media/tui.svg)

## Co robi

- **Jedno miejsce na pracę z płytkami.** Buildy, wgrywanie i monitory wielu płytek, z poleceniami twojego
  projektu, z wiersza poleceń albo z TUI; w TUI kilka naraz, np. monitor na każdej płytce, gdy trwa build.
- **Płytki rozpoznawane same.** Płytka, która przedstawia się przez USB, jest rozpoznawana w każdym gnieździe
  USB; nadajesz jej nazwę, rolę w każdym projekcie (i role dodatkowe, do zadań od czasu do czasu) i notatkę.
  Płytkę, która się nie przedstawia, dodaje się z jej identyfikatorem.
- **Nic nie przerywa pracy płytki bez twojego „tak”.** Wgrywanie, restart albo odczyt identyfikatora najpierw
  mówią, co się stanie, i pytają; twoja decyzja trafia do logu, więc restart nigdy później nie wygląda na awarię.
- **Konfiguracja projektu jest kodem.** Jej polecenia ruszają dopiero, gdy zaufasz plikowi, a familiar pyta znowu,
  gdy plik się zmieni (np. po `git pull`). Bez powłoki, chyba że polecenie o nią prosi.
- **Logi bez sekretów.** Jeden log na profil, bez haseł i kluczy, i bez identyfikatorów (ścieżek, numerów
  seryjnych, adresów MAC), chyba że poprosisz o nie przez `--debug`.
- **Twoje narzędzia, nie zamienniki.** west i Twister, twoje skrypty w dowolnym katalogu: familiar je uruchamia,
  wstawia ścieżki, porty i warianty i pokazuje, skąd się wzięły.

## Szybki start

Linux, Python 3.12 lub nowszy, w środowisku wirtualnym:

```sh
git clone https://github.com/lispio/ImpFamiliar
pip install -e "ImpFamiliar[tui]"
familiar config check                                     # profil i pliki tego uruchomienia
familiar profile create lab --project ~/src/moj-projekt   # profil, wybierany sam w tym katalogu
familiar run                                              # polecenia projektu (familiar.toml)
familiar tui                                              # to samo w oknie
```

Przykładowa konfiguracja, dla przykładów Zephyra na Seeed XIAO ESP32-C6:
[examples/zephyr-samples](examples/zephyr-samples/familiar.toml).

## Stan

0.0.2, wydana 2026-12-09: wiersz poleceń ze wszystkimi podstawowymi funkcjami i pierwsze TUI, z grupami
poleceń, notatkami o płytkach i katalogami profilu ([lista zmian](doc/CHANGELOG.pl.md)). Tylko Linux. Płytki, na
których go sprawdzono: [sprawdzone płytki](doc/tested-boards.pl.md).

## Dokumentacja

Każde polecenie, opcja i plik, a także TUI i jego klawisze: [pierwsze kroki](doc/getting-started.pl.md).

## Licencja

[Apache-2.0](LICENSE).
