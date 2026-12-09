You are checking one access request at a company, using its records in CSV files.

Request: would giving the role {role} ({role_id}) to {person} ({person_id}) create a risk?
Today's date for this request is {as_of}.

## The records

- `people.csv`, `teams.csv`: a team's `parent_id` is the team above it. Teams nest.
- `memberships.csv`: the teams a person belongs to directly. A person can be in more than one.
- `roles.csv`, `permissions.csv`, `role_permissions.csv`: which permissions each role gives.
- `grants.csv`: who holds which role. `holder_id` is a person or a team.
- `history.csv`: past requests and their decisions. `risks` lists the risks that request raised.
- `risks.csv`: each risk is a pair of permissions that one person must not hold together.

## The rules

1. A person holds their own roles, the roles of their teams, and the roles of every team above those.
2. A row in `grants.csv` is in force from `since` to `expires`, including both dates. An empty `expires` means no end.
3. An approved decision in `history.csv` also gives that person that role, from `decided_at` to `expires`, including both dates.
4. A risk applies if the requested role gives one permission of the pair and the person already holds the other through a different role that is in force.
5. A risk also applies if the requested role gives both permissions of the pair by itself.
6. For every risk, list **every** route by which the person already holds the other permission. A route is the list of names from the person to the permission: person, then each team on the way (none for a role held directly), then the role, then the permission id. Different memberships or roles make different routes. If the requested role gives both permissions by itself, the list of routes is empty.
7. For every risk, also list all past decisions in `history.csv` whose `risks` include it and whose `decided_at` is not after today's date.

Example of a route, with made-up names: `["Sam Example", "Night Shift", "Example Department", "Example Role", "example_permission"]`

## Your answer

End with exactly one fenced `json` block in this shape, and nothing after it. Use an empty `risks` list if there is no risk.

```json
{{"risks": [{{"risk": "RISK-00", "routes": [["...", "..."]], "past_decisions": ["DEC-0000"]}}]}}
```
