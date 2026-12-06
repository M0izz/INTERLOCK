# INTERLOCK — Simulation Semantics and Golden Fixture
**Document:** `engine/SEMANTICS.md`  
**Status:** Proposed — implementation contract  
**Version:** 1.2 (Revision 3 — owner decisions for metrics, keystone, counterfactuals, optimization and evidence)  
**Applies to:** Engine foundation, deterministic simulation, causal provenance, counterfactual analysis  
**Model classification:** Synthetic demonstration model

> **Revision 3 note.** Adds the owner-approved rules implemented in milestones 7–11: §13.5 recovery definitions, §13.7 result identity, §14.1 optimization, the §15 modification list, the §16 outage definition and signed scores, the §17.3 identity fields and §20A evidence. Nothing in §1–§12 changed.

> **Revision 2 note.** This version applies the approved corrections for audit findings C1–C7 (Critical) and I1–I17 (Important). Items marked **[CONFIRM-n]** were not settled by the approved decisions; their provisional wording must be confirmed or changed by the team before this version is accepted (RULES.md #9).
---
## 1. Purpose
This document defines the mathematical and execution semantics of the INTERLOCK simulation engine.
It is the source of truth for:
- Infrastructure graph evaluation
- Dependency-rule interpretation
- Capacity propagation
- Failure-state transitions
- Backup depletion and restoration
- Delayed dependencies
- Repair and recovery
- Event ordering
- Causal provenance
- Simulation metrics
- Deterministic output and hashing
- The hand-computed golden test fixture
Implementations must follow these definitions exactly.
If code and this document disagree, the implementation must be corrected or the specification must be deliberately revised before the change is accepted.
The engine must not silently introduce additional rules.
## 2. Core modelling principles
### 2.1 Engine is the source of truth
All numerical simulation behaviour belongs in the standalone Python engine.
The engine computes:
- Effective capacity
- Dependency satisfaction
- Backup consumption
- Operating state
- Failure and recovery transitions
- Repair outcomes
- Causal records
- Service-impact metrics
- Intervention outcomes
- Counterfactual differences
- Keystone rankings
The API, database and frontend must not independently calculate these values.
### 2.2 Deterministic execution
For identical:
- Infrastructure model
- Scenario
- Simulation configuration
- Intervention set
The engine must produce identical canonical results.
There must be no unseeded randomness, implicit wall-clock dependency, nondeterministic iteration order or environment-dependent calculation.
### 2.3 Explicit assumptions
Every model parameter must be supplied or have a documented schema-level default.
Missing required parameters must cause validation failure.
The engine must not silently assume that an unknown dependency is healthy, that a missing backup is unlimited, or that an unspecified repair duration is zero.
### 2.4 Synthetic data labelling
The initial demonstration model is synthetic.
All results must be labelled:
**SIMULATED — SYNTHETIC INFRASTRUCTURE MODEL**
A deterministic result is exact only within the specified model. It is not proof that a real-world event will produce the same outcome.
---
## 3. Units and numerical representation
### 3.1 Capacity
Capacity is represented as an integer in basis points:
| Value | Meaning |
|---:|---|
| 0 | 0% |
| 2500 | 25% |
| 5000 | 50% |
| 7500 | 75% |
| 10000 | 100% |
The mathematical interpretation is:
\[
C = \frac{C_{bp}}{10000}
\]
Capacity values must remain within:
\[
0 \le C_{bp} \le 10000
\]
All internal capacity, loss and metric calculations use integer arithmetic. Binary floating-point values must not be used in any calculation or in canonical output. `[C5]`
### 3.2 Time
Time is represented as an integer number of simulation steps.
For the golden fixture:
- One step represents one hour.
- The initial state is \(t=0\).
- The simulation evaluates steps \(t=1,\ldots,T\).
The engine must not use wall-clock time to determine simulation behaviour.
### 3.3 Resource quantities
Backup endurance and repair durations are represented in integer simulation steps.
Budget and intervention costs use integer minor units, such as cents, or another explicitly declared integer unit.
### 3.4 Rounding
When a rule requires division, use a documented deterministic integer rounding policy.
For this specification:
- Ratios are calculated using integer arithmetic.
- Capacity outputs are rounded down to the nearest basis point.
- Every division is floor division on non-negative integers.
- All weights (`service_weight`, edge `weight`, `group_weights`) are non-negative integers. `[C5]`
For example:
\[
\left\lfloor\frac{5000 \times 7500}{10000}\right\rfloor=3750
\]
No implementation may choose its own rounding convention.
---
## 4. Infrastructure graph
INTERLOCK represents infrastructure as a directed dependency graph.
\[
G=(V,E)
\]
Where:
- \(V\) is the set of infrastructure nodes.
- \(E\) is the set of directed dependency edges.
An edge \(u \rightarrow v\) means that node \(v\) depends on an output or service supplied by node \(u\).
### 4.1 Node kinds
Initial supported kinds:
- SOURCE
- ASSET
- SERVICE
- FACILITY
Examples:
| Kind | Example |
|---|---|
| SOURCE | Electricity generation source |
| ASSET | Electrical substation |
| ASSET | Water pumping station |
| SERVICE | Water supply |
| SERVICE | Telecom availability |
| FACILITY | Hospital |
Backup is not a separate graph node in version 1. It is represented by attributes of the infrastructure node it supports.
### 4.2 Required node fields `[C6][I1][I8][I9][I17]`
Each node must define:
- `id` — string, unique
- `name`
- `kind` — one of SOURCE, ASSET, SERVICE, FACILITY
- `nominal_capacity_bp` — integer 0–10000; upper limit for initial capacity and repair restoration
- `initial_capacity_bp` — integer, \(0 \le\) value \(\le\) `nominal_capacity_bp`
- `failure_threshold_bp`
- `operating_threshold_bp`
- `service_weight` — integer \(\ge 0\)
- `backup_enabled` — boolean
- `backup_capacity_bp` — integer 0–10000
- `backup_endurance_steps` — integer \(\ge 0\)
- `backup_activation_threshold_bp` — integer 0–10000
- `repairable` — boolean
- `evidence_status` — one of SYNTHETIC, ASSUMED, VERIFIED
Conditional node fields (§6):
- `composition_rule` — required if the node has more than one input group; forbidden otherwise.
- `group_weights` — map of input group to integer \(\ge 0\) with a sum greater than zero; required only when `composition_rule` is WEIGHTED, or THRESHOLD/CAPACITY_RATIO under [CONFIRM-2].
- `composition_threshold_bp` — integer 0–10000; required only when `composition_rule` is THRESHOLD.
- `composition_required_bp` — integer 1–10000; required only when `composition_rule` is CAPACITY_RATIO.
A node without backup declares `backup_enabled = false`, `backup_capacity_bp = 0`, `backup_endurance_steps = 0` and `backup_activation_threshold_bp = 0`. "None" is not a valid backup value.
Remaining backup endurance is runtime state (§8), not an input field.
Repair duration is declared by each repair action (§10), not by the node.
The schema may contain additional descriptive metadata.
### 4.3 Threshold ordering
The following relationship is mandatory:
\[
0 \le F_i \le O_i \le 10000
\]
Where:
- \(F_i\) is the failure threshold.
- \(O_i\) is the operating threshold.
State interpretation:
| Effective capacity | State |
|---|---|
| \(C_i < F_i\) | FAILED |
| \(F_i \le C_i < O_i\) | DEGRADED |
| \(C_i \ge O_i\) | OPERATIONAL |
If \(F_i=O_i\), the DEGRADED interval is empty.
A capacity exactly equal to the failure threshold is not FAILED.
A capacity exactly equal to the operating threshold is OPERATIONAL.
This removes ambiguity around comparison operators.
### 4.4 Node validation `[C6][I8][I9]`
The following are validation errors:
- `backup_enabled = true` with `backup_endurance_steps = 0`.
- `initial_capacity_bp` greater than `nominal_capacity_bp`.
- An unknown `kind` or `evidence_status` value.
- A missing conditional field required by §6, or a conditional field present where §6 forbids it.
---
## 5. Dependency edges and rules `[I2][I3][I4]`
Every dependency edge must identify:
- `id`
- `source_id`
- `target_id`
- `rule_type` — one of AND, OR, WEIGHTED, THRESHOLD, CAPACITY_RATIO
- `input_group` — string
- `weight` — integer \(\ge 0\); used only by WEIGHTED groups
- `propagation_delay_steps` — integer \(\ge 0\)
- `evidence_status` — one of SYNTHETIC, ASSUMED, VERIFIED
- `required_capacity_bp` — integer 1–10000; required on THRESHOLD and CAPACITY_RATIO edges. **[CONFIRM-3]** Not permitted on AND, OR or WEIGHTED edges.
All references must resolve to valid node IDs.
Duplicate edge IDs are invalid.
Self-dependencies are invalid.
Cycles are rejected in version 1, including cycles that contain delayed edges.
All edges in one input group must share the same `rule_type`; otherwise validation fails.
A THRESHOLD or CAPACITY_RATIO group must contain exactly one edge.
### 5.1 Dependency rule evaluation
Dependency rules operate on the effective capacity of their source nodes, subject to temporal delay semantics (§5.7).
For a target node, edges are grouped by `input_group`.
Each group is evaluated independently.
The resulting group capacities are combined according to §6.
The engine must not infer a rule from edge count or node kind.
### 5.2 AND
AND means all required inputs must be available.
For input capacities \(c_1,\ldots,c_n\):
\[
A_{\text{AND}}=\min(c_1,c_2,\ldots,c_n)
\]
Example:
- Electricity: 9000 bp
- Communications: 6000 bp
\[
A_{\text{AND}}=\min(9000,6000)=6000
\]
The group provides 60% capacity.
### 5.3 OR
OR means the target can use the best available alternative.
\[
A_{\text{OR}}=\max(c_1,c_2,\ldots,c_n)
\]
Example:
- Primary electricity supply: 0 bp
- Backup electricity supply: 8000 bp
\[
A_{\text{OR}}=\max(0,8000)=8000
\]
The group provides 80% capacity.
OR does not imply that capacities from alternatives are added together.
### 5.4 WEIGHTED
WEIGHTED means the group combines inputs according to declared non-negative integer weights.
\[
A_{\text{WEIGHTED}}=
\left\lfloor
\frac{\sum_{i=1}^{n}w_i c_i}
{\sum_{i=1}^{n}w_i}
\right\rfloor
\]
Requirements:
- Every weight must be a non-negative integer.
- The sum of weights must be greater than zero.
- All weights must be explicitly supplied.
- Missing weights cause validation failure.
Example:
- Electricity: 8000 bp, weight 3
- Telecom: 4000 bp, weight 1
\[
A=
\left\lfloor
\frac{(3\times8000)+(1\times4000)}{4}
\right\rfloor
=7000
\]
The group provides 70% capacity.
### 5.5 THRESHOLD `[I3]`
A THRESHOLD group contains exactly one edge. For input capacity \(c\) and \(\theta\) = the edge's `required_capacity_bp`:
\[
A_{\text{THRESHOLD}}=
\begin{cases}
10000 & c\ge\theta\\
0 & c<\theta
\end{cases}
\]
Example:
- Input capacity: 7500 bp
- Required threshold: 7000 bp
The group provides 10000 bp.
If the input falls to 6999 bp, the group provides 0 bp.
Threshold comparison is inclusive.
### 5.6 CAPACITY_RATIO `[I2]`
A CAPACITY_RATIO group contains exactly one edge. For input capacity \(c\) and \(R\) = the edge's `required_capacity_bp`:
\[
A_{\text{RATIO}}=
\min\left(10000,
\left\lfloor\frac{c\times10000}{R}\right\rfloor
\right)
\]
Requirements:
- \(R\) must be between 1 and 10000.
- Required capacity must be explicitly supplied.
- The result is clamped to 10000 bp.
Example:
- Input: 6000 bp
- Required input: 8000 bp
\[
A_{\text{RATIO}}=
\left\lfloor\frac{6000\times10000}{8000}\right\rfloor
=7500
\]
The dependency supplies 75% of required capacity.
### 5.7 Delayed dependencies `[I4][I5]`
Delay is not a `rule_type`. It is expressed only through the edge's `propagation_delay_steps`.
For an edge \(u \rightarrow v\) with delay \(d\), the input read at step \(t\) is:
\[
c_{u\rightarrow v}(t)=C_u(\max(0,\ t-d))
\]
- For \(d \ge 1\), this is the committed effective capacity of step \(t-d\), including any backup support. For \(t-d \le 0\) it is the committed \(t=0\) snapshot (§11).
- For \(d = 0\), it is \(C_u(t)\) as already computed in the current step's topological pass.
A delay of one means the previous step's capacity.
A delay of two means capacity from two steps earlier.
Delay must never be simulated by arbitrarily postponing all dependency evaluation by one step.
---
## 6. Rule composition `[I1]`
A node with exactly one input group uses that group's result directly:
\[
D_i(t)=G_{i,1}(t)
\]
A node with more than one input group must declare `composition_rule`:
- AND: minimum of group outputs.
- OR: maximum of group outputs.
- WEIGHTED: \(\left\lfloor \sum_g w_g G_g \big/ \sum_g w_g \right\rfloor\) using `group_weights`.
- THRESHOLD: \(10000\) if \(A \ge\) `composition_threshold_bp`, otherwise \(0\).
- CAPACITY_RATIO: \(\min\left(10000, \left\lfloor A \times 10000 / \text{composition\_required\_bp} \right\rfloor\right)\).
**[CONFIRM-2]** For node-level THRESHOLD and CAPACITY_RATIO the aggregate \(A\) over several groups is provisionally the group-weighted average \(\left\lfloor \sum_g w_g G_g \big/ \sum_g w_g \right\rfloor\), which requires `group_weights`.
A node with no inbound edges has \(D_i(t)=10000\).
No implicit mixing is permitted.
A node with conflicting rule declarations (mixed rule types in one group, a missing `composition_rule` with several groups, or a `composition_rule` with one group) must fail validation.
---
## 7. Capacity calculation
Each node has a base capacity and dependency availability.
### 7.1 Base capacity `[C3][C4]`
\[
B_i(t)=\min\left(P_i(t),\ T_{i,1}(t),\ldots,T_{i,k}(t)\right)
\]
Where:
- \(P_i(t)\) is the persistent damage level (§9.3).
- \(T_{i,k}(t)\) is the remaining capacity of each temporary effect active at \(t\) (§9.1).
Temporary effects are removed when their event window ends.
Persistent damage is not restored when the event that caused it ends; only a completed repair can raise it (§10).
Explicit interventions act only through the declared model parameters and actions they change (§14).
### 7.2 Dependency capacity
For a node with dependency groups:
\[
D_i(t)=\operatorname{Compose}
\left(
G_{i,1}(t),\ldots,G_{i,n}(t)
\right)
\]
Where each group result is computed using its declared rule.
### 7.3 Effective capacity `[C2]`
For every node (with \(D_i(t)=10000\) for nodes with no inbound edges):
When backup is not supporting the node at step \(t\) (§8):
\[
C_i(t)=
\left\lfloor
\frac{B_i(t)\times D_i(t)}{10000}
\right\rfloor
\]
When backup is supporting the node at step \(t\):
\[
C_i(t)=
\left\lfloor
\frac{B_i(t)\times \max\left(D_i(t),\ \text{backup\_capacity\_bp}_i\right)}{10000}
\right\rfloor
\]
Backup substitutes only for missing dependency supply. It never compensates for the node's own damage.
The engine must not multiply a node's capacity by the same dependency group more than once.
### 7.4 Capacity bounds
All effective capacities are clamped:
\[
0\le C_i(t)\le10000
\]
---
## 8. Backup behaviour `[C1][C2][C6][I10][I11]`
Backup is represented through the node attributes `backup_enabled`, `backup_capacity_bp`, `backup_endurance_steps` and `backup_activation_threshold_bp` (§4.2).
Backup is a finite support mechanism, not a permanent capacity source.
### 8.1 Backup state
Backup state is one of DISABLED, STANDBY, ACTIVE, EXHAUSTED.
Runtime state per node: the backup state and the remaining endurance \(E\).
At \(t=0\):
- `backup_enabled = false`: DISABLED.
- `backup_enabled = true`: STANDBY with \(E(0)=\) `backup_endurance_steps`.
Let \(\theta=\) `backup_activation_threshold_bp`. The primary dependency supply is \(D_i(t)\).
### 8.2 Transition rules
At step \(t\), a node uses only its own committed backup state at \(t-1\), its own committed \(E(t-1)\), and its own \(D_i(t)\) computed in this step's topological pass. The first matching rule applies.
| # | State at t−1 | Condition at t | New state | E(t) | Supports node at t | Record |
|---|---|---|---|---|---|---|
| 1 | DISABLED | any | DISABLED | — | no | none |
| 2 | EXHAUSTED | any | EXHAUSTED | 0 | no | none |
| 3 | ACTIVE | \(D \ge \theta\) | STANDBY | \(E(t-1)\) | no | BACKUP_DEACTIVATED |
| 4 | STANDBY | \(D \ge \theta\) | STANDBY | \(E(t-1)\) | no | none |
| 5 | STANDBY | \(D < \theta\), \(E(t-1) > 0\) | ACTIVE | \(E(t-1)-1\) | yes | BACKUP_ACTIVATED |
| 6 | ACTIVE | \(D < \theta\), \(E(t-1) > 0\) | ACTIVE | \(E(t-1)-1\) | yes | BACKUP_CONTINUED |
| 7 | STANDBY or ACTIVE | \(D < \theta\), \(E(t-1) = 0\) | EXHAUSTED | 0 | no | BACKUP_EXHAUSTED |
### 8.3 Endurance
- Exactly one endurance unit is consumed on each step where backup supports the node (rules 5 and 6), and only then.
- A backup with zero remaining endurance never supports the node. The engine must not provide an additional uncharged step.
- A step that consumes the last unit ends ACTIVE with \(E=0\). If supply then recovers (\(D \ge \theta\)), rule 3 applies: the backup returns to STANDBY with \(E=0\) and is not EXHAUSTED. If supply later falls below \(\theta\), rule 7 applies.
- EXHAUSTED is final for the rest of the run. Version 1 has no recharge.
### 8.4 Restoration and visibility
- If primary supply recovers while backup is ACTIVE, the backup deactivates (rule 3), remaining endurance is preserved, and the node returns to primary dependency operation.
- New backup state and endurance are tentative until Phase 8 (§11). Downstream nodes observe only the resulting effective capacity \(C_i(t)\).
- Every activation, continuation, deactivation and exhaustion is recorded in provenance (§12).
---
## 9. Disruptions and event duration `[C3][C4][I7]`
Events describe external disruptions.
Required fields:
- `id`
- `event_type`
- `start_step` — integer \(\ge 1\)
- `duration_steps` — integer \(\ge 1\)
- `target_ids`
- `damage_effect` — `{ "remaining_capacity_bp": integer 0–10000 }`; an absolute remaining base capacity
- `damage_mode` — TEMPORARY or PERSISTENT
### 9.1 Temporary effects
A TEMPORARY event contributes, for each target, a term \(T_{i,k}(t)=\) `remaining_capacity_bp` while:
\[
start\_step\le t<start\_step+duration\_steps
\]
When the event window ends, its temporary effect is removed.
### 9.2 Persistent damage
A PERSISTENT event lowers the target's persistent damage level at `start_step`.
Persistent damage remains after the event ends; `duration_steps` bounds only the event's active window.
For example, a flood may stop, but a damaged substation remains impaired until repaired.
The golden fixture uses persistent damage.
### 9.3 Damage composition
\[
P_i(0)=\text{initial\_capacity\_bp}_i
\]
\[
P_i(t)=\min\left(\max\left(P_i(t-1),\ r_i(t)\right),\ d_i(t)\right)
\]
Where:
- \(r_i(t)\) is the `restoration_capacity_bp` of a repair completing at \(t\) (§10). If no repair completes at \(t\), the max term is \(P_i(t-1)\). **[CONFIRM-1]** If several repairs complete on the node at \(t\), \(r_i(t)\) is the largest of their restoration values.
- \(d_i(t)\) is the lowest `remaining_capacity_bp` among PERSISTENT events targeting the node with `start_step` \(=t\), or 10000 if there are none.
Damage effects combine by minimum. This prevents accidental addition of damage percentages.
If no event or persistent damage affects the node, its base capacity remains `initial_capacity_bp`.
---
## 10. Repair and recovery `[C4][I8][I9]`
Repairs are explicit actions.
Each repair action specifies:
- `id`
- `target_id`
- `start_step`
- `duration_steps` — integer \(\ge 1\)
- `restoration_capacity_bp` — integer, \(0 \le\) value \(\le\) the target's `nominal_capacity_bp`
- `cost` — integer minor units
Version 1 repair actions have no resource requirements.
A repair action targeting a node with `repairable = false` is a validation error.
Repairs must not happen automatically merely because a disruption ends.
### 10.1 Repair completion
If repair begins at \(s\) and takes \(d\) steps, completion occurs at:
\[
t=s+d
\]
At completion the repair enters §9.3 as \(r_i(t)\):
- It raises the persistent damage level to at least `restoration_capacity_bp`.
- It removes only damage that existed before \(t\). Persistent damage arriving at \(t\) survives.
- It never removes temporary effects.
### 10.2 Repair interruption
Version 1 does not support repair interruption.
If the model requires it, the feature must be explicitly added rather than approximated.
### 10.3 Repair provenance
Every repair completion produces a REPAIR_COMPLETED record (§12) with the action ID, target node, start step, completion step, previous and new restoration level, and previous and new base capacity.
---
## 11. Simulation execution order `[C1][C4][I5][I6]`
This section is normative.
### Validation-time ordering
During validation, compute one deterministic topological ordering over all edges, delayed or not, using Kahn's algorithm with a min-heap of ready nodes keyed by node ID (compared by Unicode code point). This ordering is used for every step.
Cycles must already have been rejected during validation.
### Step 0 — declared initial state
Step 0 is declared, not evaluated:
- \(C_i(0)=\) `initial_capacity_bp`.
- \(P_i(0)=B_i(0)=\) `initial_capacity_bp`.
- Operating states are classified from \(C_i(0)\) per §4.3.
- Backup states are initialised per §8.1.
- **[CONFIRM-5]** \(D_i(0)\) is computed by applying each node's dependency rules to the declared \(C(0)\) values. It is stored only, so that step-1 records have a previous value; it does not change \(C_i(0)\).
- Step 0 produces no causal records and is not counted in metrics.
Every simulation step \(t=1,\ldots,T\) executes in the following order.
### Phase 1 — Apply scheduled external events
Determine the temporary effects active at \(t\) and the persistent damage values \(d_i(t)\).
### Phase 2 — Apply completed repairs
Determine \(r_i(t)\) for repairs completing at \(t\).
Compute \(P_i(t)\) (§9.3) and \(B_i(t)\) (§7.1).
Precedence between same-step events and repairs is defined by the §9.3 formula, not by the order of Phases 1 and 2.
### Phase 3 — Establish evaluation order
Use the ordering computed during validation.
### Phase 4 — Evaluate dependencies, backup and capacity
Evaluate nodes in topological order.
For each node:
1. Read already evaluated upstream capacities for zero-delay dependencies.
2. Read committed historical snapshots for delayed dependencies (§5.7).
3. Evaluate each input group.
4. Compose group outputs into \(D_i(t)\).
5. Apply the §8.2 backup transition rules for this node.
6. Calculate effective capacity \(C_i(t)\) (§7.3).
7. Make \(C_i(t)\) available to downstream zero-delay dependencies.
This prevents artificial propagation delays.
### Phase 5 — Stage backup state
Hold each node's new backup state and remaining endurance as tentative values until Phase 8.
### Phase 6 — Determine state
Classify effective capacity as:
- OPERATIONAL
- DEGRADED
- FAILED
Use the exact threshold comparisons in Section 4.3.
### Phase 7 — Generate causal records
Emit causal records per §12.
### Phase 8 — Commit snapshot
Commit capacities, states, \(P\), \(B\), \(D\), backup states, remaining endurance and causal records together.
No partially evaluated state may be exposed as the final step state.
### Phase 9 — Calculate metrics
Calculate service-level metrics from the committed snapshot.
### 11.1 Two-phase state handling
The engine may calculate tentative state while evaluating nodes.
Timer and resource updates are committed consistently at the end of the step.
No node may read another node's tentative backup state, remaining endurance or repair timer. A node reads only other nodes' effective capacities.
### 11.2 Same-step propagation
For zero-delay dependencies, a failure may propagate through multiple nodes in the same simulation step.
For example:
Flood → Substation → Pump → Water Service → Hospital
If all edges have zero delay, the chain is evaluated in topological order within one step.
The chain must not take five hours simply because there are five edges.
Only declared delays and finite resource endurance create temporal progression.
---
## 12. Causal provenance `[C7][I12]`
Every state-changing transition must produce a CausalRecord.
### 12.1 Common fields
Every record has:
- `record_id`
- `step`
- `node_id`
- `transition_type`
- `rule_type`
- `triggering_event_ids`
- `parent_record_ids`
- `dependency_edge_ids`
- `explanation_code`
### 12.2 Record types
Each record type carries only its own type-specific fields; fields that do not apply to a type are omitted.
| Type | Type-specific fields | Emitted when | Parents | Edges | Triggering events |
|---|---|---|---|---|---|
| EVENT_DAMAGE | `event_id`, `damage_mode`, `previous_damage_level_bp`, `new_damage_level_bp`, `previous_base_capacity_bp`, `new_base_capacity_bp` | \(P\) is lowered by a persistent event, or a temporary effect starts | none | none | the event |
| EVENT_EFFECT_REMOVED | same six fields | a temporary effect ends | the EVENT_DAMAGE record that started the effect | none | the event |
| REPAIR_COMPLETED | `action_id`, `repair_start_step`, `completion_step`, `previous_restoration_level_bp`, `new_restoration_level_bp`, `previous_base_capacity_bp`, `new_base_capacity_bp` | \(P\) is raised by \(r_i(t)\) | none | none | none |
| DEPENDENCY_CHANGE | `previous_dependency_bp`, `new_dependency_bp` | \(D_i(t) \ne D_i(t-1)\) | the CAPACITY_STATE_CHANGE record behind each changed input (same step for \(d=0\); step \(t-d\) for delayed edges) | the edges whose input changed | none |
| BACKUP_ACTIVATED, BACKUP_CONTINUED, BACKUP_DEACTIVATED, BACKUP_EXHAUSTED | `previous_backup_state`, `new_backup_state`, `previous_remaining_endurance_steps`, `new_remaining_endurance_steps` | §8.2 rules 5, 6, 3 and 7 | this step's DEPENDENCY_CHANGE record for the node, if any; CONTINUED and EXHAUSTED also include the last record that consumed endurance | all inbound edges of the node | none |
| CAPACITY_STATE_CHANGE | `previous_capacity_bp`, `new_capacity_bp` (effective capacity), `previous_state`, `new_state` | effective capacity or operating state changes | every record of this node and step with a lower `n`; if a BACKUP_* record is among them and no DEPENDENCY_CHANGE record exists this step, also the node's most recent DEPENDENCY_CHANGE record | the union of its parents' edges | none |
**[CONFIRM-7]** A BACKUP_ACTIVATED record for a node with no DEPENDENCY_CHANGE record at any step (dependency below \(\theta\) since \(t=0\)) has no parents and uses `explanation_code = INITIAL_DEPENDENCY_BELOW_THRESHOLD`.
Field meanings:
- Damage level: the persistent level \(P\) for persistent damage; for a temporary effect, that effect's own remaining capacity, with 10000 meaning absent.
- Restoration level: \(P\) immediately before and after the repair is applied.
- `triggering_event_ids` holds only the event that directly caused the record. Downstream records reach the event through their parents.
- `rule_type`: on DEPENDENCY_CHANGE, BACKUP_* and CAPACITY_STATE_CHANGE records, the node's governing rule (`composition_rule` if the node has several groups, otherwise its single group's `rule_type`); null on event and repair records and on nodes without inbound edges.
- `explanation_code` **[CONFIRM-4]** is one of: `EVENT_PERSISTENT_DAMAGE`, `EVENT_TEMPORARY_DAMAGE`, `EVENT_TEMPORARY_EFFECT_ENDED`, `REPAIR_COMPLETED`, `UPSTREAM_CAPACITY_CHANGED`, `BACKUP_ACTIVATED`, `BACKUP_CONTINUED`, `BACKUP_DEACTIVATED`, `BACKUP_EXHAUSTED`, `CAPACITY_STATE_CHANGED`, `INITIAL_DEPENDENCY_BELOW_THRESHOLD`.
### 12.3 Record IDs and parent relationships
`record_id` is `R-{step}-{node_id}-{n}`, where `n` counts from 1 for each node and step, over emitted records only, in this fixed transition order:
1. EVENT_DAMAGE
2. EVENT_EFFECT_REMOVED
3. REPAIR_COMPLETED
4. DEPENDENCY_CHANGE
5. BACKUP_* (at most one per node and step)
6. CAPACITY_STATE_CHANGE
Parent IDs must exist.
Every parent precedes its child in execution order: an earlier step, an upstream node earlier in the same step's topological pass, or a lower `n` for the same node and step. Parent references therefore cannot form cycles.
`parent_record_ids` is sorted per §17.1.
The engine distinguishes direct event causes, upstream dependency causes, backup exhaustion causes, repair causes and intervention causes through `transition_type`, `triggering_event_ids` and parents.
### 12.4 Explanation integrity
The UI may format and display causal records.
It must not invent causal explanations from node names or graph topology.
If provenance is unavailable, the UI must explicitly display that the cause is unresolved.
---
## 13. Metrics `[C5][I14][I15][I16]`
Metrics are calculated from committed snapshots.
### 13.1 Service nodes
The designated service set \(S\) is every node of kind SERVICE or FACILITY.
A service weight of zero is allowed and contributes nothing.
Weights on SOURCE and ASSET nodes are ignored by the primary service-impact metric.
### 13.2 Weighted service loss
In integer weight·bp units:
\[
L(t)=
\sum_{i\in S}
w_i\left(10000-C_i(t)\right)
\]
Where \(w_i\) is the declared integer service weight.
### 13.3 Cumulative disruption
For horizon \(T\):
\[
L_{total}=\sum_{t=1}^{T}L(t)
\]
The initial state at \(t=0\) is not counted as a disruption interval.
### 13.4 Failed service count
\[
F(t)=
\sum_{i\in S}
\mathbf{1}[State_i(t)=FAILED]
\]
### 13.5 Recovery time
- For each \(i \in S\), `first_recovery_step` is the first step \(t \ge 1\) at which \(i\) is OPERATIONAL after having been non-OPERATIONAL at an earlier step \(\ge 1\).
- For the run, `full_recovery_step` is the first step at which every node in \(S\) is OPERATIONAL after any node in \(S\) was non-OPERATIONAL at an earlier step \(\ge 1\).
- If the event does not occur within the horizon, the value is `null`.
- Sustained recovery is not reported in version 1.
### 13.6 No double counting
The primary service-loss metric must not sum both a failed upstream asset and its downstream service loss: asset losses never enter \(L\).
Each service or facility node is counted at its own declared weight, even when it depends on another counted service.
Asset-level impact may be reported separately, but must not be added to the service-loss objective.
---
### 13.7 Result identity
Every simulation result carries the `model_id` of the exact canonical model that produced it (§17.3). Metrics are computed only for a result whose `model_id` equals that of the supplied model; matching node IDs are not sufficient.

