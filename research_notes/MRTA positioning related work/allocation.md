# Dynamic allocation and waiting objectives

## Which papers establish the allocation and replanning context?

### Takeaway
Gerkey and Matarić provide the foundational framing. Bischoff et al. is the closest verified paper for preserving a prior route and inserting new tasks, but its guarantees must not be applied to this project's different objective.

### Cited Findings
- **Brian P. Gerkey and Maja J. Matarić (2004), “A Formal Analysis and Taxonomy of Task Allocation in Multi-Robot Systems,” International Journal of Robotics Research 23(9), 939–954. DOI 10.1177/0278364904045564.** Provides a domain-independent MRTA taxonomy and connects allocation to established optimization problems. Use in the opening related-work paragraph to position assignment and scheduling decisions. Publisher abstract and metadata verified; full author PDF search result was available but direct fetch failed. [Publisher](https://journals.sagepub.com/doi/10.1177/0278364904045564)
- **Esther Bischoff, Saskia Kohn, Daniela Hahn, Christian Braun, Simon Rothfuß, and Sören Hohmann (2024), “Heuristic reoptimization of time-extended multi-robot task allocation problems,” Networks 84(1), 64–83. DOI 10.1002/net.22217.** Studies insertion/deletion using a known optimal previous solution. Introduces cheapest maximum cost insertion and analyzes bounds under stated assumptions. Includes task durations, travel, and robot waiting due to synchronization/precedence. This waiting is NOT accumulated task latency. [Open-access full paper](https://onlinelibrary.wiley.com/doi/10.1002/net.22217)
- Optional taxonomy update: **G. Ayorkor Korsah, Anthony Stentz, M. Bernardine Dias (2013), “A comprehensive taxonomy for multi-robot task allocation,” IJRR 32(12), 1495–1512.** iTax explicitly treats interrelated utilities and constraints beyond independent tasks. Useful if the draft explains discovery dependencies; do not force a precise classification without examining the full taxonomy. [Author institution record](https://publications.ri.cmu.edu/a-comprehensive-taxonomy-for-multi-robot-task-allocation)

### Inferences
- Bischoff is a good citation for discussing reuse versus rebuilding plans, but does not establish that the user's greedy heuristic is near-optimal. Its known-optimal initial solution and different cost definition prevent transferring its approximation guarantees.
- Sensor-triggered discovery makes this project's information arrival dependent on robot actions, an important distinction from externally arriving online requests. This is a description of the user's model, not an asserted novelty claim.

### Gaps
- This search did not verify an exact published comparison matching the user's greedy insertion versus full greedy rebuild plus pseudo-depots. Absence from this shortlist is not evidence of novelty.

## Which papers support service times and evaluation beyond mean waiting?

### Takeaway
Botros et al. is especially well matched to the user's concern about mean waiting and directly discusses sensor-driven monitoring motivation. Bertsimas and van Ryzin give the classical dynamic repairman foundation including on-site service.

### Cited Findings
- **Alexander Botros, Barry Gilhuly, Nils Wilde, Armin Sadeghi, Javier Alonso-Mora, Stephen L. Smith (2023), “Optimizing Task Waiting Times in Dynamic Vehicle Routing,” IEEE Robotics and Automation Letters. DOI 10.1109/LRA.2023.3295251.** Verified author manuscript and RA-L acceptance/DOI. Tasks arrive stochastically; the policy uses a p-norm waiting objective and reports mean and 95th-percentile waiting improvements at moderate load. Multi-robot treatment partitions the environment; the paper develops underlying single-robot policies. It explicitly motivates high-resolution follow-up observations after sensor detections. [Metadata and open manuscript](https://arxiv.org/abs/2307.03984); [Full text](https://arxiv.org/html/2307.03984v1)
- **Dimitris J. Bertsimas and Garrett van Ryzin (1991), “A Stochastic and Dynamic Vehicle Routing Problem in the Euclidean Plane,” Operations Research 39(4), 601–615. DOI 10.1287/opre.39.4.601.** Defines dynamic traveling repairman with Poisson request arrivals, spatially uniform independent demand, and random on-site service. Objective is average time requests spend in the system, unlike static travel-minimizing routing. [Publisher abstract and citation](https://pubsonline.informs.org/doi/abs/10.1287/opre.39.4.601); [Author-hosted PDF](https://www.mit.edu/~dbertsim/papers/Vehicle%20Routing/A%20stochastic%20and%20dynamic%20vehicle%20routing%20problem%20in%20the%20Euclidean%20plane.pdf)

### Inferences
- Botros is probably the first paper the user should read from this allocation subset: it supports measuring long-waiting tasks alongside the mean, without implying that the user's mean is invalid. Its sensor motivation is close, but incoming tasks do not have the same robot-visit-triggered revelation model.
- Bertsimas supports service times as an established modelling element. Do not transfer its steady-state arrival-rate/load results to the finite, discovery-driven mission or confuse its request-arrival parameter lambda with the user's energy weight lambda.
- A useful related-work progression is MRTA classification → dynamic routing/reoptimization → quality of service and service durations. Positioning and communication papers should be added by the other researchers.

### Gaps
- Neither dynamic-routing paper directly validates the user's weighted movement-plus-total-completion objective or proves the superiority of pseudo-depots.
- Metadata and core formulation were verified, but no exhaustive citation-chain search or systematic review was performed.
