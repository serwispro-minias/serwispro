# Pierwszy Super Admin SerwisPRO

1. Zastosuj najpierw przypiętą migrację w kontrolowanym środowisku:
   `flask --app run db upgrade 91c2d4e7f6a8`
2. Uruchom komendę ręcznie na serwerze:
   `flask --app run create-super-admin`
3. Podaj login, e-mail i dane identyfikacyjne. Hasło jest pytane w trybie ukrytym i wymaga potwierdzenia.
4. Komenda nie zapisuje hasła w historii poleceń ani plikach projektu. Hasło jest hashowane mechanizmem Werkzeug przed zapisem.
5. Jeżeli globalne konto Super Admin już istnieje, komenda zakończy się bez tworzenia drugiego konta.

Panel po zalogowaniu jest dostępny pod `/platform-admin/`. Konto Super Admin nie ma `company_id` i nie może być używane jako zwykły użytkownik firmy.

Nie uruchamiaj migracji na produkcyjnej bazie bez kopii zapasowej i próby na osobnej kopii MariaDB.