Recovery (§13.5) is reported as `first_recovery_step` per service — the first step \(t \ge 1\) at which the service is OPERATIONAL after being non-OPERATIONAL at an earlier step \(\ge 1\), otherwise null — and `full_recovery_step`, the first step at which every service is OPERATIONAL after some service was non-OPERATIONAL at an earlier step \(\ge 1\), otherwise null (always null with no services). Zero-weight services count in \(F(t)\) and recovery but add nothing to \(L(t)\).

---
## 14. Intervention semantics
An intervention is an explicit action that modifies a model parameter or schedules a resource action.
Examples:
- Extend backup endurance
- Add a backup generator
- Repair a damaged asset
- Change dispatch priority
Repair-crew resources are not modelled in version 1.
Every intervention must declare:
- ID
- Type
- Target
- Start step
- Duration, if applicable
- Cost
- Parameter changes
- Resource requirements
Interventions must not mutate the original scenario.
Every run must preserve the original model and scenario inputs.

Version 1 supports two intervention types, and only these:
- `REPAIR`: adds a repair action (§10) with its required `cost`.
- `BACKUP_ENDURANCE_EXTENSION`: raises `backup_endurance_steps` on an existing backup-enabled node to a larger value; the candidate declares its own `cost`.

Costs are integers \(\ge 0\) in minor units (§3.3). Resource requirements are not modelled in version 1 (§23).

