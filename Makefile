.PHONY: install playground run test clean

install:
	uv sync

playground:
	uv run adk web social_sec --host 127.0.0.1 --port 18081 --reload_agents

run:
	uv run adk api_server social_sec --host 127.0.0.1 --port 8080

test:
	uv run pytest tests

clean:
	rm -rf .venv .adk *.db __pycache__ social_sec/__pycache__
