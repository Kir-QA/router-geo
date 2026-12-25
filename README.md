# router-geo

Компактные `geoip.dat` и `geosite.dat` для Xray на роутере с малой памятью, с
автоматическим еженедельным обновлением.

Xray держит geo-файлы в памяти целиком: полный `geoip.dat` (~17 МБ), а особенно
`geosite.dat` (~100 МБ у runetfreedom) на роутере с 240 МБ ОЗУ не оставляют места,
и Passwall падает или перезапускается по нехватке памяти. Здесь лежат те же данные,
из которых оставлены только используемые категории; каждая запись скопирована из
источника байт в байт.

## Что внутри

| Файл | Размер | Источник | Что оставлено |
|---|---|---|---|
| `geoip.dat` | ~400 КБ | [Loyalsoldier/geoip] | `RU`, `PRIVATE` |
| `geosite.dat` | ~1,6 МБ | [runetfreedom/russia-v2ray-rules-dat] | 39 категорий: `RU-BLOCKED`, `CATEGORY-RU`, `CATEGORY-PUBLIC-TRACKER`, `GOOGLE`, `YOUTUBE`, `OPENAI`, `TELEGRAM`, … |
| `*.sha256sum` | | | контрольные суммы; Passwall берёт их первыми и не качает файл, если сумма не изменилась |
| `build-info.json` | | | какой релиз источника взят, размеры, число записей |
| [`sets.json`](sets.json) | | | адреса источников и список оставляемых категорий |
| [`build_geo.py`](build_geo.py) | | | сборка: скачать → обрезать → записать (Python 3, без зависимостей) |

## Как обновляется

Каждое воскресенье в 20:30 UTC [GitHub Action](.github/workflows/refresh.yml)
скачивает свежие релизы источников, обрезает их и делает коммит, если содержимое
изменилось. Ручной запуск — кнопка *Run workflow* на странице Action.

Собрать локально:

```sh
python build_geo.py
```

Если в источнике пропадёт хоть одна категория из `sets.json`, сборка падает с
ошибкой, а не выкладывает неполный файл.

## Подключение к Passwall

*Services → Passwall → Rule Manage*:

| Поле | Значение |
|---|---|
| GeoIP Update URL | `https://raw.githubusercontent.com/Kir-QA/router-geo/main/geoip.dat` |
| Geosite Update URL | `https://raw.githubusercontent.com/Kir-QA/router-geo/main/geosite.dat` |
| Enable auto update rules | включено |
| Update Mode | *Every Monday* |
| Update Time(every day) | `1:00` (время роутера; при UTC это 04:00 мск) |

Обновлять по этим адресам нужно **оба** файла: полный `geosite.dat` с адреса по
умолчанию на маленьком роутере не помещается.

Проверить вручную на роутере (та же команда, что выполняет cron):

```sh
lua /usr/share/passwall/rule_update.lua log 'geoip,geosite'
```

Статические копии тех же данных для разовой установки — в
[router-scripts](https://github.com/Kir-QA/router-scripts), `install-geo-compact.sh`.

## Лицензия

Скрипты — MIT. Данные принадлежат их источникам: geoip — [Loyalsoldier/geoip]
(на основе v2fly/geoip и MaxMind GeoLite2), geosite —
[runetfreedom/russia-v2ray-rules-dat] (на основе v2fly/domain-list-community).

[Loyalsoldier/geoip]: https://github.com/Loyalsoldier/geoip
[runetfreedom/russia-v2ray-rules-dat]: https://github.com/runetfreedom/russia-v2ray-rules-dat