### 14.1 Intervention optimization
Inputs: a total `budget` (integer \(\ge 0\)) and at most **12** candidate interventions with unique IDs. Larger requests are rejected; no approximate search is used.
Every subset of candidates is considered. A subset is feasible when its total cost \(\le\) budget and it holds at most one endurance extension per node (two would set the same parameter). The empty subset is always feasible and equals the baseline. Every feasible subset is simulated by the engine.
Subsets are ranked lexicographically, lowest first, by:
1. Total service loss \(L_{total}\) (§13.3)
2. Failed-service steps \(\sum_{t=1}^{T} F(t)\) (§13.4)
3. Total cost
4. Number of interventions
5. The sorted intervention IDs (Unicode code point order)

The first subset is selected. The status is NO_CANDIDATES, NO_FEASIBLE_INTERVENTIONS (only the empty subset is feasible), NO_IMPROVEMENT (the empty subset ranks first) or IMPROVED. Relative improvement is \(\lfloor (L_b - L_{opt}) \cdot 10000 / L_b \rfloor\) bp, and null when \(L_b = 0\). Results are optimal only among the declared candidates for this model.
---
## 15. Counterfactual semantics
INTERLOCK reports **model-based counterfactuals**.
A counterfactual run changes one or more explicitly declared inputs while preserving all other initial conditions.
For a baseline result \(R_b\) and intervention result \(R_i\):
\[
\Delta L=L_b-L_i
\]
Positive \(\Delta L\) indicates reduced disruption.
The comparison must use:
- Identical graph
- Identical initial capacities
- Identical event schedule
- Identical simulation horizon
- Identical engine version
- Identical numerical rules
Only the declared intervention or changed assumption may differ.

