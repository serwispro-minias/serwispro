from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class PermissionDefinition:
    code: str
    label: str
    module: str


PERMISSION_CATALOG: tuple[PermissionDefinition, ...] = (
    PermissionDefinition("dashboard.read", "Odczyt panelu", "Panel"),
    PermissionDefinition("customers.read", "Odczyt klientów", "Klienci"),
    PermissionDefinition("customers.create", "Dodawanie klientów", "Klienci"),
    PermissionDefinition("customers.update", "Edycja klientów", "Klienci"),
    PermissionDefinition("customers.delete", "Usuwanie klientów", "Klienci"),
    PermissionDefinition("devices.read", "Odczyt urządzeń", "Urządzenia"),
    PermissionDefinition("devices.create", "Dodawanie urządzeń", "Urządzenia"),
    PermissionDefinition("devices.update", "Edycja urządzeń", "Urządzenia"),
    PermissionDefinition("devices.delete", "Usuwanie urządzeń", "Urządzenia"),
    PermissionDefinition("orders.read", "Odczyt zleceń", "Zlecenia"),
    PermissionDefinition("orders.create", "Tworzenie zleceń", "Zlecenia"),
    PermissionDefinition("orders.update", "Edycja zleceń", "Zlecenia"),
    PermissionDefinition("orders.delete", "Usuwanie zleceń", "Zlecenia"),
    PermissionDefinition("orders.status.change", "Zmiana statusu zlecenia", "Zlecenia"),
    PermissionDefinition("orders.cost.read", "Odczyt kosztów zlecenia", "Zlecenia"),
    PermissionDefinition("orders.pdf.generate", "Generowanie PDF zlecenia", "Zlecenia"),
    PermissionDefinition("estimates.read", "Odczyt wycen", "Wyceny"),
    PermissionDefinition("estimates.create", "Tworzenie wycen", "Wyceny"),
    PermissionDefinition("estimates.update", "Edycja wycen", "Wyceny"),
    PermissionDefinition("estimates.send", "Wysyłanie wycen", "Wyceny"),
    PermissionDefinition("inventory.read", "Odczyt magazynu", "Magazyn"),
    PermissionDefinition("inventory.adjust", "Korekty magazynowe", "Magazyn"),
    PermissionDefinition("inventory.products.manage", "Zarządzanie produktami", "Magazyn"),
    PermissionDefinition("inventory.categories.manage", "Zarządzanie kategoriami", "Magazyn"),
    PermissionDefinition("inventory.suppliers.manage", "Zarządzanie dostawcami", "Magazyn"),
    PermissionDefinition("goods_receipts.read", "Odczyt PZ", "Przyjęcia PZ"),
    PermissionDefinition("goods_receipts.create", "Tworzenie PZ", "Przyjęcia PZ"),
    PermissionDefinition("goods_receipts.update", "Edycja PZ", "Przyjęcia PZ"),
    PermissionDefinition("goods_receipts.post", "Księgowanie PZ", "Przyjęcia PZ"),
    PermissionDefinition("stock_issues.read", "Odczyt RW", "Wydania RW"),
    PermissionDefinition("stock_issues.create", "Tworzenie RW", "Wydania RW"),
    PermissionDefinition("stock_issues.update", "Edycja RW", "Wydania RW"),
    PermissionDefinition("stock_issues.post", "Księgowanie RW", "Wydania RW"),
    PermissionDefinition("opening_balance.read", "Odczyt bilansu otwarcia", "Bilans otwarcia"),
    PermissionDefinition("opening_balance.create", "Tworzenie bilansu", "Bilans otwarcia"),
    PermissionDefinition("opening_balance.post", "Księgowanie bilansu", "Bilans otwarcia"),
    PermissionDefinition("part_demands.read", "Odczyt zapotrzebowań", "Zapotrzebowania"),
    PermissionDefinition("part_demands.create", "Tworzenie zapotrzebowań", "Zapotrzebowania"),
    PermissionDefinition("part_demands.update", "Edycja zapotrzebowań", "Zapotrzebowania"),
    PermissionDefinition(
        "part_demands.manage", "Zarządzanie statusem i realizacją", "Zapotrzebowania"
    ),
    PermissionDefinition("purchase_orders.read", "Odczyt zamówień", "Zamówienia"),
    PermissionDefinition("purchase_orders.create", "Tworzenie zamówień", "Zamówienia"),
    PermissionDefinition("purchase_orders.update", "Edycja zamówień", "Zamówienia"),
    PermissionDefinition("purchase_orders.post", "Zmiana statusu zamówienia", "Zamówienia"),
    PermissionDefinition("purchase_orders.cancel", "Anulowanie zamówienia", "Zamówienia"),
    PermissionDefinition("reports.view", "Przeglądanie raportów", "Raporty"),
    PermissionDefinition("settings.company.read", "Odczyt ustawień firmy", "Ustawienia"),
    PermissionDefinition("settings.company.update", "Edycja ustawień firmy", "Ustawienia"),
    PermissionDefinition("settings.vat.manage", "Zarządzanie VAT", "Ustawienia"),
    PermissionDefinition("settings.numbering.manage", "Zarządzanie numeracją", "Ustawienia"),
    PermissionDefinition(
        "settings.notifications.manage", "Zarządzanie powiadomieniami", "Ustawienia"
    ),
    PermissionDefinition("settings.workflow.manage", "Zarządzanie workflow", "Ustawienia"),
    PermissionDefinition("users.read", "Odczyt użytkowników firmy", "Użytkownicy"),
    PermissionDefinition("users.create", "Tworzenie użytkowników", "Użytkownicy"),
    PermissionDefinition("users.update", "Edycja użytkowników", "Użytkownicy"),
    PermissionDefinition("users.deactivate", "Aktywacja kont", "Użytkownicy"),
    PermissionDefinition(
        "users.permissions.manage", "Zarządzanie rolami i uprawnieniami", "Użytkownicy"
    ),
    PermissionDefinition("technician_tasks.read", "Odczyt zadań", "Zadania"),
    PermissionDefinition("technician_tasks.create", "Tworzenie zadań", "Zadania"),
    PermissionDefinition("technician_tasks.update", "Edycja zadań i czasu", "Zadania"),
    PermissionDefinition("technician_tasks.delete", "Usuwanie zadań", "Zadania"),
    PermissionDefinition("order_photos.read", "Odczyt zdjęć", "Zdjęcia zleceń"),
    PermissionDefinition("order_photos.upload", "Dodawanie zdjęć", "Zdjęcia zleceń"),
    PermissionDefinition("order_photos.delete", "Usuwanie zdjęć", "Zdjęcia zleceń"),
    PermissionDefinition("order_photos.annotate", "Adnotowanie zdjęć", "Zdjęcia zleceń"),
)

PERMISSION_BY_CODE = {definition.code: definition for definition in PERMISSION_CATALOG}
PERMISSION_CODES = frozenset(PERMISSION_BY_CODE)


def grouped_permissions() -> dict[str, list[PermissionDefinition]]:
    grouped: dict[str, list[PermissionDefinition]] = {}
    for definition in PERMISSION_CATALOG:
        grouped.setdefault(definition.module, []).append(definition)
    return grouped
