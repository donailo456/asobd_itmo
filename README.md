# ЭнергоСбыт

Учебный проект объединяет три лабораторные работы по ClickHouse, Kafka и Airflow.

## Запуск

Нужны Docker Compose v2, Python 3 и Make. Порты и учётные данные для локального запуска заданы в `.env.local`. Ссылка `.env` позволяет пользоваться обычным `docker compose` с теми же значениями.

```bash
make run
make airflow-wait
make setup
```

| Сервис | Адрес |
| --- | --- |
| HTTP API | http://localhost:8082 |
| Airflow | http://localhost:8081 |
| Kafka UI | http://localhost:8080 |
| ClickHouse HTTP / native | localhost:8123 / localhost:9000 |
| Kafka | localhost:9092 |
| Prometheus | http://localhost:9090 |
| Grafana | http://localhost:3000/d/energosbyt |

Для Grafana и Airflow локальные учётные данные по умолчанию — `admin` / `admin`. Запросы ко всем трём работам собраны в [коллекции Postman](api/energosbyt.postman_collection.json).

- `make schema` создаёт кластерную схему. `make kafka-schema` создаёт топики, Kafka-таблицы и представления после основной схемы.
- `make gen` создаёт шесть CSV в `data/`. Генератор выдаёт 1 000 объектов, 1 100 счётчиков, 1 000 собственников, три версии тарифа, 1 200 строк привязок и 36 000 счетов.
- `make load` по очереди заменяет содержимое таблиц из CSV. Загрузка ждёт отправки строк в шарды. При повторном запуске реплицируемые таблицы очищаются перед вставкой, поэтому версии привязок и дубли счетов не накапливаются. На время загрузки каждый справочник кратковременно пуст.
- `make teardown` убирает таблицы, их пути в Keeper, завершённые задачи DDL, топики и группы потребителей лабораторной. `make stop` останавливает стек. Данные контейнеров хранятся в `volume/`.

## Лабораторная 1 · SCD в ClickHouse

В первой работе эти сценарии выполнялись на одном узле ClickHouse. В текущем стеке API выполняет те же операции через кластер. Обновление ФИО реализует SCD 1, история двух телефонов — SCD 3, версии тарифов с интервалами — SCD 2. Счета сохраняют цену тарифа на момент начисления.

### Ручная проверка сценариев

Примеры ниже выполняются после `make setup`. Для примеров используется объект №1 и связанные с ним записи первого шарда; запросы к ClickHouse выполняются через `docker compose exec -T energosbyt_ch1 clickhouse-client --query 'SQL'`.

| Сценарий | HTTP-действие и SQL-проверка | Что видно |
| --- | --- | --- |
| SCD 1 | `PATCH /users/1` с `{"fio":"Петров Пётр Петрович"}`; `SELECT fio FROM energosbyt.dim_users_dist FINAL WHERE id=1` | Текущее ФИО новое; в логической версии `FINAL` старого нет. |
| SCD 3 | Дважды `PATCH /users/1` с разными `phone`; `SELECT phone,phone_prev FROM energosbyt.dim_users_dist FINAL WHERE id=1` | Последний и предпоследний телефон. |
| SCD 2 | `GET /tariffs?date=2025-10-31` и `GET /tariffs?date=2025-11-01`; `SELECT valid_from,valid_to,price_day_kwph FROM energosbyt.dim_tariffs_dist FINAL ORDER BY valid_from` | Цены 500 и 570 копеек, интервалы не пересекаются. |
| Старый счёт | `SELECT price,created_at FROM energosbyt.fact_invoice_dist WHERE realty_id=1 ORDER BY created_at LIMIT 1`; сравнить с тарифом на месяц счёта | Сумма сохранена по исторической цене. |
| Корректировка | `POST /realty/1/readings` с датой из периода; `SELECT reading_date,day_kw FROM energosbyt.fact_meter_readings_dist FINAL WHERE realty_id=1 AND reading_date='2026-10-01'` | Одна, последняя версия показания. |
| Замена счётчика | `POST /realty/1/gauges` с `{"gauge_id":2}`; `SELECT gauge_id,sign,version FROM energosbyt.fact_gauge_bindings_dist FINAL WHERE realty_id=1` | Прежняя активная установка аннулирована, новая имеет увеличенную версию. |
| Удаление ошибки | `INSERT INTO energosbyt.dim_gauges VALUES (999999,'Ошибка','',now())`; `ALTER TABLE energosbyt.dim_gauges DELETE WHERE id=999999`; `SELECT count() FROM energosbyt.dim_gauges WHERE id=999999` | После завершения мутации ошибочная строка удалена. |