Permitted modifications, applied in order to copies of the baseline inputs:
- Add, remove or change an event. A change may set `start_step`, `duration_steps` or `remaining_capacity_bp`.
- Add, remove or change a repair. A change may set `start_step`, `duration_steps` or `restoration_capacity_bp`.
- Change `backup_endurance_steps` on an existing backup-enabled node.

Everything else is rejected. That includes adding a backup, changing backup capacity or activation threshold, changing nodes, dependencies or service definitions (kind, service weight), and changing the horizon. Every modified input must pass full validation.
Two runs are comparable only when their horizons are equal and their canonical models are equal apart from `backup_endurance_steps`. Otherwise the comparison is rejected.
"Identical event schedule" above applies except where the declared modification changes events.

The engine must not claim that a counterfactual proves what would have happened in the real world.
---
## 16. Keystone analysis
Keystone analysis evaluates the systemic impact of controlled failure injections.
For each eligible node:
1. Create a copy of the baseline scenario.
2. Inject the declared failure.
3. Run the deterministic simulation.
4. Calculate service impact.
5. Compare against baseline.
Impact score:
\[
K_i=L_i-L_{baseline}
\]
Where \(L_i\) is the cumulative service loss after the injected failure.
The declared failure of node \(i\) is a TEMPORARY effect with `remaining_capacity_bp = 0` for steps \(1..T\), event ID `KEYSTONE-OUTAGE-{i}`. Repairs cannot remove it (§10.1) and backup cannot mask it (§8). Step 0 is unchanged. Every node is eligible unless the caller lists specific node IDs.
\(K_i\) is signed and never clamped. A negative score is valid: an outage can push a downstream backup into supplying more than a degraded primary would. Scores are classified NEGATIVE, ZERO or POSITIVE. They apply to this model and scenario only.
Rank nodes by descending impact.
Tie-break by ascending node ID.
Pairwise analysis may be added after the single-node implementation is verified.
Graph centrality metrics may be reported separately.
They must not be substituted for simulated impact.
---
## 17. Determinism and canonical output
### 17.1 Stable ordering
Sort:
- Nodes by ID
- Edges by ID
- Events by start step and ID
- Interventions by start step and ID
- Causal records by the tuple (step: integer, node_id: compared by Unicode code point, n: integer) **[CONFIRM-6]**
- Metrics by declared metric name
### 17.2 Canonical serialization
Before hashing:
- Use integer capacity units.
- Use integer time and cost units.
- Sort all object keys.
- Serialize using a fixed canonical JSON representation.
- Exclude non-deterministic metadata.
- Use a documented encoding, such as UTF-8.
Canonical output contains only integers, strings, booleans and null. A floating-point value is a serialization error.
### 17.3 Hash scope
The run hash must cover:
- Canonical model
- Canonical scenario
- Simulation configuration
- Interventions
- Engine semantics version
The result hash must cover canonical output.

