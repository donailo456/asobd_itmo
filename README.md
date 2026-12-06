# ЭнергоСбыт · Лабораторная работа №2

ClickHouse хранит показания и платежи в трёх шардах с двумя репликами на каждом. Три узла Keeper согласуют репликацию и распределённый DDL. Kafka разделяет оба потока по шардам. Приложение читает данные через Distributed-таблицы, а Grafana получает метрики из Prometheus и ClickHouse.

## Запуск

Нужны Docker Compose v2, Python 3 и Make. Порты и учётные данные для локального запуска заданы в `.env.local`. Ссылка `.env` позволяет пользоваться обычным `docker compose` с теми же значениями.

```bash
make run
make setup
make streamer-start
```

| Сервис | Адрес |
| --- | --- |
| HTTP API | http://localhost:8081 |
| Kafka UI | http://localhost:8080 |
| ClickHouse HTTP / native | localhost:8123 / localhost:9000 |
| Kafka | localhost:9092 |
| Prometheus | http://localhost:9090 |
| Grafana | http://localhost:3000/d/energosbyt |

В задании порт 8080 указан для обоих веб-сервисов. Kafka UI использует 8080, API использует отдельный порт из `APP_PORT`. Для Grafana локальные учётные данные по умолчанию — `admin` / `admin`.

- `make schema` создаёт кластерную схему. `make kafka-schema` создаёт топики, Kafka-таблицы и представления после основной схемы.
- `make gen` создаёт шесть CSV в `data/`. Генератор выдаёт 1 000 объектов, 1 100 счётчиков, 1 000 собственников, три версии тарифа, 1 200 строк привязок и 36 000 счетов.
- `make load` по очереди заменяет содержимое таблиц из CSV. Загрузка ждёт отправки строк в шарды. При повторном запуске реплицируемые таблицы очищаются перед вставкой, поэтому версии привязок и дубли счетов не накапливаются. На время загрузки каждый справочник кратковременно пуст.
- `make streamer-stop` останавливает продюсер с отправкой накопленных сообщений. Каждый запуск заново проигрывает датасет. Для нового чистого прогона выполните `make teardown`, затем `make setup`; иначе повторный прогон добавит дубли платежей.
- `make teardown` убирает таблицы, их пути в Keeper, завершённые задачи DDL, топики и группы потребителей лабораторной. `make stop` останавливает стек. Данные контейнеров хранятся в `volume/`.

## Устройство проекта

- `app/` содержит HTTP-обработчик, валидацию, сервис и репозитории. В контракте показаний сохранены включительные даты и одна актуальная строка на дату. `GET /realty/{id}/payments` сортирует платежи от новых к старым, возвращает заданную страницу и общее число платежей.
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

## Проверка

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
curl -fsS 'http://localhost:8081/realty/1/readings?date_from=2026-10-01&date_to=2026-10-01'
curl -fsS 'http://localhost:8081/realty/1/payments?limit=10&offset=0'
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