Для удаления можно дождаться мутации запросом `SELECT is_done FROM system.mutations WHERE database='energosbyt' AND table='dim_gauges' ORDER BY create_time DESC LIMIT 1`. В этой лабораторной правка собственника через `ReplacingMergeTree` оставляет физическую старую строку до фонового слияния; `FINAL` показывает текущее логическое состояние.

### HTTP API

`GET /ping`, `GET/PATCH /users/{id}`, `GET /realty/{id}`, `POST/GET /realty/{id}/readings`, `GET /realty/{id}/invoices`, `GET /tariffs?date=YYYY-MM-DD`, `POST /realty/{id}/gauges`. Тела запросов и ответы — JSON; ошибки имеют поле `message`. API не использует авторизацию согласно заданию.

Код сервиса разделён по слоям. `app/http_api.py` обрабатывает маршруты и JSON, `app/validation.py` проверяет входные данные, `app/service.py` выполняет правила SCD, `app/repositories.py` содержит SQL-запросы, `app/clickhouse.py` отвечает за HTTP-подключение к ClickHouse. `app/server.py` запускает сервер. Локальные проверки: `python3 -m unittest discover -s tests`.

## Лабораторная 2 · Кластер ClickHouse и Kafka

ClickHouse хранит показания и платежи в трёх шардах с двумя репликами на каждом. Три узла Keeper согласуют репликацию и распределённый DDL. Kafka разделяет оба потока по шардам. Grafana читает метрики из Prometheus и ClickHouse.

`make streamer-start` запускает поток. `make streamer-stop` останавливает продюсер с отправкой накопленных сообщений. Каждый запуск заново проигрывает датасет. Перед повторной отправкой выполните `make teardown` и `make setup`, чтобы платежи не продублировались.

### Устройство проекта

- `GET /realty/{id}/payments` сортирует платежи от новых к старым, возвращает заданную страницу и общее число платежей.
- `sql/` содержит локальную схему, Distributed-обёртки и шаблон Kafka DDL. `scripts/` управляет кластерной схемой и подготовкой CSV. `streamer/` разделяет чтение датасета, формирование событий и отправку батчей.
- `config/` и `grafana/` содержат конфигурацию кластера и мониторинга. Дашборд автоматически подключает оба источника данных и отображает шесть панелей из задания.

### Ключи и партиции

| Таблица | Ключ сортировки | Партиция |
| --- | --- | --- |
| `dim_realty`, `dim_gauges`, `dim_users` | `id` | Одна |
| `dim_tariffs` | `(id, valid_from)` | Одна |
| `fact_gauge_bindings` | `(realty_id, gauge_id, version)` | Одна |
| `fact_meter_readings` | `(realty_id, reading_date)` | Месяц показания |
| `fact_invoice` | `(realty_id, deadline)` | Месяц срока оплаты |
| `fact_payments` | `(realty_id, created_at, invoice_deadline)` | Месяц срока оплаты счёта |

Небольшие справочники шардируются по `(id - 1) % 3`. Обновления собственника и версии тарифа с одинаковым идентификатором остаются на одном шарде. Для фактов применяется `(realty_id - 1) % 3` и соответствующий ему Kafka-топик. Аннулирование и установка с одним ключом могут схлопнуться в одной партиции. Корректировки показаний приходят в партицию исходной даты. Чтение с `SETTINGS final=1` применяет схлопывание на узлах до слияния фоновых частей.

Показания нарастают по каждому счётчику и начинаются заново при его замене. Дашборд считает потребление как разность между соседними показаниями одного счётчика, группирует по месяцу показания и сравнивает платежи со счетами по месяцу начисления. При вычислении собираемости срок оплаты переносится на предыдущий месяц. Частичная оплата может произойти после срока и всё равно попасть в месяц исходного счёта.

### Проверка