Implemented as SHA-256 over §17.2 canonical JSON (UTF-8):
- `model_id = "MODEL-" + H(canonical model)`.
- `run_id = "RUN-" + H({semantics_version, model, scenario, configuration: {horizon_steps}, interventions})`, where interventions is the declared list of applied changes (counterfactual modifications or selected optimizer candidates) and `[]` for a plain run.
- `result_hash = H(canonical result)`; the result includes `model_id`.

No request metadata or timestamp is ever an input to any hash.
Timestamps indicating when a run was requested must not affect simulation hashes.
---
# 18. Golden fixture — synthetic flood cascade `[I13][I17]`
This fixture is the reference example for the first engine implementation.
It is deliberately small enough to calculate manually.
It demonstrates:
- Persistent event damage
- Zero-delay propagation
- Dependency capacity
- Backup activation
- Backup exhaustion
- Threshold transitions
- Causal provenance
- Service-level metrics
## 18.0 Simulation configuration
- Horizon \(T = 4\).
- No interventions.
- No repair actions.
## 18.1 Nodes
All capacities are basis points.
| ID | Name | Kind | Nominal | Initial | Failure threshold | Operating threshold | Service weight | Repairable | Evidence |
|---|---|---|---:|---:|---:|---:|---:|---|---|
| GRID | Grid supply | SOURCE | 10000 | 10000 | 1000 | 8000 | 0 | true | SYNTHETIC |
| SUB | Substation | ASSET | 10000 | 10000 | 1000 | 8000 | 0 | true | SYNTHETIC |
| PUMP | Water pump | ASSET | 10000 | 10000 | 1000 | 8000 | 0 | true | SYNTHETIC |
| WATER | Water service | SERVICE | 10000 | 10000 | 2000 | 8000 | 1 | true | SYNTHETIC |
| HOSP | Hospital service | FACILITY | 10000 | 10000 | 3000 | 8000 | 2 | true | SYNTHETIC |
No node declares `composition_rule`; each has at most one input group.
All nodes are initially OPERATIONAL.
## 18.2 Edges
| Edge | Source | Target | Rule | Input group | Weight | Required capacity | Delay | Evidence |
|---|---|---|---|---|---:|---:|---:|---|
| E1 | GRID | SUB | CAPACITY_RATIO | G1 | 1 | 10000 | 0 | SYNTHETIC |
| E2 | SUB | PUMP | CAPACITY_RATIO | G1 | 1 | 10000 | 0 | SYNTHETIC |
| E3 | PUMP | WATER | CAPACITY_RATIO | G1 | 1 | 10000 | 0 | SYNTHETIC |
| E4 | WATER | HOSP | CAPACITY_RATIO | G1 | 1 | 10000 | 0 | SYNTHETIC |
## 18.3 Event
Event ID: `FLOOD-01`
- `event_type`: FLOOD
- `start_step`: 1
- `duration_steps`: 1
- `target_ids`: [SUB]
- `damage_effect`: `{ "remaining_capacity_bp": 0 }`
- `damage_mode`: PERSISTENT
The flood itself is active at step 1 only.
The substation remains damaged until repaired.
No repair action is present in this fixture.
## 18.4 Backup configuration
| Node | backup_enabled | backup_capacity_bp | backup_endurance_steps | backup_activation_threshold_bp |
|---|---|---:|---:|---:|
| GRID | false | 0 | 0 | 0 |
| SUB | false | 0 | 0 | 0 |
| PUMP | true | 10000 | 2 | 10000 |
| WATER | false | 0 | 0 | 0 |
| HOSP | false | 0 | 0 | 0 |
PUMP's backup activates when \(D_{PUMP}(t) < 10000\).
The backup supports the pump's dependency loss for the declared endurance.
It does not repair the upstream substation.
## 18.5 Hand calculation
### Initial state: t = 0
- All nodes: \(C=10000\), OPERATIONAL, \(D=10000\). \(P_{SUB}=B_{SUB}=10000\).
- PUMP backup: STANDBY, \(E=2\). Other nodes: DISABLED.
- Not counted in metrics.
### Step 1
- \(P_{SUB}(1)=\min(\max(10000, -), 0)=0\), so \(B_{SUB}(1)=0\).
- \(C_{GRID}(1)=10000\).
- \(D_{SUB}(1)=\min(10000,\lfloor 10000\times10000/10000\rfloor)=10000\); \(C_{SUB}(1)=\lfloor 0\times10000/10000\rfloor=0\) → FAILED (\(0<1000\)).
- \(D_{PUMP}(1)=0<10000\); rule 5: STANDBY→ACTIVE, \(E=2-1=1\); \(C_{PUMP}(1)=\lfloor 10000\times\max(0,10000)/10000\rfloor=10000\) → OPERATIONAL.
- \(C_{WATER}(1)=10000\), \(C_{HOSP}(1)=10000\) → OPERATIONAL.
- \(L(1)=1(10000-10000)+2(10000-10000)=0\); \(L_{total}=0\).
### Step 2
- The flood window has ended; the damage is persistent, so \(P_{SUB}(2)=0\) and \(C_{SUB}(2)=0\).
- \(D_{PUMP}(2)=0\); rule 6: ACTIVE→ACTIVE, \(E=1-1=0\); \(C_{PUMP}(2)=10000\).
- \(C_{WATER}(2)=C_{HOSP}(2)=10000\).
- \(L(2)=0\); \(L_{total}=0\).
### Step 3
- \(C_{SUB}(3)=0\).
- \(D_{PUMP}(3)=0\), \(E(2)=0\); rule 7: ACTIVE→EXHAUSTED; no support; \(C_{PUMP}(3)=\lfloor 10000\times0/10000\rfloor=0\) → FAILED.
- \(C_{WATER}(3)=0\) → FAILED (\(0<2000\)). \(C_{HOSP}(3)=0\) → FAILED (\(0<3000\)).
- \(L(3)=1(10000-0)+2(10000-0)=30000\); \(L_{total}=30000\).
The zero-delay chain propagates through all downstream nodes within this step.
It does not take an additional hour per edge.
### Step 4
- No repair is scheduled. PUMP backup stays EXHAUSTED (rule 2).
- All affected nodes remain failed.
- \(L(4)=30000\); \(L_{total}=60000\).
## 18.6 Expected golden output
Capacity / state per step:
| Step | GRID | SUB | PUMP | WATER | HOSP |
|---:|---|---|---|---|---|
| 0 | 10000 OPERATIONAL | 10000 OPERATIONAL | 10000 OPERATIONAL | 10000 OPERATIONAL | 10000 OPERATIONAL |
| 1 | 10000 OPERATIONAL | 0 FAILED | 10000 OPERATIONAL | 10000 OPERATIONAL | 10000 OPERATIONAL |
| 2 | 10000 OPERATIONAL | 0 FAILED | 10000 OPERATIONAL | 10000 OPERATIONAL | 10000 OPERATIONAL |
| 3 | 10000 OPERATIONAL | 0 FAILED | 0 FAILED | 0 FAILED | 0 FAILED |
| 4 | 10000 OPERATIONAL | 0 FAILED | 0 FAILED | 0 FAILED | 0 FAILED |
Dependency capacity \(D\), PUMP backup state and metrics per step:
| Step | D_SUB | D_PUMP | D_WATER | D_HOSP | PUMP backup | PUMP E | L(t) | L_total | F(t) |
|---:|---:|---:|---:|---:|---|---:|---:|---:|---:|
| 0 | 10000 | 10000 | 10000 | 10000 | STANDBY | 2 | 0 (not counted) | — | 0 |
| 1 | 10000 | 0 | 10000 | 10000 | ACTIVE | 1 | 0 | 0 | 0 |
| 2 | 10000 | 0 | 10000 | 10000 | ACTIVE | 0 | 0 | 0 | 0 |
| 3 | 10000 | 0 | 0 | 0 | EXHAUSTED | 0 | 30000 | 30000 | 2 |
| 4 | 10000 | 0 | 0 | 0 | EXHAUSTED | 0 | 30000 | 60000 | 2 |
GRID has no inbound edges (\(D=10000\)). GRID, SUB, WATER and HOSP backups are DISABLED at every step. \(P_{SUB}\) is 10000 at step 0 and 0 at steps 1–4.
Expected cumulative service disruption:
\[
L_{total}=60000 \text{ weight·bp}
\]
Expected final failed nodes:
- SUB
- PUMP
- WATER
- HOSP
Expected final operational nodes:
- GRID
Expected recovery metrics:
- `first_recovery_step`: WATER `null`, HOSP `null`.
- `full_recovery_step`: `null`.
Expected backup behaviour:
- Activated at step 1 (rule 5).
- Continued at step 2 (rule 6), consuming the last endurance unit.
- Exhausted at step 3 (rule 7).
- No backup support at steps 3 and 4.
Expected flood behaviour:
- Event active at step 1 only.
- Persistent damage remains after the event ends.
Expected propagation:
- Once backup is exhausted, zero-delay propagation reaches HOSP in the same step (step 3).
## 18.7 Expected causal records
In execution order:
| # | record_id | transition_type | Change | parent_record_ids | dependency_edge_ids | triggering_event_ids | explanation_code |
|---:|---|---|---|---|---|---|---|
| 1 | R-1-SUB-1 | EVENT_DAMAGE | event FLOOD-01, PERSISTENT; damage level 10000→0; base capacity 10000→0 | — | — | FLOOD-01 | EVENT_PERSISTENT_DAMAGE |
| 2 | R-1-SUB-2 | CAPACITY_STATE_CHANGE | 10000→0; OPERATIONAL→FAILED | R-1-SUB-1 | — | — | CAPACITY_STATE_CHANGED |
| 3 | R-1-PUMP-1 | DEPENDENCY_CHANGE | D 10000→0 | R-1-SUB-2 | E2 | — | UPSTREAM_CAPACITY_CHANGED |
| 4 | R-1-PUMP-2 | BACKUP_ACTIVATED | STANDBY→ACTIVE; endurance 2→1 | R-1-PUMP-1 | E2 | — | BACKUP_ACTIVATED |
| 5 | R-2-PUMP-1 | BACKUP_CONTINUED | ACTIVE→ACTIVE; endurance 1→0 | R-1-PUMP-2 | E2 | — | BACKUP_CONTINUED |
| 6 | R-3-PUMP-1 | BACKUP_EXHAUSTED | ACTIVE→EXHAUSTED; endurance 0→0 | R-2-PUMP-1 | E2 | — | BACKUP_EXHAUSTED |
| 7 | R-3-PUMP-2 | CAPACITY_STATE_CHANGE | 10000→0; OPERATIONAL→FAILED | R-1-PUMP-1, R-3-PUMP-1 | E2 | — | CAPACITY_STATE_CHANGED |
| 8 | R-3-WATER-1 | DEPENDENCY_CHANGE | D 10000→0 | R-3-PUMP-2 | E3 | — | UPSTREAM_CAPACITY_CHANGED |
| 9 | R-3-WATER-2 | CAPACITY_STATE_CHANGE | 10000→0; OPERATIONAL→FAILED | R-3-WATER-1 | E3 | — | CAPACITY_STATE_CHANGED |
| 10 | R-3-HOSP-1 | DEPENDENCY_CHANGE | D 10000→0 | R-3-WATER-2 | E4 | — | UPSTREAM_CAPACITY_CHANGED |
| 11 | R-3-HOSP-2 | CAPACITY_STATE_CHANGE | 10000→0; OPERATIONAL→FAILED | R-3-HOSP-1 | E4 | — | CAPACITY_STATE_CHANGED |
`rule_type` is null on record 1 and CAPACITY_RATIO on records 2–11.
No other records exist:
- The flood window ending at step 2 produces no record, because the damage is persistent.
- PUMP's effective capacity does not change at step 1 (backup holds it at 10000), so there is no CAPACITY_STATE_CHANGE for PUMP at step 1.
- PUMP's \(D\) does not change at step 3 (0→0), so there is no DEPENDENCY_CHANGE for PUMP at step 3.
- Step 4 produces no records.
Canonical output order (§17.1):
- Step 1: R-1-PUMP-1, R-1-PUMP-2, R-1-SUB-1, R-1-SUB-2.
- Step 2: R-2-PUMP-1.
- Step 3: R-3-HOSP-1, R-3-HOSP-2, R-3-PUMP-1, R-3-PUMP-2, R-3-WATER-1, R-3-WATER-2.
This section is the hand-computed reference for the golden fixture.
---
# 19. Required tests
The initial test suite must include the following.
## 19.1 Validation tests
- Duplicate node ID rejected.
- Duplicate edge ID rejected.
- Unknown source node rejected.
- Unknown target node rejected.
- Invalid capacity rejected.
- Negative weight rejected.
- Non-integer weight rejected.
- Zero total weighted denominator rejected.
- Zero required capacity rejected.
- Invalid threshold ordering rejected.
- Negative delay rejected.
- Cyclic graph rejected, including cycles through delayed edges.
- Missing required parameter rejected.
- Backup enabled with zero endurance rejected.
- Initial capacity above nominal capacity rejected.
- Repair restoration above nominal capacity rejected.
- Repair on a node with `repairable = false` rejected.
- Event or repair `duration_steps` below 1 rejected.
- THRESHOLD or CAPACITY_RATIO group with more than one edge rejected.
- Mixed rule types within one input group rejected.
- Node with several input groups and no `composition_rule` rejected.
- Unknown `evidence_status` rejected.
## 19.2 Rule tests
- AND returns minimum.
- OR returns maximum.
- WEIGHTED returns the documented integer result.
- THRESHOLD is inclusive at its boundary.
- CAPACITY_RATIO clamps at 10000.
- `propagation_delay_steps` reads \(C_u(\max(0, t-d))\).
- Multiple groups use the declared composition rule.
## 19.3 Simulation tests
- Zero-delay chain propagates within one step.
- Explicit delayed edge propagates only after its delay.
- Persistent damage remains after event termination.
- Temporary damage ends after event termination.
- Backup activates at the declared threshold.
- Backup endurance decreases exactly once per supported step.
- Backup does not provide an extra step after exhaustion.
- Rule 3: deactivation preserves remaining endurance, including a remainder of zero.
- Rule 7: exhaustion is final; backup never reactivates, even after supply recovers.
- Backup never compensates for the node's own damage.
- Repairs restore capacity only at their declared completion step.
- Persistent damage arriving in the same step as a repair completion survives.
- A repair does not remove a temporary effect.
- A repair never lowers the persistent damage level.
- Failure and operating threshold boundaries are correct.
## 19.4 Provenance tests
- Every state-changing transition has a causal record.
- Parent record IDs resolve.
- Parent references contain no cycles.
- Every parent precedes its child in execution order.
- Record IDs follow `R-{step}-{node_id}-{n}`.
- Each record carries only the fields of its type.
- Backup exhaustion has an explicit cause.
- Repair completion identifies its action.
- Same-step propagation identifies upstream causal records.
- Unexplained transitions are rejected or explicitly marked unresolved.
## 19.5 Determinism tests
- Same inputs produce identical canonical results.
- Same inputs produce identical result hashes.
- Node input ordering does not change results.
- Edge input ordering does not change results.
- Event input ordering does not change results.
- Intervention input ordering does not change results where the actions are semantically independent.
- Float serialization cannot alter the canonical hash.
- Canonical output containing a floating-point value is rejected.
## 19.6 Golden fixture test
The implementation must compare its output against:
`tests/fixtures/flood_expected.json`
The expected file must be manually derived from this document and committed by the team.
The implementation agent must not generate the expected values by running its own simulation.
The comparison must cover:
- Every step's node capacities
- Every step's operating states
- Backup state and remaining endurance
- Service loss
- Cumulative service loss
- Final failed-node set
- Required causal relationships (§18.7)
## 19.7 Metric tests
- Asset-exclusion test: in a model where an ASSET node has `service_weight > 0` and effective capacity below 10000, \(L(t)\) must equal the loss computed over \(S\) only.
---
# 20. Adversarial verification
A passing test suite is not sufficient by itself.
The implementation must be challenged with deliberate faults.
At minimum, introduce each fault separately and verify that a test fails.
| Mutation | Expected failure |
|---|---|
| Change `<` to `<=` for failure threshold | Boundary test fails |
| Do not decrement backup endurance | Backup test fails |
| Give backup one extra step | Golden fixture fails |
| Change OR from max to min | OR test fails |
| Change weighted denominator | Weighted test fails |
| Read previous snapshot for zero-delay edges | Same-step propagation test fails |
| Remove a causal parent ID | Provenance test fails |
| Restore flood damage automatically | Persistent damage test fails |
| Include asset losses in service metric | Asset-exclusion metric test (§19.7) fails |
| Change canonical node ordering | Determinism test fails |
The team must record which mutation was introduced and which test caught it.
A mutation that does not cause a test failure indicates a test coverage gap.
---
# 21. Repository verification rules
The repository must include:
- `scripts/verify`
- Unit tests
- Golden fixture
- Determinism test
- Mutation-test instructions
- A documented Python version
- Dependency lock or pinned dependencies
The verification script must:
1. Run formatting and static checks.
2. Run schema validation tests.
3. Run unit tests.
4. Run the golden fixture test.
5. Run determinism checks.
6. Return a non-zero exit code on failure.
A task is not complete until verification passes.
---
# 20A. Evidence, assumptions and uncertainty
Evidence is declared, never inferred. An optional **evidence register** accompanies the model and scenario:
- `claims`: each has `id`, `subject_type`, `subject_id`, `status`, `references` and an optional `note`.
  - `subject_type` is NODE or EDGE (model, DECLARED information), or EVENT, REPAIR or INTERVENTION (scenario or optimizer candidates, CONFIGURED information).
  - `status` is VERIFIED, ASSUMED or SYNTHETIC.
  - Each reference has a non-empty `source` and `reference`.
