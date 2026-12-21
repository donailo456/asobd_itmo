COMPOSE = docker compose --env-file .env.local

.PHONY: run stop gen load schema kafka-schema setup teardown streamer-start streamer-stop
run:
	mkdir -p volume/prometheus volume/grafana volume/kafka
	chmod a+w volume/kafka
	LOCAL_UID=$$(id -u) LOCAL_GID=$$(id -g) $(COMPOSE) up -d --build --wait

stop:
	$(COMPOSE) down

gen:
	python3 scripts/generate.py

load:
	python3 scripts/load.py

schema:
	python3 scripts/schema.py schema

kafka-schema:
	python3 scripts/schema.py kafka-schema

setup:
	$(MAKE) schema
	$(MAKE) kafka-schema
	$(MAKE) gen
	$(MAKE) load

teardown: streamer-stop
	python3 scripts/schema.py teardown

streamer-start:
	$(COMPOSE) up -d --build --no-deps streamer

streamer-stop:
	$(COMPOSE) --profile streamer stop streamer
