# INTERLOCK — Simulation Semantics and Golden Fixture
**Document:** `engine/SEMANTICS.md`  
**Status:** Proposed — implementation contract  
**Version:** 1.0  
**Applies to:** Engine foundation, deterministic simulation, causal provenance, counterfactual analysis  
**Model classification:** Synthetic demonstration model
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
All internal capacity calculations use integer arithmetic where possible.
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
- Intermediate values must not be converted to binary floating-point unnecessarily.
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
### 4.2 Required node fields
Each node must define:
- `id`
- `name`
- `kind`
- `nominal_capacity_bp`
- `failure_threshold_bp`
- `operating_threshold_bp`
- `initial_capacity_bp`
- `service_weight`
- `backup_capacity_bp`
- `backup_endurance_steps`
- `repair_duration_steps`
- `repairable`
- `evidence_status`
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
---
## 5. Dependency edges and rules
Every dependency edge must identify:
- `id`
- `source_id`
- `target_id`
- `rule_type`
- `input_group`
- `required_capacity_bp`
- `weight`
- `propagation_delay_steps`
- `evidence_status`
All references must resolve to valid node IDs.
Duplicate edge IDs are invalid.
Self-dependencies are invalid.
Cycles are rejected in version 1.
### 5.1 Dependency rule evaluation
Dependency rules operate on the current effective capacity of their source nodes, subject to temporal delay semantics.
For a target node, edges are grouped by `input_group`.
Each group is evaluated independently.
The resulting group capacities are combined according to the target node's declared composition rule.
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
WEIGHTED means the group combines inputs according to declared non-negative weights.
\[
A_{\text{WEIGHTED}}=
\left\lfloor
\frac{\sum_{i=1}^{n}w_i c_i}
{\sum_{i=1}^{n}w_i}
\right\rfloor
\]
Requirements:
- Every weight must be non-negative.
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
### 5.5 THRESHOLD
THRESHOLD evaluates whether the dependency group meets a required availability threshold.
For aggregate availability \(A\) and declared threshold \(\theta\):
\[
A_{\text{THRESHOLD}}=
\begin{cases}
10000 & A\ge\theta\\
0 & A<\theta
\end{cases}
\]
Example:
- Aggregate availability: 7500 bp
- Required threshold: 7000 bp
The group provides 10000 bp.
If availability falls to 6999 bp, the group provides 0 bp.
Threshold comparison is inclusive.
### 5.6 CAPACITY_RATIO
CAPACITY_RATIO expresses how much of a target's required input capacity is available.
Let:
- \(A\) = available input capacity
- \(R\) = required input capacity
Then:
\[
A_{\text{RATIO}}=
\min\left(10000,
\left\lfloor\frac{A\times10000}{R}\right\rfloor
\right)
\]
Requirements:
- \(R\) must be greater than zero.
- Required capacity must be explicitly supplied.
- The result is clamped to 10000 bp.
Example:
- Available input: 6000 bp
- Required input: 8000 bp
\[
A_{\text{RATIO}}=
\left\lfloor\frac{6000\times10000}{8000}\right\rfloor
=7500
\]
The dependency supplies 75% of required capacity.
### 5.7 DELAYED
DELAYED is a temporal dependency wrapper, not an independent aggregation formula.
It applies an explicit delay to the source capacity used by the underlying dependency rule.
For an edge with delay \(d\):
\[
c_{u\rightarrow v}(t)=
\begin{cases}
c_u(0) & t-d\le0\\
c_u(t-d) & t-d>0
\end{cases}
\]
For the initial implementation, the model must explicitly declare the initial historical capacity used before the first simulated step.
The golden fixture uses the source's initial capacity.
A delay of zero means current-step capacity.
A delay of one means the previous step's capacity.
A delay of two means capacity from two steps earlier.
DELAYED must never be simulated by arbitrarily postponing all dependency evaluation by one step.
---
## 6. Rule composition
Each target node declares its dependency composition.
Version 1 supports one of these approaches per target:
1. A single dependency group using one declared rule.
2. Multiple dependency groups combined using a declared node-level composition rule.
The node-level composition rule must be explicit.
For the golden fixture, a target with one dependency group uses the result of that group directly.
For multiple groups, version 1 supports:
- AND: minimum of group outputs.
- OR: maximum of group outputs.
- WEIGHTED: weighted average of group outputs.
- THRESHOLD: threshold evaluation over the declared aggregate.
- CAPACITY_RATIO: ratio between aggregate supplied capacity and declared required capacity.
No implicit mixing is permitted.
A node with conflicting rule declarations must fail validation.
---
## 7. Capacity calculation
Each node has a base capacity and dependency availability.
### 7.1 Base capacity
Base capacity is determined by:
- Initial capacity
- Active disruption effects
- Persistent damage
- Repair actions
- Explicit interventions
The base capacity is not automatically restored when a temporary hazard ends.
### 7.2 Dependency capacity
For a node with dependency groups:
\[
D_i(t)=\operatorname{Compose}
\left(
G_{i,1}(t),\ldots,G_{i,n}(t)
\right)
\]
Where each group result is computed using its declared rule.
### 7.3 Effective capacity
For a node that requires its dependencies:
\[
C_i^{raw}(t)=
\left\lfloor
\frac{B_i(t)\times D_i(t)}{10000}
\right\rfloor
\]
Where:
- \(B_i(t)\) is base capacity.
- \(D_i(t)\) is dependency availability.
For nodes with no dependencies:
\[
C_i^{raw}(t)=B_i(t)
\]
The engine must not multiply a node's capacity by the same dependency group more than once.
### 7.4 Capacity bounds
All effective capacities are clamped:
\[
0\le C_i(t)\le10000
\]
---
## 8. Backup behaviour
Backup is represented through node-level attributes.
Each supported node declares:
- `backup_capacity_bp`
- `backup_endurance_steps`
- `backup_enabled`
- `backup_remaining_steps`
Backup is a finite support mechanism, not a permanent capacity source.
### 8.1 Activation
Backup activates when the primary dependency supply falls below the node's declared backup activation threshold.
Activation is deterministic.
The activation threshold must be explicitly supplied.
### 8.2 Backup capacity
While active, backup provides at most the declared backup capacity.
The node's effective capacity is:
\[
C_i(t)=
\min(10000,\max(C_i^{raw}(t),B_i^{backup}))
\]
Where \(B_i^{backup}\) is the backup-supported capacity.
Backup does not add capacity to an already healthy primary supply.
### 8.3 Endurance
Backup endurance is measured in simulation steps.
If backup activates at step \(t\), that step consumes one endurance unit.
When remaining endurance reaches zero, backup is exhausted.
The engine must not provide an additional uncharged step.
### 8.4 Restoration
If primary supply recovers before backup is exhausted:
- Backup deactivates.
- Remaining endurance is preserved.
- The node returns to primary dependency operation.
The exact activation and depletion transition must be recorded in provenance.
---
## 9. Disruptions and event duration
Events describe external disruptions.
Required fields:
- `id`
- `event_type`
- `start_step`
- `duration_steps`
- `target_ids`
- `damage_effect`
- `damage_mode`
### 9.1 Temporary effects
A temporary effect applies only while:
\[
start\_step\le t<start\_step+duration\_steps
\]
When the event ends, its temporary effect is removed.
### 9.2 Persistent damage
Persistent damage remains after the event ends.
For example, a flood may stop, but a damaged substation remains impaired until repaired.
The golden fixture uses persistent damage.
### 9.3 Damage composition
Multiple damage effects must be combined using an explicit rule.
Version 1 uses minimum remaining capacity for independent destructive effects:
\[
B_i(t)=\min(B_i^{event1}(t),B_i^{event2}(t),\ldots)
\]
This prevents accidental addition of damage percentages.
If no event or persistent damage affects the node, its declared base capacity remains unchanged.
---
## 10. Repair and recovery
Repairs are explicit actions.
Each repair action specifies:
- Target node
- Start step
- Repair duration
- Restoration capacity
- Resource requirements
- Cost
Repairs must not happen automatically merely because a disruption ends.
### 10.1 Repair completion
If repair begins at \(s\) and takes \(d\) steps, completion occurs at:
\[
t=s+d
\]
The node's base capacity is restored according to the declared repair outcome at completion.
### 10.2 Repair interruption
Version 1 does not support repair interruption.
If the model requires it, the feature must be explicitly added rather than approximated.
### 10.3 Repair provenance
Every repair transition must record:
- Action ID
- Target node
- Start step
- Completion step
- Previous base capacity
- New base capacity
- Required resources
---
## 11. Simulation execution order
This section is normative.
Every simulation step must execute in the following order.
### Phase 1 — Apply scheduled external events
Apply events whose start conditions are satisfied.
Update temporary effects and persistent damage.
### Phase 2 — Apply completed repairs
Apply repairs that complete at the current step.
Update base capacities.
### Phase 3 — Establish evaluation order
Compute a deterministic topological ordering of the dependency graph.
For nodes with equal topological priority, sort by node ID.
Cycles must already have been rejected during validation.
### Phase 4 — Evaluate dependencies
Evaluate nodes in topological order.
For each node:
1. Read already evaluated upstream capacities for zero-delay dependencies.
2. Read historical snapshots for delayed dependencies.
3. Evaluate each input group.
4. Compose group outputs.
5. Calculate raw capacity.
This prevents artificial propagation delays.
### Phase 5 — Apply backup
Evaluate backup activation.
Apply backup-supported capacity.
Update endurance.
Record activation, continuation, deactivation or exhaustion.
### Phase 6 — Determine state
Classify effective capacity as:
- OPERATIONAL
- DEGRADED
- FAILED
Use the exact threshold comparisons in Section 4.3.
### Phase 7 — Generate causal records
Record every transition that changes:
- Capacity
- Operating state
- Backup state
- Repair state
- Dependency satisfaction
Each record must identify its causal parents.
### Phase 8 — Commit snapshot
Commit the complete step snapshot.
No partially evaluated state may be exposed as the final step state.
### Phase 9 — Calculate metrics
Calculate service-level metrics from the committed snapshot.
### 11.1 Two-phase state handling
The engine may calculate tentative state while evaluating nodes.
However, timer and resource updates must be committed consistently at the end of the step.
No node may observe a partially committed backup or repair update from another node.
### 11.2 Same-step propagation
For zero-delay dependencies, a failure may propagate through multiple nodes in the same simulation step.
For example:
Flood → Substation → Pump → Water Service → Hospital
If all edges have zero delay, the chain is evaluated in topological order within one step.
The chain must not take five hours simply because there are five edges.
Only declared delays and finite resource endurance create temporal progression.
---
## 12. Causal provenance
Every state-changing transition must produce a CausalRecord.
Required fields:
- `record_id`
- `step`
- `node_id`
- `transition_type`
- `previous_capacity_bp`
- `new_capacity_bp`
- `previous_state`
- `new_state`
- `rule_type`
- `triggering_event_ids`
- `parent_record_ids`
- `dependency_edge_ids`
- `explanation_code`
### 12.1 Parent relationships
A causal record must reference the records that directly contributed to the transition.
Parent IDs must exist.
Parent references must not form cycles.
The engine must distinguish:
- Direct event causes
- Upstream dependency causes
- Backup exhaustion causes
- Repair causes
- Intervention causes
### 12.2 Explanation integrity
The UI may format and display causal records.
It must not invent causal explanations from node names or graph topology.
If provenance is unavailable, the UI must explicitly display that the cause is unresolved.
---
## 13. Metrics
Metrics are calculated from committed snapshots.
### 13.1 Service nodes
Every node contributing to service-impact metrics must be explicitly designated as a service or facility node.
Infrastructure assets are excluded from the primary service-impact sum.
### 13.2 Weighted service loss
For designated service nodes \(S\):
\[
L(t)=
\sum_{i\in S}
w_i\left(1-\frac{C_i(t)}{10000}\right)
\]
Where \(w_i\) is the declared service weight.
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
Recovery time must identify the first step at which a designated service node returns to OPERATIONAL.
The engine must specify whether the reported metric is:
- First recovery
- Full recovery
- Sustained recovery
Version 1 reports first recovery and full recovery separately.
### 13.6 No double counting
The primary service-loss metric must not sum both a failed upstream asset and its downstream service loss.
Asset-level impact may be reported separately, but must not be added to the service-loss objective.
---
## 14. Intervention semantics
An intervention is an explicit action that modifies a model parameter or schedules a resource action.
Examples:
- Extend backup endurance
- Add a backup generator
- Repair a damaged asset
- Increase available repair crews
- Change dispatch priority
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
- Causal records by step, node ID and record ID
- Metrics by declared metric name
### 17.2 Canonical serialization
Before hashing:
- Use integer capacity units.
- Use integer time and cost units.
- Sort all object keys.
- Serialize using a fixed canonical JSON representation.
- Exclude non-deterministic metadata.
- Use a documented encoding, such as UTF-8.
### 17.3 Hash scope
The run hash must cover:
- Canonical model
- Canonical scenario
- Simulation configuration
- Interventions
- Engine semantics version
The result hash must cover canonical output.
Timestamps indicating when a run was requested must not affect simulation hashes.
---
# 18. Golden fixture — synthetic flood cascade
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
## 18.1 Nodes
All capacities are basis points.
| ID | Name | Kind | Initial capacity | Failure threshold | Operating threshold | Backup |
|---|---|---|---:|---:|---:|---|
| GRID | Grid supply | SOURCE | 10000 | 1000 | 8000 | None |
| SUB | Substation | ASSET | 10000 | 1000 | 8000 | None |
| PUMP | Water pump | ASSET | 10000 | 1000 | 8000 | 10000 bp, 2 steps |
| WATER | Water service | SERVICE | 10000 | 2000 | 8000 | None |
| HOSP | Hospital service | FACILITY | 10000 | 3000 | 8000 | None |
Service weights:
- WATER: 1
- HOSP: 2
All other nodes have service weight zero.
All nodes are initially OPERATIONAL.
## 18.2 Edges
| Edge | Source | Target | Rule | Delay |
|---|---|---|---|---:|
| E1 | GRID | SUB | CAPACITY_RATIO | 0 |
| E2 | SUB | PUMP | CAPACITY_RATIO | 0 |
| E3 | PUMP | WATER | CAPACITY_RATIO | 0 |
| E4 | WATER | HOSP | CAPACITY_RATIO | 0 |
For each edge:
- Required capacity = 10000 bp
- One input group per target
- No additional node-level composition
## 18.3 Event
Event ID: `FLOOD-01`
- Type: FLOOD
- Start step: 1
- Duration: 1 step
- Target: SUB
- Damage mode: PERSISTENT
- Remaining substation base capacity after damage: 0 bp
The flood itself ends after step 1.
The substation remains damaged until repaired.
No repair action is present in this fixture.
## 18.4 Backup configuration
PUMP:
- Backup capacity: 10000 bp
- Endurance: 2 steps
- Activation threshold: primary supply below 10000 bp
- Backup is activated at the first step where the primary supply is insufficient.
- Each active step consumes one endurance unit.
The backup supports the pump's dependency loss for the declared duration.
It does not repair the upstream substation.
## 18.5 Hand calculation
### Initial state: t = 0
All nodes have 10000 bp.
All nodes are OPERATIONAL.
Service loss:
\[
L(0)=0
\]
The initial state is not counted in cumulative disruption.
### Step 1
The flood damages SUB.
\[
B_{SUB}(1)=0
\]
GRID remains:
\[
C_{GRID}(1)=10000
\]
SUB depends on GRID:
\[
C_{SUB}(1)=
\left\lfloor
\frac{0\times10000}{10000}
\right\rfloor=0
\]
PUMP depends on SUB.
Its raw capacity is:
\[
C_{PUMP}^{raw}(1)=0
\]
Backup activates.
\[
C_{PUMP}(1)=10000
\]
Remaining backup endurance:
\[
2-1=1
\]
WATER depends on PUMP:
\[
C_{WATER}(1)=10000
\]
HOSP depends on WATER:
\[
C_{HOSP}(1)=10000
\]
States:
| Node | Capacity | State |
|---|---:|---|
| GRID | 10000 | OPERATIONAL |
| SUB | 0 | FAILED |
| PUMP | 10000 | OPERATIONAL |
| WATER | 10000 | OPERATIONAL |
| HOSP | 10000 | OPERATIONAL |
Service loss:
\[
L(1)=1(1-1)+2(1-1)=0
\]
Cumulative disruption:
\[
L_{total}=0
\]
### Step 2
The flood has ended.
SUB remains damaged because its damage is persistent.
\[
C_{SUB}(2)=0
\]
PUMP's primary supply remains zero.
Backup continues for its second and final step.
\[
C_{PUMP}(2)=10000
\]
Remaining backup endurance:
\[
1-1=0
\]
WATER and HOSP remain fully operational.
States:
| Node | Capacity | State |
|---|---:|---|
| GRID | 10000 | OPERATIONAL |
| SUB | 0 | FAILED |
| PUMP | 10000 | OPERATIONAL |
| WATER | 10000 | OPERATIONAL |
| HOSP | 10000 | OPERATIONAL |
Service loss:
\[
L(2)=0
\]
Cumulative disruption:
\[
L_{total}=0
\]
### Step 3
SUB remains at zero.
PUMP backup has been exhausted.
Its primary dependency is still zero.
\[
C_{PUMP}(3)=0
\]
WATER depends on PUMP:
\[
C_{WATER}(3)=0
\]
HOSP depends on WATER:
\[
C_{HOSP}(3)=0
\]
States:
| Node | Capacity | State |
|---|---:|---|
| GRID | 10000 | OPERATIONAL |
| SUB | 0 | FAILED |
| PUMP | 0 | FAILED |
| WATER | 0 | FAILED |
| HOSP | 0 | FAILED |
Service loss:
\[
L(3)=1(1-0)+2(1-0)=3
\]
Cumulative disruption:
\[
L_{total}=0+0+3=3
\]
The zero-delay chain propagates through all downstream nodes within this step.
It does not take an additional hour per edge.
### Step 4
No repair is scheduled.
No relevant parameter changes.
All affected nodes remain failed.
\[
L(4)=3
\]
Cumulative disruption:
\[
L_{total}=0+0+3+3=6
\]
## 18.6 Expected golden output
| Step | GRID | SUB | PUMP | WATER | HOSP | Service loss |
|---:|---:|---:|---:|---:|---:|---:|
| 0 | 10000 | 10000 | 10000 | 10000 | 10000 | 0 |
| 1 | 10000 | 0 | 10000 | 10000 | 10000 | 0 |
| 2 | 10000 | 0 | 10000 | 10000 | 10000 | 0 |
| 3 | 10000 | 0 | 0 | 0 | 0 | 3 |
| 4 | 10000 | 0 | 0 | 0 | 0 | 3 |
Expected cumulative service disruption:
\[
L_{total}=6
\]
Expected final failed nodes:
- SUB
- PUMP
- WATER
- HOSP
Expected final operational nodes:
- GRID
Expected backup behaviour:
- Activated at step 1.
- Continued at step 2.
- Exhausted after step 2.
- No backup capacity at step 3.
Expected flood behaviour:
- Event active at step 1 only.
- Persistent damage remains after the event ends.
Expected propagation:
- Zero-delay propagation reaches HOSP at step 3.
This table is the hand-computed reference for the golden fixture.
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
- Zero total weighted denominator rejected.
- Zero required capacity rejected.
- Invalid threshold ordering rejected.
- Negative delay rejected.
- Cyclic graph rejected.
- Missing required parameter rejected.
## 19.2 Rule tests
- AND returns minimum.
- OR returns maximum.
- WEIGHTED returns the documented integer result.
- THRESHOLD is inclusive at its boundary.
- CAPACITY_RATIO clamps at 10000.
- DELAYED reads the correct historical step.
- Multiple groups use the declared composition rule.
## 19.3 Simulation tests
- Zero-delay chain propagates within one step.
- Explicit delayed edge propagates only after its delay.
- Persistent damage remains after event termination.
- Temporary damage ends after event termination.
- Backup activates at the declared threshold.
- Backup endurance decreases exactly once per active step.
- Backup does not provide an extra step after exhaustion.
- Repairs restore capacity only at their declared completion step.
- Failure and operating threshold boundaries are correct.
## 19.4 Provenance tests
- Every state-changing transition has a causal record.
- Parent record IDs resolve.
- Parent references contain no cycles.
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
- Required causal relationships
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
| Include asset losses in service metric | Golden metric test fails |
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
- Multi-crew scheduling beyond the declared resource model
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