- `gaps`: each has `id`, `subject_type`, `subject_id`, `reason` and an optional `note`. The reason is NO_RECORD, COLLECTION_FAILED, OUT_OF_SCOPE or NOT_OBSERVED_IN_WINDOW.

Validation rejects the whole request and names the claim ID, subject type and subject ID. It never downgrades a claim. It rejects when:
- a VERIFIED claim has no reference, or any reference is malformed;
- a node or edge declares `evidence_status = VERIFIED` and no VERIFIED claim with a reference covers it;
- any ID is unknown, duplicated or malformed.

ASSUMED and SYNTHETIC claims need no reference. Schema validation alone never makes anything verified.

Each subject's effective status is the single distinct status among its declared `evidence_status` and its claims. It is CONFLICTING when they disagree and MISSING when there is none.
- MISSING is not evidence of absence: `absence_confirmed` is always false. A missing-evidence item is still simulated exactly as declared.
- Coverage reports totals per status, and MISSING counts per gap reason; missing items with no gap count as NOT_DOCUMENTED.
- Simulation outputs are SIMULATED_OUTCOME information. A result depends on unverified inputs whenever any subject is not VERIFIED.

Uncertainty is reported as UNQUANTIFIED. No probability, confidence value or statistical certainty is produced.

Material influence is established only deterministically, for each non-VERIFIED subject:
- NODE: the keystone outage score (§16).
- EVENT and REPAIR: removal, measured as \(L_{variant} - L_{baseline}\).
- EDGE and INTERVENTION: UNQUANTIFIED, because §15 permits no such change.

