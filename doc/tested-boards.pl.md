# ImpFamiliar — sprawdzone płytki

*[English version](tested-boards.md)*

Płytki, na których ImpFamiliar sprawdzono ręcznie, na prawdziwym sprzęcie. Testy na PC (`python -m pytest`)
używają portów wirtualnych: nie pokażą, jak zachowuje się prawdziwa płytka.

| Płytka | Połączenie USB | Typ w familiar | Co sprawdzone | Wersja familiar, data | Stan | Dodatkowe uwagi |
|---|---|---|---|---|---|---|
| Seeed XIAO ESP32-C6 | wbudowane USB JTAG/serial (`303a:1001`) | `id = "usb-serial"`, `reset = "rts"` | list, add, role, monitor, `--reset`, flash, monitor-decode; buildy i testy przez `familiar run`. Niesprawdzone: `flash-erase`, `board identify`, port zajęty przez inny program, płytka odłączona w trakcie monitora, `doctor` bez dostępu do portu | 0.0.1, 2026-12-09 | częściowo sprawdzona | Znalezione i poprawione podczas sprawdzania: `familiar board monitor` restartował płytkę przy otwieraniu portu (DTR był wyłączany przed RTS). |
| Seeed XIAO ESP32-C6, TUI | wbudowane USB JTAG/serial (`303a:1001`) | jak wyżej | W TUI, z dwiema płytkami naraz: Add board (`a`) z rolą, monitor (`m`) obu płytek jednocześnie, monitor z restartem (`M`: najpierw ostrzeżenie i pytanie), build, wgrywanie (najpierw ostrzeżenie i pytanie), wgrywanie i monitor każdej płytki jednocześnie w kaflach, płytka odłączona w trakcie monitora (`monitor: xiao-1 (role sample) went away (disconnected)`), `q` przy działającym monitorze (mówi, co działa, i pyta), wgrywanie na płytkę, której monitor działa w TUI (pytanie mówi, że port jest używany przez monitor; po „tak” monitor się zatrzymuje, a wgrywanie rusza we własnej zakładce) | 0.0.2, 2026-12-09 | częściowo sprawdzona | |
| Seeed XIAO ESP32-C6, role | wbudowane USB JTAG/serial (`303a:1001`) | jak wyżej | W wierszu poleceń i w TUI: `familiar role add`, `role help`, `role remove`, `role list` i menu Roles; rola dodatkowa (`board role --add-extra`, `--remove-extra`, Extra roles w szczegółach płytki); wgrywanie i monitor z `--role ROLA --extra` na płytce, która ma ją jako rolę dodatkową; brak ostrzeżenia, gdy build jest dla roli dodatkowej płytki; `+ new role` w Set role i Add board | 0.0.3, 2026-12-10 | częściowo sprawdzona | |

**Stan:**

- **sprawdzona:** sprawdzona ręcznie na prawdziwej płytce; kolumna *Co sprawdzone* mówi, co.
- **częściowo sprawdzona:** sprawdzona część funkcji; kolumna *Co sprawdzone* mówi które.
- **w trakcie sprawdzania:** sprawdzanie się zaczęło i nie jest skończone: nic tu jeszcze nie jest potwierdzone.

Płytki innych producentów (np. Nordic, STM32) nie są sprawdzone. Płytka z kilkoma portami szeregowymi albo bez
żadnego nie jest traktowana jak jedna płytka.
