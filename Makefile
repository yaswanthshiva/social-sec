.PHONY: install playground run test clean

install:
	uv sync

playground:
	uv run adk web event_coordinator_ai_agent --host 127.0.0.1 --port 18081 --reload_agents

run:
	uv run adk api_server event_coordinator_ai_agent --host 127.0.0.1 --port 8080

test:
	uv run pytest tests

clean:
	rm -rf .venv .adk *.db __pycache__ event_coordinator_ai_agent/__pycache__