A subject is material when its loss change is not zero.

---
# 22. Implementation boundaries
The engine must be a standalone package.
It must not import:
- FastAPI
- Database clients
- Frontend code
- LLM SDKs
- External services
The API may call the engine.
The frontend may render the engine's output.
Neither may reproduce engine calculations.
The LLM may:
- Convert user language into a proposed scenario.
- Validate and explain a scenario.
- Summarize engine-produced causal records.
- Explain computed comparisons using supplied result IDs.
The LLM may not:
- Compute capacity.
- Decide whether a node fails.
- Invent causal parent relationships.
- Calculate optimization outcomes.
- Generate synthetic metrics for failed API requests.
Every proposed scenario must pass engine validation before execution.
---
# 23. Version 1 exclusions
The following are explicitly out of scope:
- Cyclic dependency solving
- Stochastic failure simulation
- Probabilistic risk prediction
- Real-time sensor ingestion
- GIS-based geospatial propagation
- Dynamic network topology
- Repair interruption
- Repair resource modelling and multi-crew scheduling
- Calibrated real-world confidence probabilities
- Machine-learning failure prediction
These features may be considered in later versions.
Their absence must not be hidden by UI placeholders.
---
# 24. Acceptance criteria
The engine foundation is accepted only when:
1. All model and scenario schemas validate correctly.
2. All supported dependency rules match this document.
3. Zero-delay propagation follows topological ordering.
4. Declared delays are respected.
5. Backup activation and depletion match the golden fixture.
6. Persistent and temporary damage behave differently as specified.
7. Repairs follow explicit completion times.
8. Causal provenance is complete and internally consistent.
9. Service metrics exclude infrastructure assets.
10. The golden fixture passes.
11. Repeated runs produce identical canonical outputs.
12. The adversarial mutation suite detects the specified faults.
13. The API and frontend contain no independent simulation calculations.
**The engine is not considered complete because a graph animates or a dashboard displays plausible values. It is complete only when its outputs satisfy the mathematical contract, the golden fixture and the adversarial verification suite.**
