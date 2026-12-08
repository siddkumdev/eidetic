# AccessRecall

Before you grant access, see what it combines with and what you decided last time.

AccessRecall is being built for the Relate by Neo4j Hackathon (December 2026). It uses
[Relate](https://github.com/relatedb/relate), an embedded graph database, to find risky permission
combinations that a new role would create, including ones inherited through nested teams.

**Status: work in progress.** The sample company, the saved graph and the risk queries exist.
The `check` and `decide` commands and the Claude Code integration are not written yet.

## Run what exists

Needs Python 3.11 or newer. No API key.

```
pip install -r requirements.txt
python -m accessrecall reset
python -m unittest
```

`reset` copies the committed graph in `data/seed` to a working copy in `data/work`.
`python -m accessrecall generate` and `python -m accessrecall build --force` recreate the data and the graph.

## What is in the graph

People belong to teams, which sit inside other teams. People and teams hold roles, roles grant
permissions, and certain pairs of permissions form a risk. Past access decisions are stored with
their reasons and link to the earlier decisions they relied on.

All people, the company and the data are invented. The risk pairs are examples of separation of duties.

## Tools

Built during the hackathon with Relate 1.5.0 and Python, with substantial help from Claude Code
(Anthropic), which wrote much of the code under my direction.

## Licence

Apache-2.0. See [LICENSE](LICENSE).
