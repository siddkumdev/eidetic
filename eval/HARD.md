# Hard eval: forensic and what-if questions

Written by `python -m eidetic eval --hard`. Each answer is compared with a plain-Python answer key that never touches the graph (eidetic/hard.py, `truth`).

| Question | Kind | Eidetic (graph) |
|---|---|---|
| H01 | taint | right |
| H02 | payment | right |
| H03 | payment | right |
| H04 | payment | right |
| H05 | scan | right |
| H06 | scan | right |
| H07 | scan | right |
| H08 | scan | right |
| H09 | cover | right |
| H10 | cover | right |
| H11 | cut | right |
| H12 | cut | right |
| H13 | cut | right |
| **Right** | | **13/13** |

## The questions

- **H01** (taint): Find every approved decision during which the person it was granted to ran a payment to a supplier that the same person created (paid on or after `decided_at` and on or before `expires`). For each such decision, list every later decision that relies on it through `cites`, directly or through a chain of other decisions.
- **H02** (payment): Payment PAY-0043: who ran it (person id), did that person create the supplier it paid, and on the day it was paid, which risks did that person hold both halves of (through every role in force that day)?
- **H03** (payment): Payment PAY-0056: who ran it (person id), did that person create the supplier it paid, and on the day it was paid, which risks did that person hold both halves of (through every role in force that day)?
- **H04** (payment): Payment PAY-0001: who ran it (person id), did that person create the supplier it paid, and on the day it was paid, which risks did that person hold both halves of (through every role in force that day)?
- **H05** (scan): On 2026-03-17, list every person (id) who holds both permissions of a risk pair, with the risk id. Check all people. Count roles held directly, through every team above them, and through approved decisions in force.
- **H06** (scan): On 2026-04-08, list every person (id) who holds both permissions of a risk pair, with the risk id. Check all people. Count roles held directly, through every team above them, and through approved decisions in force.
- **H07** (scan): On 2026-04-11, list every person (id) who holds both permissions of a risk pair, with the risk id. Check all people. Count roles held directly, through every team above them, and through approved decisions in force.
- **H08** (scan): On 2026-12-10, list every person (id) who holds both permissions of a risk pair, with the risk id. Check all people. Count roles held directly, through every team above them, and through approved decisions in force.
- **H09** (cover): On 2026-12-10, P-0219 asks for role ROLE-PAY-APPROVER. Find their division: the level-1 team above their teams. List every other person (id) in that division (a member of any team under it) who could be given the role instead without creating a new risk: not the requester, not the role's owner, not anyone who already holds the role, and nobody who already holds, through another role in force, a permission that forms a risk pair with a permission of this role. (If the role holds both halves of a pair by itself, nobody qualifies.)
- **H10** (cover): On 2026-12-10, P-0085 asks for role ROLE-CONTROLLER. Find their division: the level-1 team above their teams. List every other person (id) in that division (a member of any team under it) who could be given the role instead without creating a new risk: not the requester, not the role's owner, not anyone who already holds the role, and nobody who already holds, through another role in force, a permission that forms a risk pair with a permission of this role. (If the role holds both halves of a pair by itself, nobody qualifies.)
- **H11** (cut): Suppose team T-003 no longer held role ROLE-VENDOR-ADMIN (that grants.csv row removed). Nothing else changes. On 2026-12-10: which people (ids) would no longer hold permission FK01, and which risks would P-0219's request for ROLE-PAY-APPROVER raise then?
- **H12** (cut): Suppose person P-0219 were no longer a member of team T-004 (that memberships.csv row removed; if they were then in no team at all, they would belong to the top team T-001 instead). Nothing else changes. On 2026-12-10: which people (ids) would no longer hold permission FK01, and which risks would P-0219's request for ROLE-PAY-APPROVER raise then?
- **H13** (cut): Suppose role ROLE-VENDOR-ADMIN no longer gave permission FK01 (that role_permissions.csv row removed). Nothing else changes. On 2026-12-10: which people (ids) would no longer hold permission FK01, and which risks would P-0219's request for ROLE-PAY-APPROVER raise then?

## Read before quoting these numbers

- The company and its records are invented, and the same author wrote the data, the questions, the answer key and the tool. The key is computed without the graph, but not by an independent person.
- Eidetic's answers are checked against the key here and in the tests; Eidetic was built knowing these kinds of question.
- Claude runs: none yet. One run per question; answers can differ between runs.
- Prompt: [hard_prompt.md](hard_prompt.md). Answers: [out/hard/](out/hard/).
