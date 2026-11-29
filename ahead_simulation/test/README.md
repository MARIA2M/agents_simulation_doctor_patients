# TPC Cineca Hackathon

Scout-AI project for the TPC Cineca Hackathon.

## Prerequisites

- Ruby 3.3+ (via rbenv recommended)
- Git

## First-time setup

```bash
# 1. Clone / enter the project
cd tpc_cineca_hackathon

# 2. Run the setup script (installs gems + creates endpoint config)
./setup.sh

# 3. Add your API key to the endpoint file
nano ~/.scout/etc/AI/gepeto
```

## Daily use

All commands must be prefixed with `bundle exec` to use the local gems:

```bash
bundle exec scout-ai llm ask -e gepeto "Say hi"
```

## Project structure

```
tpc_cineca_hackathon/
├── Gemfile              # Ruby dependencies
├── .bundle/config       # Bundler config (gems go to vendor/)
├── .ruby-version        # Pins Ruby 3.3.0 for rbenv
├── .gitignore           # Ignores vendor/, keys, etc.
├── setup.sh             # One-shot setup script
├── vendor/              # Local gems (created after bundle install)
└── README.md            # This file
```

## Endpoint configuration

Endpoints live in `~/.scout/etc/AI/<name>`:

```yaml
# ~/.scout/etc/AI/gepeto
backend: openwebui
url: https://gepeto.bsc.es/api
model: gpt-oss:20b
key: sk-eefae1a205eb49b3898282a2c9ef927e
```

## Quick test

```bash
bundle exec scout-ai llm ask -e gepeto "Say hi"
```

## Python usage

```python
from scout_ai import load_agent

agent = load_agent("Planner", endpoint="gepeto")
agent.user("Summarize this project")
message = agent.chat()
print(message.content)
```

## References

- [scout-ai repo](https://github.com/mikisvaz/scout-ai)
- `doc/USER_GUIDE.md` — overview
- `doc/LLM.md` — endpoints and CLI
- `doc/Chat.md` — chat file format
- `doc/Agent.md` — stateful agents
- `python/README.md` — Python SDK
