# Blauwater OT-Lab-CTF - convenience targets
.PHONY: help up up-openplc down stop logs ps reset flags randomize-flags build

help:
	@echo "Blauwater OT-Lab-CTF"
	@echo "  make up            - build + start the lab (soft-PLC, default)"
	@echo "  make up-openplc    - start with the authentic OpenPLC runtime"
	@echo "  make down          - stop and remove containers"
	@echo "  make reset         - down + wipe scoreboard progress volume"
	@echo "  make logs          - follow all logs"
	@echo "  make ps            - container status"
	@echo "  make flags         - regenerate scoreboard hashes from .env"
	@echo "  make randomize-flags - replace flags with random ones (play blind)"
	@echo ""
	@echo "Published: scoreboard :$${PORT_SCOREBOARD:-8000}  corporate :$${PORT_CORPORATE:-8080}"
	@echo "           scada :$${PORT_SCADA:-8050}  jumpbox ssh :$${PORT_JUMPBOX_SSH:-2222}"

up:
	docker compose up -d --build
	@$(MAKE) --no-print-directory ps

up-openplc:
	COMPOSE_PROFILES=openplc docker compose up -d --build
	@$(MAKE) --no-print-directory ps

down:
	docker compose down --remove-orphans

stop:
	docker compose stop

reset:
	docker compose down -v --remove-orphans

logs:
	docker compose logs -f --tail=60

ps:
	docker compose ps

flags:
	python3 scripts/gen_flags.py

randomize-flags:
	python3 scripts/gen_flags.py --randomize