Для запросов можно использовать коллекцию в `api/` или выполнить следующие команды. Проверку отказа удобнее проводить после `make setup`, перед запуском полного потока.

```bash
ch() { docker compose exec -T energosbyt_ch1 clickhouse-client --query "$1"; }
send() {
  docker compose exec -T energosbyt_kafka kafka-console-producer \
    --bootstrap-server localhost:9092 --topic gauges_shard1
}
probe() {
  printf '{"realty_id":1,"user_id":1,"tariff_id":1,"gauge_id":1001,"reading_date":"2026-10-01","day_kw":%s,"night_kw":300,"created_at":"2026-10-01 %s"}\n' "$1" "$2" | send
}
replicas() {
  ch "SELECT hostName(), count(), max(day_kw)
      FROM clusterAllReplicas('energosbyt', energosbyt.fact_meter_readings)
      WHERE realty_id=1 AND reading_date='2026-10-01'
      GROUP BY hostName() ORDER BY hostName()"
}
probe 1250 21:00:00
# После обработки сообщения должны ответить только ch1 и ch2.
replicas
docker compose stop energosbyt_ch2
probe 1260 22:00:00
# Первая реплика принимает исправление во время простоя второй.
ch "SELECT day_kw FROM energosbyt.fact_meter_readings FINAL
    WHERE realty_id=1 AND reading_date='2026-10-01'"
docker compose start energosbyt_ch2
docker compose exec -T energosbyt_ch2 clickhouse-client \
  --query 'SYSTEM SYNC REPLICA energosbyt.fact_meter_readings'
replicas
curl -fsS 'http://localhost:8082/realty/1/readings?date_from=2026-10-01&date_to=2026-10-01'
curl -fsS 'http://localhost:8082/realty/1/payments?limit=10&offset=0'
```

После коррекции API возвращает одну строку с `day_kw=1260`. После восстановления реплики обе содержат исправление. Физическое количество версий может отличаться во время фонового слияния.

После полного прогона продюсера можно сравнить все шарды и суммы.

```bash
ch "SELECT hostName(), count()
    FROM clusterAllReplicas('energosbyt', energosbyt.fact_meter_readings)
    GROUP BY hostName() ORDER BY hostName()"
ch "SELECT (SELECT sum(price) FROM energosbyt.fact_payments_dist) AS paid,
           (SELECT sum(price) FROM energosbyt.fact_invoice_dist) AS charged"
docker compose exec -T energosbyt_kafka kafka-consumer-groups \
  --bootstrap-server localhost:9092 --describe --all-groups
```

Ожидаются три пары реплик с сопоставимыми объёмами на всех шардах, `0 < paid < charged`, 36 месяцев потребления на дашборде и нулевой lag после обработки очереди.

### Результаты локального прогона

Контрольное показание увидели только реплики `ch1` и `ch2`. Пока `ch2` была остановлена, API вернул одно показание с исправленным значением `day_kw=1260`. После запуска и `SYSTEM SYNC REPLICA` обе реплики содержали это значение.

Полный поток дал 1 096 000 актуальных показаний. На каждой реплике первого шарда было 366 064 строки, на каждой реплике второго и третьего — по 364 968. Все шесть Kafka-групп догнали брокер до нулевого lag. Платежи составили 2 608 650 000 копеек из 2 898 500 000 начисленных, 3 600 счетов имели два платежа. Prometheus видел все девять узлов, а запросы Grafana вернули 36 месяцев потребления и собираемости.

После `make teardown` топики, группы и завершённые задачи Keeper были удалены. Повторный `make setup` занял 33 секунды. Официальный автогрейдер локально прошёл обе стадии: 2 проверки совместимости с первой лабораторной и 13 проверок второй.

## Лабораторная 3 · Ежемесячная витрина Airflow

`energosbyt_billing` собирает витрину каждое 11-е число в 03:00 по Москве. Снимите паузу в Airflow после `make setup`. DAG берёт месяц из начала интервала прогона и читает счета со сроками оплаты в следующем месяце. Например, интервал с 11 ноября по 11 декабря даёт витрину ноября со счетами к оплате в декабре.

