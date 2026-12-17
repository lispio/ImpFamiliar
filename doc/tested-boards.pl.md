# ImpFamiliar — sprawdzone płytki

*[English version](tested-boards.md)*

Płytki, na których ImpFamiliar sprawdzono ręcznie, na prawdziwym sprzęcie. Testy na PC (`python -m pytest`)
używają portów wirtualnych: nie pokażą, jak zachowuje się prawdziwa płytka.

| Płytka | Połączenie USB | Typ w familiar | Co sprawdzone | Wersja familiar, data | Stan | Dodatkowe uwagi |
|---|---|---|---|---|---|---|
| Seeed XIAO ESP32-C6 | wbudowane USB JTAG/serial (`303a:1001`) | `id = "usb-serial"`, `reset = "rts"` | list, add, role, monitor, `--reset`, flash, monitor-decode; buildy i testy przez `familiar run`. Niesprawdzone: `flash-erase`, `board identify`, port zajęty przez inny program, płytka odłączona w trakcie monitora, `doctor` bez dostępu do portu | 0.0.1, 2026-12-09 | częściowo sprawdzona | Znalezione i poprawione podczas sprawdzania: `familiar board monitor` restartował płytkę przy otwieraniu portu (DTR był wyłączany przed RTS). |
| Seeed XIAO ESP32-C6, TUI | wbudowane USB JTAG/serial (`303a:1001`) | jak wyżej | W TUI, z dwiema płytkami naraz: Add board (`a`) z rolą, monitor (`m`) obu płytek jednocześnie, monitor z restartem (`M`: najpierw ostrzeżenie i pytanie), build, wgrywanie (najpierw ostrzeżenie i pytanie), wgrywanie i monitor każdej płytki jednocześnie w kaflach, płytka odłączona w trakcie monitora (`monitor: xiao-1 (role sample) went away (disconnected)`), `q` przy działającym monitorze (mówi, co działa, i pyta), wgrywanie na płytkę, której monitor działa w TUI (pytanie mówi, że port jest używany przez monitor; po „tak” monitor się zatrzymuje, a wgrywanie rusza we własnej zakładce) | 0.0.2, 2026-12-09 | częściowo sprawdzona | |
| Seeed XIAO ESP32-C6, role | wbudowane USB JTAG/serial (`303a:1001`) | jak wyżej | W wierszu poleceń i w TUI: `familiar role add`, `role help`, `role remove`, `role list` i menu Roles; rola dodatkowa (`board role --add-extra`, `--remove-extra`, Extra roles w szczegółach płytki); wgrywanie i monitor z `--role ROLA --extra` na płytce, która ma ją jako rolę dodatkową; brak ostrzeżenia, gdy build jest dla roli dodatkowej płytki; `+ new role` w Set role i Add board | 0.0.3, 2026-12-10 | częściowo sprawdzona | |
| ESP32-S3-DevKitC-1 (N16R8) | gniazdo COM (`1a86:55d3`) i połączone z nią gniazdo USB samego procesora (`303a:1001`) | `id = "usb-serial"`, `monitor_port = "00"` | oba kable jako jedna płytka (`board link`, `unlink`), jeden z nich wyjęty, inne gniazda komputera; wgrywanie przez esptool, monitor. Niesprawdzone: `--reset` | 0.0.4, 2026-12-17 | częściowo sprawdzona | Hub, który odcina tylko zasilanie, zostawia płytkę na liście: wyjmij kabel. |
| Nordic nRF5340 DK | jej J-Link (`1366:1065`), trzy porty szeregowe | `id = "usb-serial"`, `monitor_port = "04"` | trzy porty jako jedna płytka, `board port`, inne gniazdo komputera; wgrywanie przez J-Link z `--dev-id {probe}`, także przy drugim podłączonym J-Linku; monitor. Niesprawdzone: `--reset` | 0.0.4, 2026-12-17 | częściowo sprawdzona | Rdzeń aplikacyjny pisze na port 04. |
| Nordic nRF52840 DK | jej J-Link (`1366:1025`) | `id = "usb-serial"` | wgrywanie przez J-Link z `--dev-id {probe}`, także przy drugim podłączonym J-Linku; monitor. Niesprawdzone: `--reset` | 0.0.4, 2026-12-17 | częściowo sprawdzona | |
| STM32F429I-DISCO | jej ST-LINK/V2 (`0483:3748`), bez portu szeregowego | `id = "usb-serial"`, `serial_port = false` | na liście bez portu, inne gniazdo komputera; wgrywanie przez OpenOCD z numerem programatora (`{probe}`) | 0.0.4, 2026-12-17 | częściowo sprawdzona | Na końcu udanego wgrywania może pojawić się `Failed to read memory`. Bez monitora: płytka nie ma portu szeregowego. |

Wszystkie te płytki i XIAO ESP32-C6 były też podłączone naraz: pipeline `all` z
[examples/zephyr-boards](../examples/zephyr-boards/familiar.toml) zbudował, wgrał i podglądał każdą z jej własnym
programem.

**Stan:**

- **sprawdzona:** sprawdzona ręcznie na prawdziwej płytce; kolumna *Co sprawdzone* mówi, co.
- **częściowo sprawdzona:** sprawdzona część funkcji; kolumna *Co sprawdzone* mówi które.
- **w trakcie sprawdzania:** sprawdzanie się zaczęło i nie jest skończone: nic tu jeszcze nie jest potwierdzone.

Niesprawdzone na prawdziwym sprzęcie: przejściówka USB-UART połączona z płytką i płytka z układem USB-UART bez numeru
seryjnego (np. CH340).
