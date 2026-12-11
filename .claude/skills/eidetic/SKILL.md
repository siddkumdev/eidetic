---
name: eidetic
description: Check an access request for risky permission combinations and past decisions, then record a person's decision. Use when someone asks whether a person should get a role, or asks about access, roles or past decisions at this company.
---

# Eidetic

Run commands from the project folder. Say only what the command or query returned. The data does not record anyone's gender: use names or "they".

## An access request

1. Run `python -m eidetic check "<person>" "<role>" --json`. If a name is refused, show the suggestion and ask which they meant.
2. Explain each risk in plain words. Show each route exactly as returned, joined with ` -> `. Never add or invent a step. If `holds_role` or `already_exists` is set, say so first.
3. Summarise up to three past decisions on the same risk, with who decided, why, and whether each is still active. They are sorted by how close they are to this request, not by date, so name the newest by its `decided_at`.
4. Ask the person for: approved or denied; the reason; their name (the approver); if approved, the expiry date and any conditions (required when there is a risk); and which past decisions they relied on, if any.
5. Never choose or recommend the outcome. Never run `decide` until the person has answered. Never fill in a missing answer yourself.
6. Run `decide` with exactly their answers, then report the saved ids:
   `python -m eidetic decide "<person>" "<role>" --outcome approved|denied --reason "..." --approver "..." [--expires YYYY-MM-DD] [--conditions "..."] [--cites DEC-0001,DEC-0002]`
   If it refuses, tell the person why and ask again. Do not change their answers to get it through.

## When the answer is no, or someone asks "what if"

- **Who could do it instead:** `python -m eidetic cover "<person>" "<role>"` lists people in the same division who could take the role today with no forbidden pair. Each was proved by granting the role inside a rolled-back transaction and scanning that person. Offer these as options; the reviewer still chooses.
- **What a change would do:** `python -m eidetic whatif "<person>" "<role>" --cut member:<person-or-team-id>:<team-id>` (or `grant:<holder-id>:<role-id>`, `perm:<role-id>:<permission>`, `--grant <holder-id>:<role-id>`). It makes the change in a transaction, measures who loses or gains what and which risks remain, then rolls back. Nothing is saved; say so.
- **A precedent that went wrong:** `python -m eidetic taint` lists approvals whose grantee later paid a supplier they set up, and every decision that cited them. If a past decision you are about to mention is in a chain, say so plainly.
- **Was a decision edited?** `python -m eidetic verify` checks every decision's seal.
- **Past reasons in words:** `python -m eidetic search "<words>"` searches decision reasons and conditions with Relate's vector and full-text indexes together (so "approval" also finds "approvals"); each hit says what found it.

These read only. Never present a what-if as a change that was made.

## Other questions about the company

Use the `relate` MCP tools: `get_schema`, then `read_cypher` (its argument is `statement`). They are read-only. Show the Cypher you ran, so the answer can be checked. Count a grant only while it is in force: `since` empty or not after the date, and `expires` empty or not before it.

Teams nest, so a person's roles include those of every team above them:
`(:Person)-[:MEMBER_OF]->{0,5}(:Person|Team)-[:HAS_ROLE]->(:Role)-[:GRANTS]->(:Permission)-[:PART_OF]->(:Risk)`