`mart_billing` хранит одну строку на объект в месячной партиции. Ключ сортировки `realty_id` позволяет найти объект внутри выбранного месяца. Счета и платежи агрегируются по объекту и сроку оплаты до соединения, поэтому несколько платежей не умножают сумму начислений. Валидация сверяет число строк витрины с числом счетов и сравнивает суммы начислений. Проверка опирается на правило учебного набора об одном счёте на объект в месяц.

`bad_payments` хранит платежи без счёта с той же парой `(realty_id, invoice_deadline)`. Партиция соответствует месяцу срока оплаты. Успешная ветка `quarantine` пересобирает эту партицию для повторного прогона. Ошибка сходимости останавливает прогон на `validate_billing` после двух повторов. Задача `summary` выполняется после успешной ветки и пишет месяц и суммы в лог.

`dags/energosbyt_billing.py` определяет граф задач. SQL и доступ к ClickHouse через Airflow connection `energosbyt_ch` вынесены в `dags/energosbyt_billing_pipeline/`.

### Проверка сценариев

Сценарии ниже удобно начинать сразу после `make setup`. Откройте DAG во вкладке Grid. Даты вводите в часовом поясе Москвы или переводите в UTC с сохранением момента запуска. Для повтора используйте Clear целого прогона. В Postman сначала выполните **Get Airflow token** и **Unpause billing DAG**. Запрос **Trigger billing month** задаёт явное окно ноября.

| Сценарий | Действие | Ожидаемый результат |
| --- | --- | --- |
| Первый прогон | Trigger с логической датой `2023-12-15 00:00` | Зелёная ветка `publish`. Партиция `202311` с 1000 строками. |
| Бэкфилл | Trigger на `2024-01-15 00:00` и `2024-02-15 00:00` | Партиции `202311`, `202312` и `202401` содержат по 1000 строк. |
| Повтор | Clear ноябрьского прогона | Итоги и число строк совпадают с первым прогоном. |
| Карантин | `make demo-orphan`, затем Clear ноября | Зелёная ветка `quarantine`. В `bad_payments_dist` появляется платёж на 100 копеек для объекта 999999. Итоги витрины прежние. `make demo-fix` убирает тестовый платёж из факта и карантина. |
| Баг | Временно замените `totals.charged` на `totals.charged + 1` в списке полей вставки. Повторите ноябрьский прогон. | `validate_billing` после двух повторов становится красной. В логе видны ожидаемые и фактические начисления. Восстановите SQL и повторите прогон. |

Для сверки в ClickHouse используйте функцию `ch` из примера выше.

```bash
ch "SELECT billing_month, count(), sum(charged), sum(paid), sum(debt)
    FROM energosbyt.mart_billing_dist GROUP BY billing_month ORDER BY billing_month"
ch "SELECT count(), sum(price) FROM energosbyt.fact_invoice_dist
    WHERE deadline >= '2023-12-01' AND deadline < '2024-01-01'"
ch "SELECT * FROM energosbyt.bad_payments_dist WHERE realty_id = 999999"
```

### Результаты локального прогона

Через REST API Airflow запустили ноябрь, декабрь и январь с логическими датами из таблицы. Airflow вывел окна из расписания. В каждом прогоне `publish` и `summary` завершились со статусом `success`, а `quarantine` получила `skipped`.

| Партиция | Строк | Начислено, коп. | Оплачено, коп. |
| --- | ---: | ---: | ---: |
| `202311` | 1000 | 75 000 000 | 67 500 000 |
| `202312` | 1000 | 77 500 000 | 69 750 000 |
| `202401` | 1000 | 77 500 000 | 69 750 000 |

После Clear ноября значения всех трёх месяцев сохранились. После `make demo-orphan` два прогона подряд выполнили `quarantine` и `summary`. В ClickHouse осталась одна карантинная запись без изменений в витрине. `make demo-fix` удалил тестовый платёж.

При искусственном завышении начислений `refresh_billing_month` завершилась успешно, а `validate_billing` упала после двух повторов. В журнале Airflow ожидалось 75 000 000 коп., в витрине было 75 001 000 коп. После восстановления SQL и повторного Clear прогон завершился через `publish`, а начисления вернулись к 75 000 000 коп.

## GitHub Actions

При Pull Request в `main` или `master` шаблонный workflow `.github/workflows/energosbyt.lab.yml` читает `LAB=3` из `.labrc` и запускает проверки всех трёх работ.
