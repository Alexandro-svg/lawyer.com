# lawyer.com parser

Инструменты собирают ссылки на публичные профили California на lawyer.com,
скачивают детали профилей в локальную SQLite-базу и при необходимости импортируют
их в PostgreSQL через Django. Перед использованием убедитесь, что такой сбор и
дальнейшее хранение данных допустимы для вашей цели и соответствуют правилам
источника.

## Что нужно

- Windows PowerShell и Python 3.12+;
- PostgreSQL — только для этапов Django (`migrate` и `import_lawyers.py`);
- доступ к сети — только для реального сбора. Офлайн-проверки сети не используют.

## Установка в Windows PowerShell

```powershell
git clone <YOUR-REPOSITORY-URL>
cd lawyer.com
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Откройте `.env` и укажите локальные параметры PostgreSQL. Файл содержит только
локальные секреты и не должен попадать в Git. `DJANGO_SECRET_KEY` замените на
новую длинную случайную строку.

Создайте пустую PostgreSQL-базу с именем из `POSTGRES_DB`, затем выполните:

```powershell
python manage.py check
python manage.py migrate
```

`manage.py check` проверяет настройки, но не создаёт базу и не запускает парсер.

## Порядок запуска

Все файлы данных ниже являются локальными и игнорируются Git.

1. `python scrape_test.py` создаёт `california_locations.json` со списком городов
   и округов. Скрипт не заменит существующий файл пустым результатом, блок-страницей
   или неожиданной разметкой.
2. `python collect_urls.py` читает `california_locations.json` и создаёт/обновляет
   `california_lawyer_urls.json`. Он обходит города и округа, следует пагинации и
   сохраняет прогресс. Незавершённая локация останется доступной для следующего
   запуска; повторный обход не создаёт дубликаты по slug.
3. Необязательный этап: `python collect_by_practice.py` расширяет список URL по
   специализациям. `python collect_missing_urls.py` — альтернативный поиск ссылок
   по общим разделам. Оба используют тот же `california_lawyer_urls.json`.
4. `python scrape_profiles.py` читает `california_lawyer_urls.json`, скачивает
   профили и создаёт `california_lawyers.db` и `california_lawyers.jsonl`.
5. После `python manage.py migrate` выполните `python import_lawyers.py`, чтобы
   перенести записи из SQLite в PostgreSQL/Django.

`python merge_and_check.py` добавляет URL из существующей локальной SQLite-базы
в файл состояния без удаления собранных ссылок или известного прогресса.

## Проверка без сети

```powershell
python -m unittest -v test_publication.py
python manage.py check
```

Тесты используют временные каталоги, синтетический HTML и подставные ответы;
они не обращаются к lawyer.com и не изменяют локальные выгрузки. Они не
подтверждают, что селекторы соответствуют текущему сайту.

## Что не публикуется

`.gitignore` исключает `.env`, виртуальное окружение, кэш, browser context,
SQLite/JSONL и сгенерированные California JSON-файлы, включая примеры с реальными
данными. Для примеров в документации используйте только синтетические данные.
