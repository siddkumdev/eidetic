You are answering one question about a company, using its records in CSV files.

## The records

- `people.csv`, `teams.csv`: a team's `parent_id` is the team above it. Teams nest; `level` 0 is the whole company.
- `memberships.csv`: the teams a person belongs to directly. A person can be in more than one.
- `roles.csv`, `permissions.csv`, `role_permissions.csv`: which permissions each role gives. `owner_id` owns the role.
- `grants.csv`: who holds which role. `holder_id` is a person or a team.
- `history.csv`: past requests and their decisions. `cites` lists earlier decisions a decision relied on.
- `risks.csv`: each risk is a pair of permissions that one person must not hold together.
- `vendors.csv`: suppliers, with the person who created each. `payments.csv`: payments, with the person who ran each.

## The rules

1. A person holds their own roles, the roles of their teams, and the roles of every team above those.
2. A row in `grants.csv` is in force from `since` to `expires`, including both dates. An empty `expires` means no end.
3. An approved decision in `history.csv` also gives that person that role, from `decided_at` to `expires`, including both dates.
4. A person holds both halves of a risk on a date if, through roles in force that day, they hold both of its permissions.

## The question

{question}

## Your answer

End with exactly one fenced `json` block in this shape, and nothing after it. Use ids, not names. Use empty lists where nothing applies.

```json
{shape}
```
